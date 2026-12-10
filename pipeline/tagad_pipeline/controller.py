import argparse
import base64
import os
import socket
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2

from .artifacts import ArtifactVerificationError, verify_artifacts
from .backend_client import BackendClient, BackendRequestError, build_payload
from .configuration import CameraConfigurationError, load_configuration
from .constants import FINAL_LABELS
from .inference import CameraPipeline, ModelBundle, PipelineConfigurationError
from .worker import DEFAULT_MODEL_DIR, MANIFEST_PATH, PIPELINE_VERSION, model_paths, source_value


CONTROLLER_VERSION = f'{PIPELINE_VERSION}-orchestrator-1'
DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / 'camera_sources.local.json'
STARTUP_TIMEOUT_SECONDS = 60
PREVIEW_WORK_TIMEOUT_SECONDS = 6
PREVIEW_INTERVAL_SECONDS = 0.1


def open_capture(source):
    if isinstance(source, str) and source.lower().startswith(('rtsp://', 'rtsps://')):
        return cv2.VideoCapture(source, cv2.CAP_FFMPEG, [
            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 10000,
            cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000,
        ])
    return cv2.VideoCapture(source)


def probe_camera_rtsp(ip_address, port=554, timeout=1.0):
    try:
        with socket.create_connection((ip_address, port), timeout=timeout):
            return True
    except OSError:
        return False


class StopFileSignal:
    def __init__(self, path, poll_seconds=0.25):
        self.path = Path(path)
        self.poll_seconds = poll_seconds

    def is_set(self):
        return self.path.exists()

    def wait(self, timeout):
        deadline = time.monotonic() + timeout
        while not self.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            time.sleep(min(self.poll_seconds, remaining))
        return True


def diagnostic_counts(predictions):
    values = Counter(
        str(item['label']).strip().lower()
        for item in predictions
        if item.get('label') is not None
    )
    return {label.lower(): values[label.lower()] for label in FINAL_LABELS}


def preview_payload(frame, boxes, lease):
    height, width = frame.shape[:2]
    scale = min(1, 640 / max(height, width))
    if scale < 1:
        frame = cv2.resize(frame, (max(1, round(width * scale)), max(1, round(height * scale))), interpolation=cv2.INTER_LINEAR)
    ok, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 60])
    if not ok or encoded.nbytes > 93_000:
        return None
    normalized = []
    for (x1, y1, x2, y2), state, details in boxes[:128]:
        left, right = (min(1000, max(0, round(x * 1000 / width))) for x in (x1, x2))
        top, bottom = (min(1000, max(0, round(y * 1000 / height))) for y in (y1, y2))
        if left < right and top < bottom:
            normalized.append(dict(left=left, top=top, right=right, bottom=bottom, state=state, **details))
    return {'lease': lease, 'jpeg': base64.b64encode(encoded.tobytes()).decode('ascii'), 'boxes': normalized}


class CameraWorker:
    def __init__(
        self,
        *,
        work,
        source,
        client,
        models,
        inference_lock,
        configuration,
        pipeline_factory=CameraPipeline,
        capture_factory=open_capture,
        clock=time.monotonic,
    ):
        self.work = work
        self.source = source
        self.client = client
        self.models = models
        self.inference_lock = inference_lock
        self.configuration = configuration
        self.pipeline_factory = pipeline_factory
        self.capture_factory = capture_factory
        self.clock = clock
        self.stop_event = threading.Event()
        self.stop_reason = 'shutdown'
        self.thread = threading.Thread(
            target=self._run_guarded,
            name=f'camera-{work["session_id"]}-{work["camera_id"]}',
        )
        self._work_lock = threading.Lock()
        self._preview_lease_until = self.clock() + PREVIEW_WORK_TIMEOUT_SECONDS if work.get('preview_lease') else 0
        self.registered = False
        self._heartbeat_lock = threading.RLock()
        self._last_heartbeat = ('starting', '', None, 0)

    @property
    def key(self):
        return self.work['session_id'], self.work['camera_id']

    def start(self):
        self.thread.start()

    def is_alive(self):
        return self.thread.is_alive()

    def update_work(self, work):
        with self._work_lock:
            self.work = work
            self._preview_lease_until = self.clock() + PREVIEW_WORK_TIMEOUT_SECONDS if work.get('preview_lease') else 0

    def stop(self, reason='shutdown'):
        if not self.stop_event.is_set():
            self.stop_reason = reason
        self.stop_event.set()

    def join(self, timeout=None):
        self.thread.join(timeout)

    def _snapshot(self):
        with self._work_lock:
            work = dict(self.work)
            if work.get('preview_lease') and self.clock() >= self._preview_lease_until:
                work.pop('preview_lease')
            return work

    def _heartbeat(self, state, reason='', analysis=None, analysis_rate=0):
        with self._heartbeat_lock:
            if state not in ('starting', 'stopped') and (
                not self.registered or self._last_heartbeat[0] == 'stopped'
                or (state == 'online' and self._last_heartbeat[0] == 'offline')
            ):
                if not self._heartbeat('starting'):
                    return False
            work = self._snapshot()
            predictions = analysis.predictions if analysis else []
            counts = diagnostic_counts(predictions)
            try:
                self.client.heartbeat({
                    'session_id': work['session_id'],
                    'camera_id': work['camera_id'],
                    'state': state,
                    'source_type': self.source.source_type,
                    'reason': reason,
                    'pipeline_version': CONTROLLER_VERSION,
                    'analysis_rate': round(analysis_rate, 2),
                    'yolo_candidates': analysis.yolo_candidates if analysis else 0,
                    'valid_faces': analysis.valid_faces if analysis else 0,
                    'confirmed_students': analysis.confirmed_students if analysis else 0,
                    'unclassified_students': sum(
                        1 for item in predictions if item.get('label') is None
                    ),
                    'counts': counts,
                })
            except BackendRequestError:
                # A temporary backend outage must not terminate camera processing.
                return False
            if state == 'starting':
                self.registered = True
            self._last_heartbeat = (state, reason, analysis, analysis_rate)
            return True

    def _report_startup(self, started_at, completed):
        timed_out = False
        while not completed.wait(min(2.0, self.configuration.heartbeat_seconds)):
            with self._heartbeat_lock:
                if completed.is_set() or self.stop_event.is_set():
                    return
                if self.clock() - started_at >= STARTUP_TIMEOUT_SECONDS:
                    if not timed_out:
                        print(f'Camera worker {self.key[1]} preparation exceeded {STARTUP_TIMEOUT_SECONDS}s.', flush=True)
                        timed_out = True
                    self._heartbeat('offline', 'retry_exhausted')
                else:
                    self._heartbeat(*self._last_heartbeat)

    def _run_guarded(self):
        try:
            self.run()
        except Exception as error:
            if not self.registered:
                self._heartbeat('starting')
            self._heartbeat('offline', 'retry_exhausted')
            print(
                f'Camera worker {self.key[1]} stopped after {type(error).__name__}.',
                file=sys.stderr,
                flush=True,
            )

    def _send_preview(self, work, frame, boxes):
        if self.stop_event.is_set():
            return
        try:
            payload = preview_payload(frame, boxes, work['preview_lease'])
            if payload and not self.stop_event.is_set():
                self.client.send_preview(work['session_id'], work['camera_id'], payload)
        except (BackendRequestError, cv2.error):
            pass

    def run(self):
        preparation_started = self.clock()
        self._heartbeat('starting')
        capture = None
        failures = 0
        injected_disconnect = False
        latest = None
        latest_preview_boxes = []
        analyzed = 0
        analysis_started = self.clock()
        next_heartbeat = 0.0
        next_summary = 0.0
        next_preview = 0.0
        preview = None
        preview_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='camera-preview')
        startup_completed = threading.Event()
        startup_reporter = threading.Thread(
            target=self._report_startup, args=(preparation_started, startup_completed),
            name=f'camera-startup-{self.key[0]}-{self.key[1]}',
        )
        startup_reporter.start()

        try:
            pipeline = self.pipeline_factory(self.models)
            while not self.stop_event.is_set():
                opening_started = self.clock()
                capture = self.capture_factory(source_value(self.source.source))
                if not capture.isOpened():
                    capture.release()
                    capture = None
                    failures += 1
                    state = (
                        'offline'
                        if failures >= self.configuration.reconnect_attempts
                        else 'reconnecting'
                    )
                    reason = (
                        'source_unavailable'
                        if failures >= self.configuration.reconnect_attempts
                        else 'read_failed'
                    )
                    if not self.registered:
                        self._heartbeat('starting')
                    self._heartbeat(state, reason, latest)
                    self.stop_event.wait(
                        self.configuration.reconnect_backoff_seconds
                        * min(failures, self.configuration.reconnect_attempts)
                    )
                    continue

                if not self.registered:
                    self._heartbeat('starting')
                opened_at = self.clock()
                frame_step = 1
                if self.source.source_type == 'simulated':
                    fps = capture.get(cv2.CAP_PROP_FPS) or self.configuration.analysis_hz
                    frame_step = max(1, round(fps / self.configuration.analysis_hz))
                frame_number = 0
                next_analysis = 0.0
                processed_this_open = False

                while not self.stop_event.is_set():
                    ok, frame = capture.read()
                    if self.stop_event.is_set():
                        break
                    if not ok:
                        if self.source.source_type == 'simulated' and self.source.loop:
                            if capture.set(cv2.CAP_PROP_POS_FRAMES, 0):
                                frame_number = 0
                                continue
                        failures = 0 if processed_this_open else failures + 1
                        state = (
                            'offline'
                            if failures >= self.configuration.reconnect_attempts
                            else 'reconnecting'
                        )
                        self._heartbeat(state, 'read_failed', latest)
                        break

                    frame_number += 1
                    if (
                        self.source.simulate_disconnect_after_frames
                        and not injected_disconnect
                        and frame_number >= self.source.simulate_disconnect_after_frames
                    ):
                        injected_disconnect = True
                        self._heartbeat('reconnecting', 'read_failed', latest)
                        self.stop_event.wait(self.source.simulate_disconnect_seconds)
                        break
                    timestamp = self.clock()
                    preview_work = self._snapshot()
                    preview_active = (
                        self.source.source_type == 'live'
                        and bool(preview_work.get('preview_lease'))
                    )
                    if self.source.source_type == 'live':
                        if timestamp + 1e-9 < next_analysis:
                            if (
                                processed_this_open
                                and preview_active
                                and timestamp >= next_preview
                                and (preview is None or preview.done())
                            ):
                                preview = preview_executor.submit(
                                    self._send_preview,
                                    preview_work,
                                    frame.copy(),
                                    latest_preview_boxes,
                                )
                                next_preview = timestamp + PREVIEW_INTERVAL_SECONDS
                            continue
                        next_analysis = timestamp + 1 / self.configuration.analysis_hz
                    elif processed_this_open and frame_number % frame_step:
                        continue

                    preview_due = (
                        preview_active
                        and timestamp >= next_preview
                        and (preview is None or preview.done())
                    )
                    with self.inference_lock:
                        if self.stop_event.is_set():
                            break
                        processing_started = self.clock()
                        latest = pipeline.process_frame(frame, timestamp, preview=preview_active)
                    if self.stop_event.is_set():
                        break
                    if preview_active:
                        latest_preview_boxes = latest.preview_boxes
                    else:
                        latest_preview_boxes = []
                    completed_at = self.clock()
                    if not startup_completed.is_set():
                        startup_completed.set()
                        startup_reporter.join()
                        print(
                            f'Camera worker {self.key[1]} ready in {completed_at - preparation_started:.2f}s '
                            f'(open {opened_at - opening_started:.2f}s, '
                            f'read {timestamp - opened_at:.2f}s, '
                            f'AI wait {processing_started - timestamp:.2f}s, '
                            f'processing {completed_at - processing_started:.2f}s).',
                            flush=True,
                        )
                    failures = 0
                    analyzed += 1
                    elapsed = max(0.001, completed_at - analysis_started)
                    analysis_rate = analyzed / elapsed

                    if not processed_this_open or timestamp >= next_heartbeat:
                        self._heartbeat('online', 'processing', latest, analysis_rate)
                        next_heartbeat = timestamp + self.configuration.heartbeat_seconds
                    processed_this_open = True

                    work = self._snapshot()
                    if preview_due and work.get('preview_lease') == preview_work['preview_lease']:
                        preview = preview_executor.submit(self._send_preview, preview_work, frame.copy(), latest_preview_boxes)
                        next_preview = timestamp + PREVIEW_INTERVAL_SECONDS
                    if (
                        work.get('official_analytics')
                        and work.get('slide_event_id')
                        and latest.predictions
                        and timestamp >= next_summary
                    ):
                        payload = build_payload(
                            session_id=work['session_id'],
                            slide_event_id=work['slide_event_id'],
                            camera_id=work['camera_id'],
                            predictions=latest.predictions,
                            pipeline_version=CONTROLLER_VERSION,
                            diagnostics=pipeline.diagnostics_snapshot(),
                        )
                        try:
                            self.client.submit(payload)
                        except BackendRequestError:
                            pass
                        else:
                            pipeline.reset_diagnostics()
                        next_summary = timestamp + self.configuration.summary_seconds

                capture.release()
                capture = None
                if not self.stop_event.is_set():
                    self.stop_event.wait(self.configuration.reconnect_backoff_seconds)
        finally:
            preview_executor.shutdown(wait=False, cancel_futures=True)
            startup_completed.set()
            startup_reporter.join()
            if capture is not None:
                capture.release()
            self._heartbeat('stopped', self.stop_reason, latest)


class CameraController:
    def __init__(
        self,
        *,
        client,
        models,
        configuration,
        worker_factory=CameraWorker,
        camera_probe=probe_camera_rtsp,
        clock=time.monotonic,
        availability_seconds=5.0,
    ):
        self.client = client
        self.models = models
        self.configuration = configuration
        self.worker_factory = worker_factory
        self.camera_probe = camera_probe
        self.clock = clock
        self.availability_seconds = availability_seconds
        self.inference_lock = threading.Lock()
        self.workers = {}
        self._next_availability_report = 0.0

    def reconcile(self, sessions):
        desired = {}
        for session in sessions:
            for camera in session.get('cameras', []):
                source = self.configuration.source_for(camera)
                if source is None:
                    continue
                if session.get('scheduled') and (
                    source.source_type != 'live' or source.position != camera.get('position')
                ):
                    continue
                key = session['session_id'], camera['camera_id']
                desired[key] = {
                    'session_id': session['session_id'],
                    'slide_event_id': session.get('slide_event_id'),
                    **camera,
                }, source

        for key, worker in list(self.workers.items()):
            if key not in desired:
                worker.stop('session_ended')
                worker.join(self.configuration.poll_seconds)
                if not worker.is_alive():
                    del self.workers[key]
            elif not worker.is_alive():
                worker.join()
                del self.workers[key]

        busy_sources = {worker.source.source for worker in self.workers.values()}
        for key, (work, source) in desired.items():
            worker = self.workers.get(key)
            if worker:
                worker.update_work(work)
                continue
            if source.source in busy_sources:
                continue
            worker = self.worker_factory(
                work=work,
                source=source,
                client=self.client,
                models=self.models,
                inference_lock=self.inference_lock,
                configuration=self.configuration,
            )
            self.workers[key] = worker
            worker.start()
            busy_sources.add(source.source)

    def _probe_single_camera(self, camera):
        source = self.configuration.source_for(camera)
        if source is not None and source.source_type == 'simulated':
            state = 'available' if source.available else 'offline'
            return {'camera_id': camera['camera_id'], 'state': state}
        ip_address = str(camera.get('ip_address') or '').strip()
        if not ip_address:
            return {'camera_id': camera['camera_id'], 'state': 'uninitialized'}
        state = 'available' if self.camera_probe(ip_address) else 'offline'
        return {'camera_id': camera['camera_id'], 'state': state}

    def report_camera_availability(self, probe_cameras):
        if not probe_cameras:
            return
        now = self.clock()
        if now < self._next_availability_report:
            return
        with ThreadPoolExecutor(max_workers=min(6, len(probe_cameras))) as executor:
            results = list(executor.map(self._probe_single_camera, probe_cameras))
        try:
            self.client.report_camera_availability(results)
        except BackendRequestError:
            return
        self._next_availability_report = self.clock() + self.availability_seconds

    def refresh_work(self):
        response = self.client.work()
        self.reconcile(response.get('sessions', []))
        if 'station_generation' in response:
            self.client.station_signal('controller', response['station_generation'], idle=not self.workers)
        if response.get('probe_cameras'):
            self.report_camera_availability(response['probe_cameras'])

    def run(self, stop_event=None):
        stop_event = stop_event or threading.Event()
        try:
            while not stop_event.is_set():
                try:
                    self.refresh_work()
                except BackendRequestError as error:
                    print(
                        f'Controller could not refresh work: {type(error).__name__}.',
                        file=sys.stderr,
                        flush=True,
                    )
                stop_event.wait(self.configuration.poll_seconds)
        finally:
            self.shutdown()

    def shutdown(self):
        for worker in self.workers.values():
            worker.stop('shutdown')
        for worker in self.workers.values():
            worker.join()
        self.workers.clear()


def parser():
    result = argparse.ArgumentParser(description='Run TAGAD camera orchestration.')
    result.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    result.add_argument('--model-dir', type=Path, default=DEFAULT_MODEL_DIR)
    result.add_argument(
        '--backend-url',
        default=os.environ.get('TAGAD_BACKEND_URL') or 'http://127.0.0.1:8000',
    )
    result.add_argument(
        '--stop-file',
        type=Path,
        help='Stop gracefully when this local signal file is created.',
    )
    return result


def main():
    args = parser().parse_args()
    api_key = os.environ.get('TAGAD_STATION_KEY') or os.environ.get('TAGAD_PIPELINE_API_KEY', '')
    if not api_key:
        print(
            'Controller error: set TAGAD_STATION_KEY (or TAGAD_PIPELINE_API_KEY) before starting.',
            file=sys.stderr,
        )
        return 1
    models = None
    stop_signal = None
    try:
        if args.stop_file:
            args.stop_file.unlink(missing_ok=True)
            stop_signal = StopFileSignal(args.stop_file)
        configuration = load_configuration(args.config)
        verify_artifacts(args.model_dir, MANIFEST_PATH)
        models = ModelBundle(**model_paths(args.model_dir))
        CameraController(
            client=BackendClient(args.backend_url, api_key, scheduled_station=os.environ.get('TAGAD_SCHEDULED_STATION') == '1'),
            models=models,
            configuration=configuration,
        ).run(stop_signal)
    except KeyboardInterrupt:
        return 0
    except (
        ArtifactVerificationError, BackendRequestError, CameraConfigurationError,
        PipelineConfigurationError, OSError, ValueError,
    ) as error:
        print(f'Controller error: {error}', file=sys.stderr)
        return 1
    finally:
        if models is not None:
            models.close()
        if args.stop_file:
            args.stop_file.unlink(missing_ok=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

"""Show the configured CCTV feeds in a local window for demonstrations."""

from pathlib import Path
from urllib.parse import urlsplit

import av
import cv2
import numpy as np

from tagad_pipeline.configuration import CameraConfigurationError, load_configuration


WINDOW = 'TAGAD Camera Preview'
POSITIONS = {'1': 'front', '2': 'left', '3': 'right'}
CONTROLS = '1 Front | 2 Left | 3 Right | R Retry | Q Close'


def read_key(delay):
    key = chr(cv2.waitKey(delay) & 0xFF).lower()
    try:
        visible = cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE)
    except cv2.error:
        return 'q'  # The window was closed.
    if visible < 1 or key == '\x1b':
        return 'q'
    return key if key in POSITIONS or key in ('q', 'r') else ''


def show_status(message):
    frame = np.zeros((540, 960, 3), dtype=np.uint8)
    for y, line in ((250, message), (295, CONTROLS)):
        cv2.putText(frame, line, (32, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.imshow(WINDOW, frame)


def preview(configuration, position):
    source = configuration.source_for(position)
    cv2.setWindowTitle(WINDOW, f'{WINDOW} - {position.title()} | {CONTROLS}')
    try:
        address = urlsplit(source.source) if source and source.source_type == 'live' else None
        if not address or address.scheme not in ('rtsp', 'rtsps') or not address.hostname:
            return '', 'Configure one live RTSP feed for this position.'

        show_status(f'Opening {position.title()} camera...')
        key = read_key(1)
        if key:
            return key, ''

        # Read only video. Keep each connection inside the selected camera's lifetime.
        with av.open(source.source, timeout=(5, 3), options={'rtsp_transport': 'tcp'}) as stream:
            if stream.streams.video:
                for packet in stream.demux(video=0):
                    for frame in packet.decode():
                        cv2.imshow(WINDOW, frame.to_ndarray(format='bgr24'))
                    key = read_key(1)
                    if key:
                        return key, ''
    except (av.FFmpegError, OSError, ValueError):
        pass  # Decoder errors can contain the private stream URL.
    return '', f'{position.title()} camera unavailable. Check the connection and press R.'


def main():
    try:
        configuration = load_configuration(Path(__file__).with_name('camera_sources.local.json'))
    except CameraConfigurationError:
        print('Camera preview could not read pipeline/camera_sources.local.json.')
        return 1

    av.logging.set_level(None)
    cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
    cv2.resizeWindow(WINDOW, 960, 540)
    try:
        position = 'front'
        while True:
            key, message = preview(configuration, position)
            if not key:
                show_status(message)
                while not key:
                    key = read_key(50)
            if key == 'q':
                return 0
            position = POSITIONS.get(key, position)
    finally:
        cv2.destroyAllWindows()


if __name__ == '__main__':
    raise SystemExit(main())

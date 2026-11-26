import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { createMinimalPdf, expect, login, password, test } from './support.js'

const backend = fileURLToPath(new URL('../../backend/', import.meta.url))
const python = process.env.TAGAD_E2E_PYTHON || fileURLToPath(new URL(
  process.platform === 'win32' ? '../../backend/venv/Scripts/python.exe' : '../../backend/venv/bin/python', import.meta.url,
))
const pipelineHeaders = { 'X-Pipeline-Key': 'e2e-pipeline-key' }

test('teacher prepares and starts the assigned slot from Today’s Classes', async ({ page }, testInfo) => {
  test.setTimeout(120_000)
  await page.emulateMedia({ colorScheme: 'light' })
  const lines = execFileSync(python, ['manage.py', 'shell', '--settings=tagad.e2e_settings', '-c', `
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from core.models import AcademicTerm, Camera, Classroom, Organization, ScheduleStation, ScheduledOccurrence, Subject, User
assert settings.E2E_TESTING and settings.DATABASES['default']['ENGINE'].endswith('sqlite3')
now = timezone.now()
day = timezone.localtime(now).date()
org = Organization.objects.create(organization_code='E2E-PILOT', organization_name='Browser Schedule Pilot')
teacher = User.objects.create_user(username='e2e.scheduled', password=${JSON.stringify(password)}, organization=org)
room = Classroom.objects.create(organization=org, room_code='E2E-410')
term = AcademicTerm.objects.create(organization=org, name='Test Term', academic_year='Test Year', status='active', start_date=day, end_date=day)
subject = Subject.objects.create(teacher=teacher, classroom=room, academic_term=term, section='A', subject_name='Networks', subject_code='E2E-T4')
camera = Camera.objects.create(classroom=room, camera_name='Front for scheduled class', position='front', ip_address='192.0.2.81')
start = max(now - timedelta(minutes=1), timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0))
ScheduledOccurrence.objects.create(subject=subject, local_date=day, starts_at=start, ends_at=now + timedelta(minutes=20))
ScheduleStation.objects.create(organization=org)
print(camera.pk)
`], { cwd: backend, encoding: 'utf8' }).trim().split(/\r?\n/)
  const cameraId = Number(lines.at(-1))
  expect(cameraId).toBeGreaterThan(0)
  const pdf = testInfo.outputPath('scheduled-lesson.pdf')
  await createMinimalPdf(pdf, 2)
  await page.route('**/api/auth/session-cameras/availability/', route => route.fulfill({ json: { cameras: [
    { camera_id: cameraId, state: 'available' },
  ] } }))

  async function signal(idle) {
    const work = await page.request.get('/api/auth/pipeline/work/?station=1', { headers: pipelineHeaders })
    expect(work.ok()).toBeTruthy()
    const { station_generation: generation, sessions } = await work.json()
    const response = await page.request.post('/api/auth/pipeline/station/signal/', {
      headers: pipelineHeaders, data: { component: 'controller', generation, idle },
    })
    expect(response.status()).toBe(204)
    return sessions
  }

  await login(page, 'e2e.scheduled')
  await page.goto('/session')
  await page.getByLabel('Title', { exact: true }).fill('Network lesson')
  await page.getByLabel('File', { exact: true }).setInputFiles(pdf)
  await page.getByRole('button', { name: 'Upload Presentation', exact: true }).click()
  await expect(page.getByText('Network lesson', { exact: true }).first()).toBeVisible()
  const classes = page.getByRole('region', { name: 'Today’s Classes' })
  await signal(true)
  await page.getByRole('button', { name: 'Refresh Classes' }).click()
  await expect(classes.getByText('Ready to prepare')).toBeVisible()
  const classDate = await classes.locator('time[datetime]').getAttribute('datetime')
  const dateLabel = new Intl.DateTimeFormat('en-PH', { weekday: 'long', month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' }).format(new Date(classDate))
  await expect(classes.locator('time[datetime]')).toHaveText(dateLabel)
  await classes.getByRole('button', { name: 'View Class' }).click()
  const details = page.getByRole('region', { name: 'Session Details' })
  await expect(details.getByText('E2E-T4 · A · Room E2E-410')).toBeVisible()
  await expect(details.locator(`time[datetime="${classDate}"]`)).toHaveText(dateLabel)
  await details.getByRole('button', { name: 'Prepare Session', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Start Session', exact: true })).toBeDisabled()
  const [work] = await signal(false)
  expect(work.active).toBe(false)
  async function cameraHeartbeat(state) {
    const response = await page.request.post('/api/auth/pipeline/cameras/heartbeat/', {
      headers: pipelineHeaders, data: { session_id: work.session_id, camera_id: cameraId, state, source_type: 'live', pipeline_version: 'browser-t4' },
    })
    expect(response.ok()).toBeTruthy()
  }
  await cameraHeartbeat('starting')
  await cameraHeartbeat('online')
  await expect(page.getByRole('button', { name: 'Start Session', exact: true })).toBeEnabled()
  const previewButton = page.getByRole('button', { name: 'Preview Front for scheduled class' })
  let previewRequests = 0
  page.on('request', request => {
    if (request.method() === 'GET' && request.url().endsWith('/preview/') && request.url().includes('/cameras/')) previewRequests += 1
  })
  async function openPreview() {
    const firstPoll = page.waitForResponse(response => response.request().method() === 'GET'
      && response.url().endsWith(`/cameras/${cameraId}/preview/`))
    await previewButton.click()
    expect([200, 204]).toContain((await firstPoll).status())
  }
  await openPreview()
  const preview = page.getByRole('dialog', { name: 'Front for scheduled class preview' })
  await expect(preview.getByRole('status')).toHaveText('Waiting for camera preview…')
  const jpeg = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = 160
    canvas.height = 90
    const context = canvas.getContext('2d')
    context.fillStyle = '#000000'
    context.fillRect(0, 0, 160, 90)
    return canvas.toDataURL('image/jpeg').split(',')[1]
  })
  async function publishPreview() {
    const [current] = await signal(false)
    const lease = current.cameras.find(camera => camera.camera_id === cameraId).preview_lease
    expect(lease).toBeTruthy()
    const response = await page.request.post(`/api/auth/pipeline/sessions/${work.session_id}/cameras/${cameraId}/preview/`, {
      headers: pipelineHeaders, data: {
        lease, jpeg, boxes: [{
          left: 250, top: 200, right: 750, bottom: 800, state: 'confirmed', track_id: 1,
          result: 'Attentive', raw_state: 'Engaged', state_score: 0.82,
          attention: 'LowerAttention', attention_margin: 0.4,
          features: { mean_yaw: -13.5, mean_pitch: 4, mean_roll: 1, mean_Gh: 0.12, mean_Gv: 0.24, bs_jawOpen: 0.12 },
          attention_features: Object.fromEntries(['mean', 'std'].flatMap(stat =>
            ['pitch', 'yaw', 'roll', 'Gh', 'Gv'].map(name => [`${stat}_${name}`, 0.5]))),
        }, { left: 0, top: 0, right: 120, bottom: 160, state: 'unclassified', track_id: 2 }],
      },
    })
    expect(response.status()).toBe(204)
  }
  await publishPreview()
  const picture = preview.getByRole('img')
  await expect(picture).toBeVisible()
  const borderGreen = () => picture.evaluate(canvas => canvas.getContext('2d').getImageData(40, 45, 1, 1).data[1])
  await expect.poll(borderGreen).toBeGreaterThan(180)
  const readings = preview.getByRole('region', { name: 'Pipeline readings' })
  await expect(readings).toContainText('Attentive')
  await expect(readings).toContainText('-13.50°')
  await expect(readings).toContainText('LowerAttention')
  await readings.getByText('Model inputs', { exact: true }).click()
  await expect(readings.getByText('jawOpen', { exact: true })).toBeVisible()
  await expect(readings.getByText('SD yaw', { exact: true })).toBeVisible()
  await readings.getByLabel('Track').selectOption('2')
  await expect(readings).toContainText('Facial measurements are unavailable')
  await preview.getByRole('checkbox', { name: 'Show detections' }).uncheck()
  await expect.poll(borderGreen).toBeLessThan(20)
  await page.setViewportSize({ width: 390, height: 844 })
  const previewBounds = await preview.boundingBox()
  expect(previewBounds.x).toBeGreaterThanOrEqual(0)
  expect(previewBounds.x + previewBounds.width).toBeLessThanOrEqual(390)
  await cameraHeartbeat('reconnecting')
  await expect(preview.getByRole('status')).toContainText('Preview unavailable')
  await expect(picture).toBeHidden()
  await page.keyboard.press('Escape')
  await expect(preview).toBeHidden()
  const requestsAtClose = previewRequests
  await page.waitForTimeout(850)
  expect(previewRequests).toBe(requestsAtClose)
  await page.setViewportSize({ width: 1440, height: 900 })
  await cameraHeartbeat('online')
  await page.getByRole('button', { name: 'Start Session', exact: true }).click()
  await expect(page.getByRole('button', { name: 'End Class', exact: true })).toBeVisible()
  await page.emulateMedia({ colorScheme: 'dark' })
  await expect(page.locator('html')).toHaveClass(/\bdark\b/)
  await openPreview()
  await expect(preview.getByRole('status')).toHaveText('Waiting for camera preview…')
  await publishPreview()
  await expect(picture).toBeVisible()
  await preview.getByRole('button', { name: 'Close Preview' }).click()
  await expect(previewButton).toBeFocused()
  await page.getByRole('button', { name: 'Next', exact: true }).click()
  await expect(page.getByText('Slide 2 of 2', { exact: true })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('button', { name: 'End Class', exact: true })).toBeVisible()
  await expect(page.getByText('Slide 2 of 2', { exact: true })).toBeVisible()
  const pilotUrl = '**/api/auth/schedule-pilot/'
  await page.route(pilotUrl, route => route.fulfill({ json: {
    enabled: true, configured: true, server_now: new Date(Date.now() + 45 * 60_000).toISOString(),
  } }))
  await page.getByRole('button', { name: 'Review End Class Options' }).click()
  await page.getByRole('button', { name: 'Save & Continue Later' }).click()
  await expect(page.getByText(/Class saved at slide 2/)).toBeVisible()
  await page.unroute(pilotUrl)
  expect(await signal(true)).toEqual([])
  await page.getByRole('button', { name: 'Refresh Classes' }).click()
  await expect(classes.getByText('Ready to prepare')).toBeVisible()
  await classes.getByRole('button', { name: 'Continue Lesson · Slide 2' }).click()
  const resumedResponse = page.waitForResponse(response => response.request().method() === 'POST' && /\/lessons\/\d+\/continue\/$/.test(response.url()))
  await details.getByRole('button', { name: 'Prepare Continuation', exact: true }).click()
  expect((await resumedResponse).status()).toBe(201)
  await expect(page.getByText('Slide 2 of 2', { exact: true })).toBeVisible()
  const [resumed] = await signal(false)
  expect(resumed.session_id).not.toBe(work.session_id)
  expect(resumed.active).toBe(false)
  await page.goto(`/analytics?session=${work.session_id}`)
  await expect(page.locator('dt').filter({ hasText: /^Planned$/ })).toBeVisible()
  await expect(page.locator('dt').filter({ hasText: /^Actual$/ })).toBeVisible()
  await page.goto('/reports')
  await page.getByRole('button', { name: 'Generate polished PDF' }).click()
  const report = page.getByRole('row').filter({ hasText: `Class #${work.session_id}` })
  await expect(report).toContainText('Planned')
  await expect(report).toContainText('Actual')
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    report.getByRole('link', { name: 'Download' }).click(),
  ])
  await download.saveAs(testInfo.outputPath('scheduled-report.pdf'))
})

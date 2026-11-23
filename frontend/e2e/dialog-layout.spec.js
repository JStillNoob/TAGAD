import { accounts, createMinimalPdf, expect, login, logout, test } from './support.js'

test.use({ actionTimeout: 10_000 })

async function expectCentered(page, name) {
  const dialog = page.getByRole('dialog', { name, exact: true })
  await expect(dialog).toBeVisible()
  const panel = dialog.locator('.app-dialog-panel')
  const box = await (await panel.count() ? panel : dialog).boundingBox()
  const viewport = await page.evaluate(() => ({
    width: document.documentElement.clientWidth,
    height: document.documentElement.clientHeight,
  }))
  expect(Math.abs(box.x + box.width / 2 - viewport.width / 2), `${name} horizontal center`).toBeLessThanOrEqual(2)
  expect(Math.abs(box.y + box.height / 2 - viewport.height / 2), `${name} vertical center`).toBeLessThanOrEqual(2)
  expect(box.x).toBeGreaterThanOrEqual(0)
  expect(box.y).toBeGreaterThanOrEqual(0)
  expect(box.width).toBeLessThanOrEqual(viewport.width)
  expect(box.height).toBeLessThanOrEqual(viewport.height)
  if (['Edit Classroom', 'Quick Classroom Setup', 'Your classroom session is about to begin', 'End this class?'].includes(name)) {
    await page.screenshot({ path: test.info().outputPath(`${name.replace(/\W+/g, '-')}-${viewport.width}.png`), animations: 'disabled' })
  }
  return dialog
}

async function inspectAndClose(page, button, title) {
  await button.click()
  const dialog = await expectCentered(page, title)
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
}

for (const [width, height, theme] of [
  [1920, 1080, 'light'], [768, 1024, 'dark'],
  [390, 844, 'light'], [390, 480, 'dark'],
]) {
  test(`management dialogs are centered at ${width}x${height} in ${theme} mode`, async ({ page }) => {
    test.setTimeout(120_000)
    await page.setViewportSize({ width, height })
    await page.addInitScript(theme => localStorage.setItem('tagad-theme', theme), theme)
    await login(page, accounts.organizationAdmin)
    await page.goto('/classes')
    for (const [button, title] of [
      ['Add Classroom', 'Add Classroom'], ['Add Subject', 'Add Subject'],
      ['Add Camera', 'Add Camera'], ['Quick Setup', 'Quick Classroom Setup'],
    ]) {
      await inspectAndClose(page, page.getByRole('button', { name: button, exact: true }), title)
    }
    for (const [tab, title] of [
      [/Classrooms/, 'Classroom'], [/Subjects/, 'Subject'], [/Cameras/, 'Camera'],
    ]) {
      await page.getByRole('tab', { name: tab }).click()
      const edit = title === 'Subject'
        ? page.getByTitle('Edit subject').first()
        : page.getByRole('button', { name: 'Edit', exact: true }).first()
      await inspectAndClose(page, edit, `Edit ${title}`)
      await inspectAndClose(page, page.getByRole('button', { name: 'Archive', exact: true }).first(), `Archive ${title.toLowerCase()}?`)
    }
    await page.goto('/users')
    await inspectAndClose(page, page.getByRole('button', { name: 'Add User', exact: true }), 'Add User')
    await inspectAndClose(page, page.getByRole('button', { name: 'Edit', exact: true }).first(), 'Edit User')
    await inspectAndClose(page, page.getByRole('button', { name: 'Deactivate', exact: true }).first(), 'Deactivate user?')
    await page.goto('/reports')
    await inspectAndClose(page, page.getByRole('button', { name: 'Delete', exact: true }).first(), 'Delete generated report?')
    await logout(page)
    await login(page, accounts.systemAdmin)
    await page.goto('/organizations')
    await inspectAndClose(page, page.getByRole('button', { name: 'Add Organization', exact: true }), 'Add Organization')
    await inspectAndClose(page, page.getByRole('button', { name: 'Edit', exact: true }).first(), 'Edit Organization')
    await inspectAndClose(page, page.getByRole('button', { name: 'Archive', exact: true }).first(), 'Archive organization?')
  })
}

test('session confirmation, countdown, and end dialogs stay centered after scrolling', async ({ page }, testInfo) => {
  test.setTimeout(120_000)
  const pdf = testInfo.outputPath('dialog-layout.pdf')
  await createMinimalPdf(pdf)
  await login(page, accounts.teacher)
  await page.goto('/session')
  await page.getByLabel('Title', { exact: true }).fill('Dialog Layout Lesson')
  await page.getByLabel('File', { exact: true }).setInputFiles(pdf)
  await page.getByRole('button', { name: 'Upload Presentation', exact: true }).click()
  const details = page.getByRole('region', { name: 'Session Details', exact: true })
  const subject = details.locator('select').first()
  await subject.selectOption(await subject.locator('option').filter({ hasText: 'E2E-IT101' }).getAttribute('value'))
  await page.getByRole('button', { name: 'Clear', exact: true }).click()
  await page.getByRole('button', { name: 'Prepare Session', exact: true }).click()
  for (const [width, height] of [[1920, 1080], [390, 480]]) {
    await page.setViewportSize({ width, height })
    await page.locator('main').evaluate(main => { main.style.minHeight = '2400px' })
    await page.evaluate(() => window.scrollTo(0, 600))
    await page.getByRole('button', { name: 'Change setup', exact: true }).evaluate(button => button.click())
    const cancel = await expectCentered(page, 'Cancel session preparation?')
    await cancel.getByRole('button', { name: 'Cancel', exact: true }).click()
    await page.getByRole('button', { name: 'Start Session', exact: true }).click()
    const countdown = await expectCentered(page, 'Your classroom session is about to begin')
    await countdown.getByRole('button', { name: 'Cancel session start', exact: true }).click()
  }
  await page.getByRole('button', { name: 'Start Session', exact: true }).click()
  await expect(page.getByRole('button', { name: 'End Class', exact: true })).toBeVisible()
  for (const [width, height] of [[1920, 1080], [390, 480]]) {
    await page.setViewportSize({ width, height })
    await page.getByRole('button', { name: 'End Class', exact: true }).click()
    const end = await expectCentered(page, 'End this class?')
    await end.getByRole('button', { name: 'Finish Lesson', exact: true }).click()
    const finish = await expectCentered(page, 'Finish this lesson?')
    await finish.getByRole('button', { name: 'Keep Teaching', exact: true }).click()
  }
  await page.getByRole('button', { name: 'End Class', exact: true }).click()
  const end = page.getByRole('dialog', { name: 'End this class?', exact: true })
  await end.getByRole('button', { name: 'Finish Lesson', exact: true }).click()
  await page.getByRole('dialog', { name: 'Finish this lesson?', exact: true }).getByRole('button', { name: 'Finish Lesson', exact: true }).click()
  await expect(page).toHaveURL(/\/analytics\?session=\d+$/)
})

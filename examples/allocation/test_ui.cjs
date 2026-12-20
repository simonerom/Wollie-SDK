// Run against an offline SDK preview containing fictional data.
const assert = require('node:assert/strict');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright-core');

async function check(browser, width) {
  const page = await browser.newPage({ offline: true, viewport: { width, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.setDefaultTimeout(5000);
  await page.goto(pathToFileURL(path.resolve(process.argv[2] || 'Allocation.html')).href);
  const app = page.frameLocator('#app');
  const label = app.getByLabel('Account name');
  const submit = app.getByRole('button', { name: 'Request review' });
  await app.getByText('2 of 4 priced positions above the threshold').waitFor();
  assert.equal(await app.locator('#total').textContent(), '$10,000.00');
  assert.equal(await app.locator('.above').count(), 2);
  assert.match(await app.locator('#coverage').textContent(), /without prices/);
  assert(await app.locator('body').evaluate(body => body.scrollWidth <= body.clientWidth + 1));
  if (process.env.SCREENSHOTS)
    await page.screenshot({path: path.join(process.env.SCREENSHOTS, width + '.png')});
  await app.getByRole('slider').press('ArrowRight');
  await app.getByText('1 of 4 priced positions above the threshold').waitFor();
  await app.getByRole('button', { name: 'Refresh' }).click();
  await app.getByText('1 of 4 priced positions above the threshold').waitFor();
  await label.fill('   ');
  assert(await submit.isDisabled());
  await label.fill(' Example account ');
  await submit.click();
  await app.getByText('Pending review in Wollie.', { exact: false }).waitFor();
  assert(await submit.isDisabled());
  assert.match(await page.locator('#status').textContent(), /add_account/);
  assert.deepEqual(JSON.parse(await page.locator('#details').textContent()), { label: 'Example account' });
  assert.deepEqual(errors, []);
  await page.close();
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME });
  try {
    for (const width of [320, 390, 1200]) await check(browser, width);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });

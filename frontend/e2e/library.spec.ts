import { test, expect } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';
const out = 'test-results/delivery';
test('local search, preview coordinates, duplicate groups and role restriction', async ({ page }) => {
  mkdirSync(out, { recursive: true });
  const shot = async (n: string) => {
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: out + '/' + n + '.png', fullPage: true });
  };
  await page.route('**/*', (route) =>
    new URL(route.request().url()).hostname === '127.0.0.1' ? route.continue() : route.abort(),
  );
  await page.goto('/');
  await expect(page.locator('.bar span')).toHaveText('Page 17');
  await expect(page.locator('.box')).toBeVisible();
  await page.locator('.paper img').evaluate((img: HTMLImageElement) => img.decode());
  await shot('desktop');
  await page.getByText('AX-850-B', { exact: true }).first().click();
  await expect(page.locator('.target')).toContainText('B42');
  await expect(page.locator('td')).toHaveCount(25);
  await shot('cell');
  await page.getByRole('button', { name: '71020' }).click();
  await expect(page.locator('.ocr')).toBeVisible();
  await page.locator('.paper img').evaluate((img: HTMLImageElement) => img.decode());
  await shot('scan');
  await page.setViewportSize({ width: 390, height: 850 });
  await shot('mobile');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.setViewportSize({ width: 1440, height: 990 });
  for (const code of ['空调保养', 'penyelenggaraan']) {
    await page.getByRole('button', { name: code }).click();
    await expect(page.locator('.excerpt mark')).toHaveText(code);
  }
  await page.locator('.dup').click();
  await expect(page.locator('dialog')).toContainText('Calibration copy.txt');
  await page.getByLabel('Close').click();
  await page.getByRole('button', { name: 'PAYROLLORCHID' }).click();
  await expect(page.getByText('0 matches')).toBeVisible();
  await shot('restricted');
  await page.getByLabel('Demo role').selectOption('finance');
  await page.getByRole('button', { name: 'PAYROLLORCHID' }).click();
  await expect(page.locator('.excerpt mark')).toHaveText('PAYROLLORCHID');
  const download = page.waitForEvent('download');
  await page.getByText('CSV', { exact: true }).click();
  const path = out + '/finance.csv';
  await (await download).saveAs(path);
  expect(readFileSync(path, 'utf8')).toContain('Benefits.txt');
});

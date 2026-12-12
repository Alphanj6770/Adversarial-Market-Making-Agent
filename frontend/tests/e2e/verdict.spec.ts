import { expect, test } from '@playwright/test';

test.describe('Page 1: Overview / Verdict', () => {
  test('renders verdict content cleanly offline with zero console errors', async ({ page }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    const externalRequests: string[] = [];
    const badResponses: string[] = [];

    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        consoleErrors.push(msg.text());
      }
    });
    page.on('pageerror', (err) => {
      pageErrors.push(err.message);
    });
    page.on('request', (req) => {
      const url = req.url();
      const isBundleAsset =
        url === 'http://127.0.0.1:4173/' ||
        url.startsWith('http://127.0.0.1:4173/assets/') ||
        url.startsWith('http://127.0.0.1:4173/data/');
      if (!isBundleAsset && !url.startsWith('data:')) {
        externalRequests.push(url);
      }
    });
    page.on('response', (res) => {
      if (res.status() >= 400) {
        badResponses.push(`${res.status()} ${res.url()}`);
      }
    });

    await page.goto('/#/phase2');

    await expect(page.getByTestId('synthetic-badge')).toContainText(
      'Synthetic simulation, not market data',
    );
    await expect(page.getByTestId('verdict-headline-card')).toContainText(
      'Central hypothesis not supported',
    );
    await expect(page.getByTestId('primary-seed-ci')).toContainText('\u22122.3 to +2.1');
    await expect(page.getByTestId('verdict-headline-card')).toContainText('\u22120.2');

    // Candidate vs baseline comparison cards from policies.json
    await expect(page.getByTestId('stat-card-pnl-mean')).toContainText('+97.6');
    await expect(page.getByTestId('stat-card-pnl-mean')).toContainText('+88.9');
    await expect(page.getByTestId('stat-card-sharpe-like')).toContainText('1.68');
    await expect(page.getByTestId('stat-card-sharpe-like')).toContainText('1.93');
    await expect(page.getByTestId('stat-card-rms-inv')).toContainText('1.95');
    await expect(page.getByTestId('stat-card-rms-inv')).toContainText('1.03');
    await expect(page.getByTestId('stat-card-uptime')).toContainText('69.7%');
    await expect(page.getByTestId('stat-card-uptime')).toContainText('79.1%');

    // Forest plot actually renders SVG whisker geometries
    const marksLayer = page.getByTestId('forest-marks-layer');
    await expect(marksLayer).toBeVisible();
    const svgCircles = marksLayer.locator('circle');
    expect(await svgCircles.count()).toBe(11);
    const svgRects = marksLayer.locator('rect');
    expect(await svgRects.count()).toBeGreaterThanOrEqual(11);

    // 1-click switch to Table view
    await page.getByTestId('forest-tab-table').click();
    await expect(page.getByTestId('forest-table-panel')).toBeVisible();
    await expect(page.getByTestId('forest-table-panel')).toContainText('s3 \u2212 s3_alpha');
    await expect(page.getByTestId('forest-table-panel')).toContainText('0.038');

    // Theme toggle switches root dark class cleanly
    const htmlEl = page.locator('html');
    const wasDark = await htmlEl.evaluate((el) => el.classList.contains('dark'));
    await page.getByRole('button', { name: /Switch to (dark|light) theme/ }).click();
    const isNowDark = await htmlEl.evaluate((el) => el.classList.contains('dark'));
    expect(isNowDark).toBe(!wasDark);

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    expect(externalRequests).toEqual([]);
    expect(badResponses).toEqual([]);
  });

  test('refuses to render when index.json schema_version !== 1', async ({ page }) => {
    await page.route('**/data/index.json', async (route) => {
      const response = await route.fetch();
      const json = await response.json();
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...json, schema_version: 99 }),
      });
    });

    await page.goto('/#/phase2');
    await expect(page.getByTestId('synthetic-badge')).toBeVisible();
    await expect(page.getByTestId('data-error-alert')).toContainText('data/index.json');
    await expect(page.getByTestId('data-error-alert')).toContainText('schema_version');
    await expect(page.getByTestId('verdict-headline-card')).toHaveCount(0);
  });

  test('displays named error when verdict.json is malformed', async ({ page }) => {
    await page.route('**/data/verdict.json', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: '{bad json',
      });
    });

    await page.goto('/#/phase2');
    await expect(page.getByTestId('data-error-alert')).toContainText('data/verdict.json');
    await expect(page.getByTestId('verdict-headline-card')).toHaveCount(0);
  });
});

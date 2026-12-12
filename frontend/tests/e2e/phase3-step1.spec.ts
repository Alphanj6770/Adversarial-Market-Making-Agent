import { expect, test } from '@playwright/test';

const PHASE3_ROUTES = [
  '/#/phase3',
  '/#/phase3/policies',
  '/#/phase3/behaviour',
  '/#/phase3/robustness',
  '/#/phase3/training',
  '/#/phase3/h2h',
  '/#/phase3/episodes',
  '/#/phase3/safety',
];

test.describe('Phase 3 Step 1: Sidebar groups, routes, and isolation', () => {
  test('sidebar renders both groups in order and navigates all Phase 3 routes cleanly', async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    const badRequests: string[] = [];
    const badResponses: string[] = [];

    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        consoleErrors.push(msg.text());
      }
    });
    page.on('pageerror', (err) => pageErrors.push(err.message));
    page.on('request', (req) => {
      const url = req.url();
      const allowed =
        url === 'http://127.0.0.1:4173/' ||
        url.startsWith('http://127.0.0.1:4173/assets/') ||
        url.startsWith('http://127.0.0.1:4173/data/') ||
        url.startsWith('data:');
      if (!allowed) {
        badRequests.push(url);
      }
    });
    page.on('response', (res) => {
      if (res.status() >= 400) {
        badResponses.push(`${res.status()} ${res.url()}`);
      }
    });

    await page.goto('/#/phase3');
    await expect(page.getByTestId('synthetic-badge')).toContainText(
      'Synthetic simulation, not market data',
    );

    // Check sidebar group labels and order (Phase 3 above Phase 2)
    const sidebarText = await page.locator('[data-slot="sidebar"]').innerText();
    const p3Pos = sidebarText.indexOf('Phase 3: learned policy');
    const p2Pos = sidebarText.indexOf('Phase 2: analytical policies');
    expect(p3Pos).toBeGreaterThan(-1);
    expect(p2Pos).toBeGreaterThan(p3Pos);

    for (const route of PHASE3_ROUTES) {
      await page.goto(route);
      await expect(page.getByTestId('synthetic-badge')).toBeVisible();
    }

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    expect(badRequests).toEqual([]);
    expect(badResponses).toEqual([]);
  });

  test('corrupted Phase 3 index blocks Phase 3 with named error while Phase 2 still works', async ({
    page,
  }) => {
    await page.route('**/data/phase3/index.json', async (route) => {
      const response = await route.fetch();
      const json = await response.json();
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...json, schema_version: 9 }),
      });
    });

    await page.goto('/#/phase3');
    await expect(page.getByTestId('data-error-alert')).toContainText('data/phase3/index.json');
    await expect(page.getByTestId('data-error-alert')).toContainText('schema_version');

    await page.goto('/#/phase2');
    await expect(page.getByTestId('verdict-headline-card')).toContainText(
      'Central hypothesis not supported',
    );
  });
});

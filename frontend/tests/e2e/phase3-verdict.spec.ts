import { expect, test } from '@playwright/test';

test.describe('Phase 3 Page 1: Verdict', () => {
  test('renders headline, four limits above fold at 1440x900, promotion checklist, cards, and forest plot', async ({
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

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/phase3');

    await expect(page.getByTestId('synthetic-badge')).toContainText(
      'Synthetic simulation, not market data',
    );
    await expect(page.getByTestId('phase3-headline-card')).toContainText(
      'Learned switching beats the frozen S4, modestly',
    );
    await expect(page.getByTestId('phase3-headline-card')).toContainText('+6.8');
    await expect(page.getByTestId('phase3-primary-ci')).toContainText('+4.8 to +8.8');
    await expect(page.getByTestId('phase3-sample-count')).toContainText('1,000 episodes');

    // Four limits card must be visible without scrolling at 1440x900
    const limitsCard = page.getByTestId('phase3-limits-card');
    await expect(limitsCard).toBeVisible();
    for (let i = 0; i < 4; i++) {
      await expect(page.getByTestId(`phase3-limit-${i}`)).toBeVisible();
    }
    const limitsBox = await limitsCard.boundingBox();
    expect(limitsBox).not.toBeNull();
    expect((limitsBox?.y ?? 999) + (limitsBox?.height ?? 999)).toBeLessThanOrEqual(900);

    // 8 of 8 promotion clauses
    await expect(page.getByTestId('phase3-promotion-card')).toContainText('8 of 8 pass');

    // Four comparison cards: s5h vs s4_joint
    await expect(page.getByTestId('p3-stat-pnl-mean')).toContainText('+96.1');
    await expect(page.getByTestId('p3-stat-pnl-mean')).toContainText('+89.3');
    await expect(page.getByTestId('p3-stat-score-j')).toContainText('86.2');
    await expect(page.getByTestId('p3-stat-score-j')).toContainText('75.1');
    await expect(page.getByTestId('p3-stat-rms-inv')).toContainText('1.64');
    await expect(page.getByTestId('p3-stat-rms-inv')).toContainText('1.92');
    await expect(page.getByTestId('p3-stat-worst5')).toContainText('\u22127.2');
    await expect(page.getByTestId('p3-stat-worst5')).toContainText('50');

    // Forest plot renders edge clipping arrows for bandit and 20 in-bounds dots
    const marksLayer = page.getByTestId('forest-marks-layer');
    await expect(marksLayer).toBeVisible();
    expect(await page.getByTestId('forest-clip-left').count()).toBeGreaterThanOrEqual(1);
    expect(await page.getByTestId('forest-clip-right').count()).toBeGreaterThanOrEqual(1);

    // Table view shows s5h - s4_tuned not surviving Holm adjustment
    await page.getByTestId('forest-tab-table').click();
    const tablePanel = page.getByTestId('forest-table-panel');
    await expect(tablePanel).toContainText('s5h \u2212 s4_tuned');
    await expect(tablePanel).toContainText('\u22122.7');
    await expect(tablePanel).toContainText('[\u22125.1, \u22120.4]');
    await expect(tablePanel).toContainText('0.165');
    await expect(tablePanel).toContainText('<0.001');
    await expect(tablePanel).toContainText('Does not survive Holm');

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    expect(badRequests).toEqual([]);
    expect(badResponses).toEqual([]);
  });

  test('named error on corrupt phase3 verdict leaves Phase 2 functional', async ({ page }) => {
    await page.route('**/data/phase3/verdict.json', async (route) => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: '{corrupt' });
    });

    await page.goto('/#/phase3');
    await expect(page.getByTestId('data-error-alert')).toContainText('data/phase3/verdict.json');

    await page.goto('/#/phase2');
    await expect(page.getByTestId('verdict-headline-card')).toContainText(
      'Central hypothesis not supported',
    );
  });
});

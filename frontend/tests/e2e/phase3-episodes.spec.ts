import { expect, test } from '@playwright/test';

test.describe('Phase 3 Page 7: Episode explorer', () => {
  test('renders balanced-s5h & trend-s4_joint values, behaviour strip, and RL decision panel', async ({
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
    await page.goto('/#/phase3/episodes/balanced-s5h?d=2');

    await expect(page.getByTestId('episode-fills-count')).toContainText('118');
    await expect(page.getByTestId('episode-terminal-pnl')).toContainText('+123.2 ticks');
    await expect(page.getByTestId('rl-override-sentence')).toContainText(
      "Changed S4's quote to: Cautious (S2)",
    );
    await expect(page.getByTestId('rl-option-s2_fee')).toContainText('Chosen');
    await expect(page.getByTestId('rl-option-s4_joint')).toContainText('S4');

    // Behaviour strip & SVG layers rendered: overrides use behaviour colors, same-as-S4 is grey, unasked is empty
    await expect(page.getByTestId('episode-behaviour-strip-layer')).toBeVisible();
    await expect(page.getByTestId('episode-behaviour-strip')).toContainText('Same quote as S4');
    expect(await page.getByTestId('behaviour-segment-override').count()).toBeGreaterThan(10);
    expect(await page.getByTestId('behaviour-segment-same').count()).toBeGreaterThan(10);
    const sameSegmentFill = await page
      .getByTestId('behaviour-segment-same')
      .first()
      .locator('rect')
      .first()
      .getAttribute('fill');
    expect(sameSegmentFill).toBe('var(--incumbent)');

    const unaskedCount = await page.getByTestId('behaviour-segment-unasked').count();
    if (unaskedCount > 0) {
      const unaskedFill = await page
        .getByTestId('behaviour-segment-unasked')
        .first()
        .locator('rect')
        .first()
        .getAttribute('fill');
      expect(unaskedFill).toBe('transparent');
    }

    // Order book shows "our price" label instead of ambiguous "ours"
    await expect(page.getByTestId('episode-orderbook-card')).toContainText('our price');
    await expect(page.getByTestId('episode-orderbook-card')).not.toContainText('· ours');

    // First Y-axis (price) ticks are evenly spaced round numbers
    const priceTicksLocator = page
      .getByTestId('episode-charts-card')
      .locator('.recharts-wrapper')
      .first()
      .locator('.recharts-yAxis-tick-labels .recharts-cartesian-axis-tick-value');
    await expect(priceTicksLocator.first()).toBeVisible();
    const priceTicks = await priceTicksLocator.allTextContents();
    const priceNums = priceTicks.map((t) => Number(t));
    expect(priceNums.length).toBeGreaterThanOrEqual(3);
    expect(new Set(priceNums.slice(1).map((v, i) => v - priceNums[i])).size).toBe(1);

    // Jump to next override updates URL decision query and stays valid
    await page.getByTestId('next-override-btn').click();
    await expect(page.getByTestId('decision-panel-s5h')).toContainText('decision #');
    expect(page.url()).toMatch(/\?d=\d+/);

    // Toggle hidden fundamental on
    await expect(page.getByTestId('episode-hidden-fundamental-layer')).toHaveCount(0);
    await page.getByTestId('toggle-hidden-fundamental').click();
    await expect(page.getByTestId('episode-hidden-fundamental-layer')).toBeVisible();

    // Side-by-side comparison mode shows S4 counterpart panel
    await page.getByTestId('mode-side-by-side').click();
    await expect(page.getByTestId('decision-panel-s4_joint')).toBeVisible();

    // Spot check trend-s4_joint directly
    await page.goto('/#/phase3/episodes/trend-s4_joint?d=2');
    await expect(page.getByTestId('episode-fills-count')).toContainText('79');
    await expect(page.getByTestId('episode-terminal-pnl')).toContainText('+171.5 ticks');
    await expect(page.getByTestId('s4-choice-section')).toBeVisible();

    // Without ?d= in URL, lands on first override (#2) or first quote decision (#2), never #0
    await page.goto('/#/phase3/episodes/balanced-s5h');
    await expect(page.getByTestId('decision-panel-s5h')).toContainText('decision #2');
    await expect(page.getByTestId('rl-choice-section')).toBeVisible();

    await page.goto('/#/phase3/episodes/balanced-s4_joint');
    await expect(page.getByTestId('decision-panel-s4_joint')).toContainText('decision #2');
    await expect(page.getByTestId('s4-choice-section')).toBeVisible();

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    expect(badRequests).toEqual([]);
    expect(badResponses).toEqual([]);
  });

  test('shows named error when episode decisions JSON is invalid', async ({ page }) => {
    await page.route('**/data/phase3/episodes/balanced-s5h/decisions.json', async (route) => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: '{"bad": 1}' });
    });

    await page.goto('/#/phase3/episodes/balanced-s5h');
    await expect(page.getByTestId('data-error-alert')).toContainText(
      'data/phase3/episodes/balanced-s5h/decisions.json',
    );
  });
});

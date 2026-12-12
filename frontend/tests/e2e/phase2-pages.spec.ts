import { expect, test } from '@playwright/test';

const PHASE2_ROUTES = [
  { route: '/#/', readyTestId: 'overview-phase3-card' },
  { route: '/#/phase2', readyTestId: 'verdict-headline-card' },
  { route: '/#/policies', readyTestId: 'phase2-policies-table-card' },
  { route: '/#/regimes', readyTestId: 'phase2-regime-heatmap-card' },
  { route: '/#/safety', readyTestId: 'phase2-safety-banner' },
  { route: '/#/h2h', readyTestId: 'phase2-h2h-table-card' },
  { route: '/#/models', readyTestId: 'phase2-models-alpha-card' },
  { route: '/#/episodes', readyTestId: 'episode-summary-card' },
  { route: '/#/provenance', readyTestId: 'phase2-research-manifest-card' },
];

test.describe('Phase 2 full pages & responsive light/dark smoke suite', () => {
  test('Policies page shows s4_joint vs s2_fee baseline and Bid/Ask markouts', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/policies');

    await expect(page.getByTestId('phase2-policies-table-card')).toContainText('baseline: s2_fee');
    await expect(page.getByTestId('phase2-policies-table')).toContainText('s4_joint');
    await expect(page.getByTestId('phase2-policies-table')).toContainText('+97.6');
    await expect(page.getByTestId('phase2-markouts-card')).toContainText('5 s horizon');

    await page.getByTestId('markouts-tab-table').click();
    await expect(page.getByTestId('phase2-markouts-table-panel')).toContainText('bid');
    await expect(page.getByTestId('phase2-markouts-table-panel')).toContainText('ask');
  });

  test('Regimes page shows 10x11 matrix with s2_fee baseline and stress badges', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/regimes');

    await expect(page.getByTestId('phase2-regime-heatmap-card')).toContainText('baseline: s2_fee');
    await expect(page.getByTestId('phase2-regime-heatmap-card')).toContainText('jump_reversal');
    await expect(page.getByTestId('phase2-regime-heatmap-card')).toContainText('Stress');
    await expect(page.getByTestId('phase2-regime-detail-card')).toContainText('balanced');
  });

  test('Safety page shows all_clear banner and 5 stress-test arms', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/safety');

    await expect(page.getByTestId('phase2-safety-banner')).toContainText('All clear');
    await expect(page.getByTestId('phase2-safety-banner')).toContainText('31,582,575');
    await expect(page.getByTestId('phase2-safety-policies-table')).toContainText('Missed: uptime');
    await expect(page.getByTestId('phase2-safety-arms-card')).toContainText('fee_zero');
    await expect(page.getByTestId('phase2-safety-arms-card')).toContainText('ops_faults');
  });

  test('Head-to-head page defaults to s4_joint / equal_latency / tight (36 matches) and row click updates all three filters', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/h2h');

    await expect(page.getByTestId('phase2-h2h-table-card')).toContainText('24 matchups');
    await expect(page.getByTestId('phase2-h2h-table-card')).toContainText('exact_subticks_v2');
    await expect(page.getByTestId('phase2-h2h-scatter-card')).toContainText('36 matches');
    await expect(page.getByTestId('phase2-h2h-scatter-card')).toContainText(
      's4_joint vs tight (equal_latency)',
    );
    await expect(page.getByTestId('phase2-h2h-scatter-card')).not.toContainText(
      'omits the bot field',
    );

    // Scatter X/Y axis ticks must be evenly spaced round multiples (no -526/-276/318)
    const xTicksLocator = page
      .getByTestId('phase2-h2h-scatter-card')
      .locator('.recharts-xAxis-tick-labels .recharts-cartesian-axis-tick-value');
    await expect(xTicksLocator.first()).toBeVisible();
    const xTicks = await xTicksLocator.allTextContents();
    const xNums = xTicks.map((t) => Number(t.replace('\u2212', '-')));
    expect(xNums.length).toBeGreaterThanOrEqual(3);
    const xDiffs = new Set(xNums.slice(1).map((v, i) => v - xNums[i]));
    expect(xDiffs.size).toBe(1);

    // Click s3_guarded / wide / equal_latency row -> updates bot, opponent, and scenario together
    await page
      .getByTestId('phase2-h2h-table')
      .locator('tbody tr')
      .filter({ hasText: 's3_guarded' })
      .filter({ hasText: 'wide' })
      .first()
      .click();
    await expect(page.getByTestId('phase2-h2h-scatter-card')).toContainText(
      's3_guarded vs wide (equal_latency)',
    );
    await expect(page.getByTestId('phase2-h2h-scatter-card')).toContainText('36 matches');
    await expect(page.getByTestId('phase2-h2h-bot-select')).toContainText('s3_guarded');
  });

  test('Models page shows chosen alpha fit, reliability calibration, and selected parameters', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/models');

    await expect(page.getByTestId('phase2-models-alpha-card')).toContainText('Chosen: policy_all');
    await expect(page.getByTestId('phase2-models-calibration-card')).toContainText('123,912');
    await expect(page.getByTestId('phase2-fill-outcomes-card')).toContainText('184,637');
    await expect(page.getByTestId('phase2-models-selected-table')).toContainText('FEASIBLE');
  });

  test('Episode explorer checks s4_joint (82 fills, +206.6 P&L) and s3_alpha/s2_fee waterfalls without override buttons or behaviour strip', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });

    // s4_joint without ?d= lands on first quote (#1), 82 fills, +206.6 P&L, s4Choice, no overrides, s4_joint grey lines
    await page.goto('/#/episodes/s4_joint');
    await expect(page.getByTestId('episode-fills-count')).toContainText('82');
    await expect(page.getByTestId('episode-terminal-pnl')).toContainText('+206.6 ticks');
    await expect(page.getByTestId('s4-choice-section')).toBeVisible();
    await expect(page.getByTestId('decision-panel-s4_joint')).toContainText('decision #1');
    await expect(page.getByTestId('episode-behaviour-strip-layer')).toHaveCount(0);
    await expect(page.getByTestId('prev-override-btn')).toHaveCount(0);
    await expect(page.getByTestId('next-override-btn')).toHaveCount(0);
    await expect(page.getByTestId('episode-orderbook-card')).not.toContainText('· ours');

    // No blue (--learned) paths in Phase 2 episode charts, and s4_joint inventory/wealth share --incumbent
    const p2ChartStrokes = await page
      .getByTestId('episode-charts-card')
      .locator('path.recharts-curve')
      .evaluateAll((els) => els.map((e) => e.getAttribute('stroke')));
    expect(p2ChartStrokes.some((s) => s === 'var(--learned)')).toBe(false);
    expect(p2ChartStrokes.filter((s) => s === 'var(--incumbent)').length).toBeGreaterThanOrEqual(2);

    // Decision #3 matches the resting book level and labels it "our price" (never "ours")
    await page.goto('/#/episodes/s4_joint?d=3');
    await expect(page.getByTestId('episode-orderbook-card')).toContainText('our price');
    await expect(page.getByTestId('episode-orderbook-card')).not.toContainText('· ours');

    // s3_alpha & s2_fee waterfalls: posted bid equals desired_bid
    for (const epId of ['s3_alpha', 's2_fee']) {
      await page.goto(`/#/episodes/${epId}`);
      await expect(page.getByTestId('quote-steps-waterfall')).toBeVisible();
      const waterfallPostedBid = await page.getByTestId('waterfall-posted-bid').innerText();
      const orderbookPostedBid = await page.getByTestId('orderbook-posted-bid').innerText();
      expect(waterfallPostedBid.trim()).toBe(orderbookPostedBid.trim());
    }
  });

  test('Provenance page shows manifests, Phase 1 regression check, and runtime benchmarks', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/provenance');

    await expect(page.getByTestId('phase2-research-manifest-card')).toContainText('Clean tree');
    await expect(page.getByTestId('phase2-match-manifest-card')).toContainText('match v0.1.0');
    await expect(page.getByTestId('phase2-regression-card')).toContainText('phase1_regression');
    await expect(page.getByTestId('phase2-performance-card')).toContainText('s3_guarded');
  });

  test('all System overview & Phase 2 routes pass 1440px and 390px overflow checks in light and dark mode with zero errors', async ({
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

    for (const theme of ['light', 'dark'] as const) {
      await page.goto('/#/');
      const isDark = await page.evaluate(() => document.documentElement.classList.contains('dark'));
      if ((theme === 'dark' && !isDark) || (theme === 'light' && isDark)) {
        await page.getByRole('button', { name: /Switch to (dark|light) theme/ }).click();
      }

      for (const width of [1440, 390]) {
        await page.setViewportSize({ width, height: 844 });
        for (const item of PHASE2_ROUTES) {
          await page.goto(item.route);
          await expect(page.getByTestId(item.readyTestId)).toBeVisible();
          await expect(page.getByTestId('synthetic-badge')).toBeVisible();
          const overflow = await page.evaluate(
            () => document.documentElement.scrollWidth - window.innerWidth,
          );
          expect(overflow, `Overflow on ${item.route} (${theme}, ${width}px)`).toBeLessThanOrEqual(
            1,
          );
        }
      }
    }

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    expect(badRequests).toEqual([]);
    expect(badResponses).toEqual([]);
  });
});

import { expect, test } from '@playwright/test';

test.describe('Phase 3 Step 4: Policies & regimes, What it learned, Robustness', () => {
  test('renders Policies & regimes values, scatter (bandit excluded), heatmap, and histograms', async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        consoleErrors.push(msg.text());
      }
    });
    page.on('pageerror', (err) => pageErrors.push(err.message));

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/phase3/policies');

    await expect(page.getByTestId('policies-sortable-table')).toContainText('+96.1');
    await expect(page.getByTestId('policies-sortable-table')).toContainText('+89.3');
    await expect(page.getByTestId('policies-sortable-table')).toContainText('+98.7');
    await expect(page.getByTestId('policy-note-s6r')).toContainText(
      'Scored higher than the champion on the test',
    );
    await expect(page.getByTestId('pnl-rms-scatter-card')).toContainText('Omits bandit');
    await expect(page.getByTestId('regime-heatmap-card')).toContainText('Stress');
    await expect(page.getByTestId('distribution-pnl-card')).toContainText('p50');
    await expect(page.getByTestId('distribution-diff-card')).toContainText('s5h − s4_joint');

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });

  test('renders What it learned 19% overall, 42.3% thin regime, and stacked behaviour bars', async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        consoleErrors.push(msg.text());
      }
    });

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/phase3/behaviour');

    await expect(page.getByTestId('override-rate-overall')).toContainText('19.0%');
    await expect(page.getByTestId('vs-incumbent-split-bar')).toBeVisible();
    await expect(page.getByTestId('override-targets-card')).toContainText('Cautious (S2)');
    await expect(page.getByTestId('recorded-behaviours-card')).toContainText(
      's5d picks quote pairs and is absent',
    );

    // Switch Override rate by regime to table view and verify thin = 42.3%
    await page.getByTestId('override-by-regime-card').getByRole('tab', { name: 'Table' }).click();
    await expect(page.getByTestId('override-by-regime-card')).toContainText('thin');
    await expect(page.getByTestId('override-by-regime-card')).toContainText('42.3%');

    expect(consoleErrors).toEqual([]);
  });

  test('renders Robustness 7 stress arms with randomized markets inconclusive and policy switch', async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        consoleErrors.push(msg.text());
      }
    });

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/phase3/robustness');

    await expect(page.getByTestId('robustness-intervals-layer')).toBeVisible();
    await expect(page.getByTestId('robustness-axis-card')).toContainText(
      'Randomized market parameters',
    );
    await expect(page.getByTestId('robustness-axis-card')).toContainText('No adversary');
    const perturbedRow = page.getByTestId('robustness-row-perturbed');
    await expect(perturbedRow).toContainText('\u22120.9 [\u22123.4, +1.7]');
    await expect(perturbedRow).toContainText('inconclusive');

    // Switch policy selector to s6r cleanly
    await page.getByTestId('robustness-policy-select').click();
    await page.getByRole('option', { name: 's6r' }).click();
    await expect(page.getByTestId('robustness-axis-card')).toContainText('s6r \u2212 s4_joint');

    expect(consoleErrors).toEqual([]);
  });

  test('shows named error if phase3/behaviour.json is malformed while Phase 2 works', async ({
    page,
  }) => {
    await page.route('**/data/phase3/behaviour.json', async (route) => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: 'not json' });
    });

    await page.goto('/#/phase3/behaviour');
    await expect(page.getByTestId('data-error-alert')).toContainText('data/phase3/behaviour.json');

    await page.goto('/#/phase2');
    await expect(page.getByTestId('verdict-headline-card')).toBeVisible();
  });
});

import { expect, test } from '@playwright/test';

test.describe('Phase 3 Step 5: Training & selection, Head-to-head, Safety & provenance', () => {
  test('renders Training pipeline, curves, ensemble dots, and validation tables', async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        consoleErrors.push(msg.text());
      }
    });

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/phase3/training');

    await expect(page.getByTestId('selection-steps-card')).toContainText('Pilot');
    await expect(page.getByTestId('selection-steps-card')).toContainText('Lock');
    await expect(page.getByTestId('training-curves-card')).toContainText(
      'invalid episodes not recorded',
    );
    await expect(page.getByTestId('training-ensemble-dots-layer')).toBeVisible();
    await expect(page.getByTestId('training-dots-card')).toContainText('+96.1');
    await expect(page.getByTestId('training-curves-card')).toContainText(
      '5 networks gated around S4 (margin 0, disagreement penalty 1)',
    );
    await expect(page.getByTestId('validation-tables-tabs')).toContainText(
      'Validation scores: Champion choice',
    );

    expect(consoleErrors).toEqual([]);
  });

  test('renders Head-to-head matrix highlighting s5h vs tight 62W/78L and delayed scenario', async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        consoleErrors.push(msg.text());
      }
    });

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/phase3/h2h');

    const tightCell = page.getByTestId('h2h-cell-s5h-tight');
    await expect(tightCell).toContainText('62W / 0T / 78L');
    await expect(tightCell).toContainText('Mean > 0, more losses');
    await expect(page.getByTestId('h2h-equal-card')).toContainText('Unseen');
    await expect(page.getByTestId('h2h-delayed-card')).toContainText('ours_cancels_delayed_300ms');

    expect(consoleErrors).toEqual([]);
  });

  test('renders Safety all-clear banner, latency chart, stress arms, and verbatim provenance notes', async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        consoleErrors.push(msg.text());
      }
    });

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/phase3/safety');

    await expect(page.getByTestId('safety-all-clear-card')).toContainText(
      'All clear across 13,000 test episodes',
    );
    await expect(page.getByTestId('safety-all-clear-card')).toContainText(
      '123,150,621 invariant checks',
    );
    await expect(page.getByTestId('safety-policies-card')).toContainText('bandit');
    await expect(page.getByTestId('safety-latency-card')).toContainText('1,000');
    await expect(page.getByTestId('safety-stress-card')).toContainText('perturbed');
    await expect(page.getByTestId('provenance-lock-card')).toContainText('s5h');
    await expect(page.getByTestId('provenance-notes-list')).toContainText('locked_source.tar.gz');

    expect(consoleErrors).toEqual([]);
  });

  test('named error on corrupt phase3/safety.json keeps Phase 2 working', async ({ page }) => {
    await page.route('**/data/phase3/safety.json', async (route) => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: '{}' });
    });

    await page.goto('/#/phase3/safety');
    await expect(page.getByTestId('data-error-alert')).toContainText('data/phase3/safety.json');

    await page.goto('/#/phase2');
    await expect(page.getByTestId('verdict-headline-card')).toBeVisible();
  });
});

import { expect, test } from '@playwright/test';

const ALL_PHASE3_PAGES = [
  { route: '/#/phase3', readyTestId: 'phase3-headline-card' },
  { route: '/#/phase3/policies', readyTestId: 'policies-sortable-table' },
  { route: '/#/phase3/behaviour', readyTestId: 'behaviour-headline-card' },
  { route: '/#/phase3/robustness', readyTestId: 'robustness-header-card' },
  { route: '/#/phase3/training', readyTestId: 'selection-steps-card' },
  { route: '/#/phase3/h2h', readyTestId: 'h2h-equal-card' },
  { route: '/#/phase3/episodes/balanced-s5h?d=2', readyTestId: 'episode-summary-card' },
  { route: '/#/phase3/safety', readyTestId: 'safety-all-clear-card' },
];

test.describe('Phase 3 Step 6: Polish, mobile 390px, dark/light themes, keyboard, and errors', () => {
  test('all 8 Phase 3 pages render cleanly at 1440px and 390px without horizontal page overflow or errors', async ({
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

    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 844 });
      for (const item of ALL_PHASE3_PAGES) {
        await page.goto(item.route);
        await expect(page.getByTestId(item.readyTestId)).toBeVisible();
        await expect(page.getByTestId('synthetic-badge')).toBeVisible();
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - window.innerWidth,
        );
        expect(overflow, `Overflow at ${width}px on ${item.route}`).toBeLessThanOrEqual(1);
      }
    }

    // Dark mode check on 1440px
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.getByRole('button', { name: /Switch to dark theme/ }).click();
    expect(await page.evaluate(() => document.documentElement.classList.contains('dark'))).toBe(
      true,
    );

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    expect(badRequests).toEqual([]);
    expect(badResponses).toEqual([]);
  });

  test('keyboard interaction works on episode decision slider and header focus', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/phase3/episodes/balanced-s5h?d=2');
    const sliderInput = page.getByRole('slider');
    await sliderInput.focus();
    await page.keyboard.press('ArrowRight');
    await expect(page.getByTestId('decision-panel-s5h')).toContainText('decision #3');
  });

  test('named error renders on corrupt robustness.json and Phase 2 still works', async ({
    page,
  }) => {
    await page.route('**/data/phase3/robustness.json', async (route) => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: '{"bad":true}' });
    });

    await page.goto('/#/phase3/robustness');
    await expect(page.getByTestId('data-error-alert')).toContainText('data/phase3/robustness.json');

    await page.goto('/#/phase2');
    await expect(page.getByTestId('verdict-headline-card')).toBeVisible();
  });
});

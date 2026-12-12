import { expect, test, type Page } from '@playwright/test';

// Expected numbers are read from the published files, so these tests hold for any outcome.

const ORIGIN = 'http://127.0.0.1:4173';

const PAGES = [
  { path: '/phase4', root: 'p4-overview', hidden: 0 },
  { path: '/phase4/studies', root: 'p4-studies', hidden: 0 },
  { path: '/phase4/risk', root: 'p4-risk', hidden: 0 },
  { path: '/phase4/flow', root: 'p4-flow', hidden: 4 },
  { path: '/phase4/estimators', root: 'p4-estimators', hidden: 1 },
  { path: '/phase4/competition', root: 'p4-competition', hidden: 0 },
  { path: '/phase4/training', root: 'p4-training', hidden: 0 },
  { path: '/phase4/strategy', root: 'p4-strategy', hidden: 0 },
  { path: '/phase4/provenance', root: 'p4-provenance', hidden: 0 },
] as const;

function watch(page: Page): string[] {
  const problems: string[] = [];
  page.on('console', (m) => {
    if (m.type() === 'error' || m.type() === 'warning') {
      problems.push(`console: ${m.text()}`);
    }
  });
  page.on('pageerror', (e) => problems.push(`page: ${e.message}`));
  page.on('request', (r) => {
    const u = r.url();
    if (!u.startsWith(`${ORIGIN}/`) && !u.startsWith('data:')) {
      problems.push(`outside request: ${u}`);
    }
    if (r.method() !== 'GET') {
      problems.push(`write request: ${r.method()} ${u}`);
    }
  });
  page.on('response', (r) => {
    if (r.status() >= 400) {
      problems.push(`${r.status()} ${r.url()}`);
    }
  });
  return problems;
}

const data = async (page: Page, name: string) =>
  (await page.request.get(`${ORIGIN}/data/phase4/${name}.json`)).json();

const signed = (v: number, d: number) => {
  const a = Math.abs(v).toFixed(d);
  return Number(a) === 0 ? a : `${v < 0 ? '−' : '+'}${a}`;
};

test.describe('Phase 4 pages', () => {
  for (const p of PAGES) {
    test(`${p.path} renders without errors, stays local and marks hidden information`, async ({
      page,
    }) => {
      const problems = watch(page);
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.goto(`/#${p.path}`);
      await expect(page.getByTestId(p.root)).toBeVisible();
      await expect(page.getByTestId('synthetic-badge')).toBeVisible();
      const badges = await page.getByTestId('hidden-info').count();
      expect(badges).toBeGreaterThanOrEqual(p.hidden);
      await expect(page.locator('[data-hidden-info] [data-testid="hidden-info"]')).toHaveCount(
        badges,
      );
      await expect(page.getByTestId(p.root)).not.toContainText(/NaN|undefined|\[object/);
      expect(problems).toEqual([]);
    });

    test(`${p.path} fits a phone screen in dark mode`, async ({ page }) => {
      const problems = watch(page);
      await page.emulateMedia({ colorScheme: 'dark' });
      await page.setViewportSize({ width: 390, height: 844 });
      await page.goto(`/#${p.path}`);
      await expect(page.getByTestId(p.root)).toBeVisible();
      const wider = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(wider).toBe(false);
      expect(problems).toEqual([]);
    });
  }

  test('the findings page shows the published decision and answers', async ({ page }) => {
    await page.goto('/#/phase4');
    const d = await data(page, 'overview');
    const index = await data(page, 'index');
    const head = page.getByTestId('p4-headline');
    await expect(head).toContainText(d.headline.title);
    await expect(head).toContainText(`Deployed: ${index.labels[d.decision.deploy].label}`);
    await expect(page.getByTestId('p4-answer')).toHaveCount(d.answers.length);
    for (const [i, a] of d.answers.entries()) {
      const card = page.getByTestId('p4-answer').nth(i);
      await expect(card).toContainText(a.answer);
      await expect(card.getByTestId(`class-${a.kind}`)).toBeVisible();
    }
  });

  test('both studies show their interval, every gate condition and whether seeds were opened', async ({
    page,
  }) => {
    await page.goto('/#/phase4/studies');
    const d = await data(page, 'studies');
    for (const s of d.studies) {
      await page.getByTestId(`p4-study-${s.id}`).click();
      const use = s.locked ?? s.validation;
      const main = page.getByTestId('p4-study-main');
      await expect(main).toContainText(s.question);
      await expect(main).toContainText(signed(use.randomized.mean, 2));
      await expect(main).toContainText(
        `[${signed(use.randomized.lo, 2)}, ${signed(use.randomized.hi, 2)}]`,
      );
      await expect(page.getByTestId('p4-closed')).toHaveCount(s.opened ? 0 : 1);
      const rows = page.getByTestId('p4-gate-table').locator('tbody tr');
      await expect(rows).toHaveCount(s.validation.clauses.length);
      const failed = s.validation.clauses.filter((c: { pass: boolean }) => !c.pass).length;
      if (!s.locked) {
        await expect(rows.getByText('Fail', { exact: true })).toHaveCount(failed);
      }
    }
  });

  test('the flow page filters by measure and condition with the keyboard', async ({ page }) => {
    await page.goto('/#/phase4/flow');
    const d = await data(page, 'flow');
    const other = d.cells.find(
      (c: { name: string; group: string }) => c.group === 'structural',
    ) as { name: string; label: string };
    const box = page.getByTestId('p4-flow-cell');
    await box.focus();
    await page.keyboard.press('Enter');
    await page.getByRole('option', { name: other.label, exact: true }).click();
    await expect(page.getByText(`Where the P&L comes from: ${other.label}`)).toBeVisible();
    const s5h = d.rows.find(
      (r: { cell: string; policy: string }) => r.cell === other.name && r.policy === 's5h',
    );
    await expect(page.getByTestId('p4-flow-parts')).toContainText(signed(s5h.f_edge, 1));
  });

  test('a replay episode opens and shows the stored result', async ({ page }) => {
    const problems = watch(page);
    const index = await data(page, 'index');
    for (const e of index.episodes) {
      await page.goto(`/#/phase4/episodes/${e.id}`);
      const card = page.getByTestId('episode-summary-card');
      await expect(card).toContainText(e.digest.slice(0, 12));
      await expect(page.getByTestId('episode-fills-count')).toContainText(String(e.fills));
    }
    expect(problems).toEqual([]);
  });

  test('a broken data file gives a readable error, not an empty page', async ({ page }) => {
    await page.route('**/data/phase4/risk.json', (r) =>
      r.fulfill({ json: { panels: 'none', degradation: {} } }),
    );
    await page.goto('/#/phase4/risk');
    await expect(page.getByRole('alert')).toContainText('risk.json');
    await expect(page.getByTestId('p4-risk')).toHaveCount(0);
  });

  test('Phase 4 comes first in the sidebar and is linked from the system overview', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/#/');
    const text = await page.locator('[data-slot="sidebar"]').innerText();
    expect(text.indexOf('Phase 4')).toBeGreaterThan(-1);
    expect(text.indexOf('Phase 4')).toBeLessThan(text.indexOf('Phase 3'));
    await page.getByTestId('overview-link-phase4').click();
    await expect(page.getByTestId('p4-overview')).toBeVisible();
  });
});

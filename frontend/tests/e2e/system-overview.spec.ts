import { expect, test } from '@playwright/test';

test.describe('System overview (#/)', () => {
  test('renders both phase headlines, Phase 3 limits beside headline, safety flags, Phase 1 regression check, and no cross-phase P&L mixing', async ({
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
    await page.goto('/#/');

    // Independence disclaimer verbatim
    await expect(page.getByTestId('overview-independence-banner')).toContainText(
      'Each phase used its own test markets. Compare policies within a phase, not across phases.',
    );

    // Sidebar ordering: System overview -> Phase 3 -> Phase 2, zero Next badges
    const sidebar = page.locator('[data-slot="sidebar"]');
    const sidebarText = await sidebar.innerText();
    const sysPos = sidebarText.indexOf('System overview');
    const p3Pos = sidebarText.indexOf('Phase 3: learned policy');
    const p2Pos = sidebarText.indexOf('Phase 2: analytical policies');
    expect(sysPos).toBeGreaterThan(-1);
    expect(p3Pos).toBeGreaterThan(sysPos);
    expect(p2Pos).toBeGreaterThan(p3Pos);
    expect(sidebarText).not.toContain('\nNext\n');

    // Phase 3 headline + limits beside headline + all_clear
    await expect(page.getByTestId('overview-phase3-card')).toContainText(
      'Does learning when to switch quoting behaviour beat the frozen S4?',
    );
    await expect(page.getByTestId('overview-phase3-card')).toContainText(
      'Learned switching beats the frozen S4, modestly',
    );
    await expect(page.getByTestId('overview-phase3-card')).toContainText('+6.8');
    await expect(page.getByTestId('overview-phase3-safety-badge')).toContainText(
      'Safety: All clear',
    );
    await expect(page.getByTestId('overview-phase3-limits')).toContainText(
      'Not higher raw P&L than a re-tuned S4',
    );
    await expect(page.getByTestId('overview-phase3-limits')).toContainText(
      'It loses more matches than it wins against the tight quoter',
    );

    // Phase 2 headline + all_clear
    await expect(page.getByTestId('overview-phase2-card')).toContainText(
      'Does estimating adverse-selection cost separately per side improve P&L?',
    );
    await expect(page.getByTestId('overview-phase2-card')).toContainText(
      'Selected policy: s4_joint',
    );
    await expect(page.getByTestId('overview-phase2-card')).toContainText(
      'Central hypothesis not supported',
    );
    await expect(page.getByTestId('overview-phase2-card')).toContainText('\u22122.3 to +2.1');
    await expect(page.getByTestId('overview-phase2-safety-badge')).toContainText(
      'Safety: All clear',
    );

    // Phase 1 regression check only (no verdict)
    await expect(page.getByTestId('overview-phase1-card')).toContainText('Regression check only');
    await expect(page.getByTestId('overview-phase1-card')).toContainText('No holdout verdict');
    await expect(page.getByTestId('overview-phase1-card')).toContainText('S0');
    await expect(page.getByTestId('overview-phase1-card')).toContainText('S3');

    // Links into sections navigate cleanly
    await page.getByTestId('overview-link-phase2').click();
    await expect(page.getByTestId('verdict-headline-card')).toContainText(
      'Central hypothesis not supported',
    );

    await page.goto('/#/');
    await page.getByTestId('overview-link-phase3').click();
    await expect(page.getByTestId('phase3-headline-card')).toContainText(
      'Learned switching beats the frozen S4, modestly',
    );

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    expect(badRequests).toEqual([]);
    expect(badResponses).toEqual([]);
  });
});

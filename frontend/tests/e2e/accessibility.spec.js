import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

test('primary views have no automatically detected serious accessibility violations', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Load scenario' }).click();
  await expect(page.getByRole('heading', { name: 'Demo: Contradictory Evidence' })).toBeVisible();

  for (const name of ['Case Overview', 'Evidence Vault', 'Incident Explorer', 'Investigation Engine', 'Response & Report', 'Research Lab']) {
    await page.getByRole('link', { name, exact: true }).click();
    await expect(page.locator('h1')).toBeVisible();
    const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    const failures = results.violations.filter((v) => ['critical', 'serious'].includes(v.impact));
    expect(failures, `${name}: ${JSON.stringify(failures.map((v) => ({ id: v.id, targets: v.nodes.map((n) => n.target) })))}`).toEqual([]);
  }

  await page.getByRole('link', { name: 'Incident Explorer', exact: true }).click();
  await page.getByRole('tab', { name: 'Evidence Graph' }).click();
  await expect(page.locator('.react-flow')).toBeVisible();
  const graphAxe = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  expect(graphAxe.violations.filter((v) => ['critical', 'serious'].includes(v.impact)).map((v) => v.id)).toEqual([]);
});

test('keyboard navigation exposes skip link and contains command dialog focus', async ({ page }) => {
  await page.goto('/');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Skip to main content' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('#main-content')).toBeFocused();
  await page.keyboard.press('Control+k');
  const dialog = page.getByRole('dialog', { name: 'Workbench commands' });
  await expect(dialog.getByLabel('Search commands')).toBeFocused();
  await dialog.getByRole('button', { name: 'Close' }).focus();
  await page.keyboard.press('Shift+Tab');
  await expect(dialog.getByRole('link', { name: /Research Lab/i })).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(dialog.getByRole('button', { name: 'Close' })).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(page.locator('#main-content')).toBeFocused();
});

test('narrow viewport supports case selection and incident replay', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.getByRole('button', { name: 'Load scenario' }).click();
  await expect(page.getByRole('heading', { name: 'Demo: Contradictory Evidence' })).toBeVisible();
  await page.getByRole('link', { name: 'Incident Explorer' }).click();
  await page.getByRole('tab', { name: 'Incident Replay' }).click();
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.getByRole('heading', { name: /Network · N0/i })).toBeVisible();
  await expect(page.locator('.graph-canvas-wrap')).toBeVisible();
});

test('graph and research chart modules load only when their views need them', async ({ page }) => {
  const requested = [];
  page.on('request', (request) => requested.push(request.url()));
  await page.goto('/');
  await page.getByRole('button', { name: 'Load scenario' }).click();
  await expect(page.getByRole('heading', { name: 'Demo: Contradictory Evidence' })).toBeVisible();
  expect(requested.some((url) => url.includes('EvidenceGraph.jsx'))).toBe(false);
  expect(requested.some((url) => url.includes('ResearchCharts.jsx'))).toBe(false);

  await page.getByRole('link', { name: 'Incident Explorer' }).click();
  expect(requested.some((url) => url.includes('EvidenceGraph.jsx'))).toBe(false);
  await page.getByRole('tab', { name: 'Evidence Graph' }).click();
  await expect(page.locator('.react-flow')).toBeVisible();
  expect(requested.some((url) => url.includes('EvidenceGraph.jsx'))).toBe(true);

  await page.getByRole('link', { name: 'Research Lab' }).click();
  expect(requested.some((url) => url.includes('ResearchCharts.jsx'))).toBe(false);
  await page.getByRole('button', { name: 'Run comparison' }).click();
  await expect(page.getByRole('heading', { name: 'Conclusion outcomes' })).toBeVisible();
  await expect.poll(() => requested.some((url) => url.includes('ResearchCharts.jsx'))).toBe(true);
});

test('loading, notifications and information help are accessible', async ({ page }) => {
  let release;
  const gate = new Promise((r) => (release = r));
  await page.route('**/api/cases/*/workspace', async (route) => {
    await gate;
    await route.continue();
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'Load scenario' }).click();
  await expect(page.getByRole('status', { name: 'Synchronizing investigation' })).toBeVisible();
  release();
  await expect(page.getByRole('heading', { name: 'Demo: Contradictory Evidence' })).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: 'Controlled scenario loaded.' })).toBeVisible();
  await page.getByRole('button', { name: 'Dismiss notification' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Controlled scenario loaded.' })).toHaveCount(0);

  const help = page.getByRole('button', { name: 'Explain information gain' }).first();
  await help.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('tooltip')).toContainText('reduce model uncertainty');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('tooltip')).toHaveCount(0);
});

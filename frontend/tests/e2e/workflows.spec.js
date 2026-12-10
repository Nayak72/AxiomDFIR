import { test, expect } from '@playwright/test';
import { resolve } from 'node:path';

test('controlled investigation, evidence inspector, graph, replay, review and synchronized report', async ({ page }) => {
  const consoleErrors = [];
  page.on('pageerror', (err) => consoleErrors.push(err.message));

  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto('/');
  await page.getByRole('button', { name: 'Load scenario' }).click();
  await expect(page.getByRole('heading', { name: 'Demo: Contradictory Evidence' })).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: 'Backend reachable' })).toBeVisible();

  // Evidence Vault: table, filter, inspector preservation
  await page.getByRole('link', { name: 'Evidence Vault' }).click();
  await page.getByLabel('Filter integrity').selectOption('VERIFIED');
  await page.getByRole('button', { name: 'network.csv' }).click();
  const inspector = page.getByRole('complementary', { name: 'Contextual record inspector' });
  await expect(inspector).toBeVisible();
  await inspector.getByRole('button', { name: 'integrity', exact: true }).click();
  await expect(inspector.getByText('Reference SHA-256')).toBeVisible();
  await inspector.getByRole('button', { name: 'Verify integrity' }).click();
  await expect(inspector.getByText('VERIFIED').first()).toBeVisible();
  await inspector.getByRole('button', { name: 'Close' }).click();
  // Filter remains preserved after closing inspector
  await expect(page.getByLabel('Filter integrity')).toHaveValue('VERIFIED');

  // Investigation Engine: tabs, ranking, release, findings, history
  await page.getByRole('link', { name: 'Investigation Engine' }).click();
  await page.getByRole('tab', { name: 'Evidence Ranking' }).click();
  await page.getByRole('button', { name: 'Release authentication' }).click();
  await expect(page.getByText(/PENDING CORROBORATION/i).first()).toBeVisible();
  await page.getByRole('button', { name: 'Release file activity' }).click();
  await page.getByRole('tab', { name: 'Assessment' }).click();
  await expect(page.getByText('71.4%').first()).toBeVisible();
  await expect(page.getByText(/INCONCLUSIVE/i).first()).toBeVisible();
  await page.getByRole('tab', { name: /Investigation History/i }).click();
  await expect(page.locator('tbody tr').first()).toBeVisible();

  // Incident Explorer: timeline filtering, entity graph, replay
  await page.getByRole('link', { name: 'Incident Explorer' }).click();
  await page.getByLabel('Event type').selectOption('authentication:success');
  await expect(page.locator('tbody tr').first()).toContainText(/Successful login/i);
  await page.getByRole('button', { name: 'Clear filters' }).click();

  await page.getByRole('tab', { name: 'Evidence Graph' }).click();
  await expect(page.locator('.react-flow')).toBeVisible();
  await page.getByRole('tab', { name: 'Incident Replay' }).click();
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.getByText(/1 \/ \d+ events/)).toBeVisible();
  await page.getByRole('button', { name: 'Play', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Pause', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Pause', exact: true }).click();
  await page.getByRole('button', { name: 'Reset replay' }).click();
  await expect(page.getByText(/0 \/ \d+ events/)).toBeVisible();

  // Response & Report: planning, review, preview, download, reset
  await page.getByRole('link', { name: 'Response & Report' }).click();
  await page.getByLabel('Incident severity').selectOption('high');
  await page.getByLabel('Ongoing harmful activity').check();
  await page.getByRole('button', { name: 'Generate recommendations' }).click();
  await expect(page.getByText('Priority: Urgent containment')).toBeVisible();

  await page.getByRole('tab', { name: 'Findings Review' }).click();
  await page.getByLabel('Review notes', { exact: true }).fill('Inconclusive due to contradictory records.');
  await page.getByRole('button', { name: 'Record reviewed finding' }).click();
  await expect(page.getByText(/Reviewed\s*:\s*inconclusive/i)).toBeVisible();

  await page.getByRole('tab', { name: 'Report Preview' }).click();
  await page.getByRole('button', { name: 'Preview report' }).click();
  const previewFrame = page.locator('iframe[title="Detailed forensic report preview"]');
  await expect(previewFrame).toHaveAttribute('src', /^blob:/);
  const firstBlobSrc = await previewFrame.getAttribute('src');

  // Navigate away and return -> shared snapshot URL must remain intact (not revoked)
  await page.getByRole('link', { name: 'Case Overview' }).click();
  await page.getByRole('link', { name: 'Response & Report' }).click();
  await page.getByRole('tab', { name: 'Report Preview' }).click();
  await expect(previewFrame).toHaveAttribute('src', firstBlobSrc);

  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download previewed detailed PDF' }).click();
  const dl = await downloadPromise;
  expect(dl.suggestedFilename()).toContain('AxiomDFIR_');
  expect(dl.suggestedFilename()).toContain('.pdf');

  await page.route('**/api/cases/*/report*', (route) => route.abort());
  await page.getByRole('button', { name: 'Generate & download summary PDF' }).click();
  await expect(page.getByText(/Could not download the report/i)).toBeVisible();

  expect(consoleErrors).toEqual([]);
});

test('authorized backup qualified contradiction review workflow in browser', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await page.getByLabel('Controlled scenario').selectOption('authorized_backup');
  await page.getByRole('button', { name: 'Load scenario' }).click();
  await expect(page.getByRole('heading', { name: 'Demo: Authorized Backup' })).toBeVisible();

  await page.getByRole('link', { name: 'Investigation Engine' }).click();
  await page.getByRole('tab', { name: 'Evidence Ranking' }).click();
  await page.getByRole('button', { name: 'Release authentication' }).click();
  await page.getByRole('button', { name: 'Release file activity' }).click();
  await page.getByRole('tab', { name: 'Assessment' }).click();
  await expect(page.getByText(/QUALIFIED REVIEW READY/i).first()).toBeVisible();
  await expect(page.getByText('95.3%').first()).toBeVisible();

  await page.getByRole('link', { name: 'Response & Report' }).click();
  await page.getByRole('tab', { name: 'Findings Review' }).click();
  await page.getByLabel('Disposition status').selectOption('explained_with_supporting_evidence');
  await page.getByLabel('Disposition explanation').fill('Outbound transfer matches JOB01 backup_completed and AUTH-123.');
  const dispGroup = page.locator('fieldset', { hasText: 'Supporting evidence for disposition' });
  await dispGroup.getByRole('checkbox').last().check();

  await page.getByLabel('Investigator conclusion').selectOption('authorized_backup');
  await page.getByLabel('Review notes', { exact: true }).fill('Corroborated scheduled backup.');
  const supGroup = page.locator('fieldset', { hasText: 'Supporting verified evidence' });
  await supGroup.getByRole('checkbox').last().check();
  await page.getByRole('button', { name: 'Record reviewed finding' }).click();
  await expect(page.getByText(/Model-supported review\s*:\s*authorized backup/i)).toBeVisible();
});

test('review draft preserves unsaved notes and requires acknowledging assessment revision changes', async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto('/');
  await page.getByLabel('Controlled scenario').selectOption('contradictory_evidence');
  await page.getByRole('button', { name: 'Load scenario' }).click();
  await expect(page.getByRole('heading', { name: 'Demo: Contradictory Evidence' })).toBeVisible();
  const caseUrl = await page.evaluate(() => localStorage.getItem('axiom-case'));

  // Begin editing a review draft on initial revision (capturing rev A)
  await page.getByRole('link', { name: 'Response & Report' }).click();
  await page.getByRole('tab', { name: 'Findings Review' }).click();
  await page.getByLabel('Review notes', { exact: true }).fill('Draft notes started before auth release.');

  // Acquire authentication behind the scenes -> backend assessment_revision advances while draft stays open
  await page.evaluate(async (cid) => {
    await fetch(`http://127.0.0.1:8101/api/demo/${cid}/release-evidence`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source_type: 'authentication' }),
    });
  }, caseUrl);

  // Trigger a refresh via toolbar Retry/Verify integrity or manual reload -> instead call Verify all / verify in same SPA session
  await page.getByRole('button', { name: 'Verify integrity' }).click();
  await expect(page.getByText('Draft outdated')).toBeVisible();
  await expect(page.getByText(/Underlying findings changed while editing/i)).toBeVisible();
  // Unsaved draft notes must remain intact!
  await expect(page.getByRole('textbox', { name: 'Review notes' })).toHaveValue('Draft notes started before auth release.');
  // Submitting is blocked until investigator explicitly acknowledges updated findings
  await expect(page.getByRole('button', { name: 'Record reviewed finding' })).toBeDisabled();
  await page.getByRole('button', { name: 'Acknowledge updated findings' }).click();
  await expect(page.getByRole('button', { name: 'Record reviewed finding' })).toBeEnabled();
  await page.getByRole('button', { name: 'Record reviewed finding' }).click();
  await expect(page.getByText(/Reviewed\s*:\s*inconclusive/i)).toBeVisible();
});

test('case creation, manual upload, switching, saved response restoration, and refresh', async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.goto('/');
  await page.getByRole('button', { name: 'Create case' }).first().click();
  await page.getByLabel('Case title').fill('Browser test case');
  await page.getByLabel('Investigator', { exact: true }).fill('Lab analyst');
  await page.getByRole('dialog').getByRole('button', { name: 'Create case' }).click();
  await expect(page.getByRole('heading', { name: 'Browser test case' })).toBeVisible();

  await page.getByRole('link', { name: 'Evidence Vault' }).click();
  await page.getByRole('button', { name: 'Register evidence' }).first().click();
  await page.getByLabel('Evidence source').fill('Synthetic test records');
  await page.getByLabel('Collector').fill('Lab analyst');
  await page.getByLabel('Acquisition method').fill('Controlled fixture');
  await page.getByLabel('Collection is authorized').check();
  await page.getByLabel('Evidence file').setInputFiles(resolve('../datasets/account_compromise/network.csv'));
  await page.getByRole('dialog').getByRole('button', { name: 'Register evidence' }).click();
  await expect(page.getByRole('button', { name: 'network.csv' })).toBeVisible();

  await page.getByRole('link', { name: 'Response & Report' }).click();
  await page.getByLabel('Incident severity').selectOption('high');
  await page.getByLabel('Investigator response notes').fill('Case 1 specific note');
  await page.getByRole('button', { name: 'Generate recommendations' }).click();
  await expect(page.getByText('Priority: Expedited response review')).toBeVisible();

  // Create second case -> response notes from Case 1 must NOT bleed over!
  await page.getByRole('button', { name: 'New case' }).first().click();
  await page.getByLabel('Case title').fill('Second test case');
  await page.getByRole('dialog').getByRole('button', { name: 'Create case' }).click();
  await expect(page.getByLabel('Investigator response notes')).toHaveValue('');

  // Switch back to Case 1 -> saved response inputs restore
  await page.getByLabel('Active case').selectOption({ label: 'Browser test case' });
  await expect(page.getByLabel('Investigator response notes')).toHaveValue('Case 1 specific note');
  await page.reload();
  await expect(page.getByLabel('Investigator response notes')).toHaveValue('Case 1 specific note');
});

test('research can select a scenario and export results', async ({ page }) => {
  await page.goto('/research');
  for (const name of ['Account Compromise', 'Authorized Backup', 'Incomplete Evidence', 'Insider Misuse']) {
    await page.getByLabel(name, { exact: true }).uncheck();
  }
  await page.getByRole('button', { name: 'Run comparison' }).click();
  await expect(page.getByText('1 selected scenarios')).toBeVisible();
  await expect(page.getByText('1 / 1 modifications detected', { exact: false })).toBeVisible();
  await expect(page.getByText('later contradiction not collected', { exact: false })).toBeVisible();
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export JSON' }).click();
  expect((await downloadPromise).suggestedFilename()).toBe('axiom-research.json');

  // Execute a genuine backend variation from catalog
  const unavailRow = page.locator('tbody tr', { hasText: 'Variation: Auth Unavailable (Authorized Backup)' });
  await unavailRow.getByRole('button', { name: 'Run variation' }).click();
  await expect(page.getByText(/Executed variation:\s*Variation: Auth Unavailable/i)).toBeVisible();
});

test('unavailable backend shows a recoverable error', async ({ page }) => {
  await page.route('**/api/cases', (route) => route.abort());
  await page.goto('/');
  await expect(page.getByText('Network Error')).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: 'Backend unavailable' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Retry' }).first()).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Case Overview' })).toBeVisible();
});

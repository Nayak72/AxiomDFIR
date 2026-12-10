import {test,expect} from '@playwright/test';
import {resolve} from 'node:path';

test('controlled investigation, evidence, replay, review and report',async({page})=>{
 await page.goto('/');
 await page.getByRole('button',{name:'Load scenario'}).click();
 await expect(page.getByRole('heading',{name:'Demo: Contradictory Evidence'})).toBeVisible();
 await page.getByRole('link',{name:'Evidence Vault'}).click();
 await page.getByRole('button',{name:'network.csv'}).click();
 await page.getByRole('button',{name:'integrity',exact:true}).click();
 await expect(page.getByText('Reference SHA-256')).toBeVisible();
 await page.getByRole('button',{name:'Verify integrity'}).click();
 await expect(page.locator('.evidence-inspector .badge')).toHaveText('VERIFIED');
 await page.getByRole('link',{name:'Investigation Engine'}).click();
 await page.getByRole('button',{name:'Release authentication'}).click();
 await expect(page.getByText(/PENDING CORROBORATION/).first()).toBeVisible();
 await page.getByRole('button',{name:'Release file activity'}).click();
 await expect(page.getByText('71.4%').first()).toBeVisible();
 await expect(page.getByText(/INCONCLUSIVE/).first()).toBeVisible();
 await page.getByRole('link',{name:'Incident Explorer'}).click();
 await page.getByRole('button',{name:/^graph$/i}).click();
 await expect(page.getByRole('button',{name:/EVENT A0/})).toBeAttached();
 await page.getByRole('button',{name:/^replay$/i}).click();
 await page.getByRole('button',{name:'Next',exact:true}).click();
 await expect(page.getByText('1 / 12 events')).toBeVisible();
 await expect(page.getByRole('heading',{name:'Authentication · A0'})).toBeVisible();
 await page.getByRole('button',{name:'Play',exact:true}).click();
 await expect(page.getByRole('button',{name:'Pause',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Pause',exact:true}).click();
 await page.getByRole('button',{name:'Reset replay'}).click();
 await expect(page.getByText('0 / 12 events')).toBeVisible();
 await page.getByRole('link',{name:'Response & Report'}).click();
 await page.getByLabel('Review notes',{exact:true}).fill('Inconclusive due to contradictory records.');
 await page.getByRole('button',{name:'Record reviewed finding'}).click();
 await expect(page.getByText(/Reviewed\s*:\s*inconclusive/i)).toBeVisible();
 await page.getByRole('button',{name:'Preview report'}).click();
 await expect(page.locator('iframe[title="Detailed forensic report preview"]')).toHaveAttribute('src',/preview=true/);
 const downloadPromise=page.waitForEvent('download');
 await page.getByRole('link',{name:'Download detailed PDF'}).click();
 expect((await downloadPromise).suggestedFilename()).toContain('.pdf');
});

test('case creation, evidence upload, switching and refresh',async({page})=>{
 await page.goto('/');
 await page.getByLabel('Case title').fill('Browser test case');
 await page.getByLabel('Investigator',{exact:true}).fill('Lab analyst');
 await page.getByRole('button',{name:'Create case'}).click();
 await expect(page.getByRole('heading',{name:'Browser test case'})).toBeVisible();
 await page.getByRole('link',{name:'Evidence Vault'}).click();
 await page.locator('summary').filter({hasText:'Register evidence'}).click();
 await page.getByLabel('Evidence source').fill('Synthetic test records');
 await page.getByLabel('Collector').fill('Lab analyst');
 await page.getByLabel('Acquisition method').fill('Controlled fixture');
 await page.getByLabel('Collection is authorized').check();
 await page.getByLabel('Evidence file').setInputFiles(resolve('../datasets/account_compromise/network.csv'));
 await page.getByRole('button',{name:'Register evidence',exact:true}).click();
 await expect(page.getByRole('button',{name:'network.csv'})).toBeVisible();
 await page.getByRole('link',{name:'Case Overview'}).click();
 await page.getByLabel('Case title').fill('Second test case');
 await page.getByRole('button',{name:'Create case'}).click();
 await expect(page.getByRole('heading',{name:'Second test case'})).toBeVisible();
 await page.getByLabel('Active case').selectOption({label:'Browser test case'});
 await expect(page.getByRole('heading',{name:'Browser test case'})).toBeVisible();
 await page.reload();
 await expect(page.getByRole('heading',{name:'Browser test case'})).toBeVisible();
 await page.getByRole('link',{name:'Evidence Vault'}).click();
 await expect(page.getByRole('button',{name:'network.csv'})).toBeVisible();
});

test('research can select a scenario and export results',async({page})=>{
 await page.goto('/research');
 for(const name of ['Account Compromise','Authorized Backup','Incomplete Evidence','Insider Misuse']) await page.getByLabel(name,{exact:true}).uncheck();
 await page.getByRole('button',{name:'Run comparison'}).click();
 await expect(page.getByText('1 selected scenarios')).toBeVisible();
 await expect(page.getByText('later contradiction not collected',{exact:false})).toBeVisible();
 const downloadPromise=page.waitForEvent('download');
 await page.getByRole('button',{name:'Export JSON'}).click();
 expect((await downloadPromise).suggestedFilename()).toBe('axiom-research.json');
});

test('unavailable backend shows a recoverable error',async({page})=>{
 await page.route('**/api/cases',route=>route.abort());
 await page.goto('/');
 await expect(page.getByText('Network Error')).toBeVisible();
 await expect(page.getByRole('heading',{name:'Investigation overview'})).toBeVisible();
});

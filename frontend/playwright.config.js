import {defineConfig} from '@playwright/test';
import {existsSync,mkdtempSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
const frontend=dirname(fileURLToPath(import.meta.url));
const backend=resolve(frontend,'../backend');
const python=process.env.AXIOM_TEST_PYTHON || (existsSync(join(backend,'.venv312/bin/python'))?join(backend,'.venv312/bin/python'):join(backend,'.venv/bin/python'));
const storage=mkdtempSync(join(tmpdir(),'axiom-playwright-'));
export default defineConfig({
 testDir:'./tests/e2e',timeout:30000,workers:1,reporter:'list',
 use:{baseURL:'http://127.0.0.1:5190',headless:true},
 projects:[{name:'chrome',use:{browserName:'chromium',launchOptions:{executablePath:process.env.AXIOM_CHROME || '/usr/bin/google-chrome',args:['--no-sandbox']}}},...(process.env.AXIOM_CROSS_BROWSER ? [{name:'firefox',use:{browserName:'firefox'}},{name:'webkit',use:{browserName:'webkit'}}] : [])],
 webServer:[
  {command:`"${python}" -m uvicorn main:app --host 127.0.0.1 --port 8101`,cwd:backend,url:'http://127.0.0.1:8101/api/health',reuseExistingServer:false,env:{...process.env,AXIOM_STORAGE:storage,AXIOM_ORIGINS:'http://127.0.0.1:5190'}},
  {command:'npm run dev -- --port 5190 --strictPort',cwd:frontend,url:'http://127.0.0.1:5190',reuseExistingServer:false,env:{...process.env,VITE_API_URL:'http://127.0.0.1:8101/api'}}
 ]
});

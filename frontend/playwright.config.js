import { defineConfig } from '@playwright/test';
import { existsSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

// Ensure local Playwright webServer health checks bypass any ambient HTTP proxy
for (const k of ['http_proxy', 'HTTP_PROXY', 'https_proxy', 'HTTPS_PROXY']) {
  if (process.env[k]) {
    process.env.NO_PROXY = process.env.NO_PROXY ? `${process.env.NO_PROXY},127.0.0.1,localhost` : '127.0.0.1,localhost';
    break;
  }
}

const frontend = dirname(fileURLToPath(import.meta.url));
const backend = resolve(frontend, '../backend');

const pythonCandidates = [
  process.env.AXIOM_TEST_PYTHON,
  join(backend, '.venv312/bin/python'),
  join(backend, '.venv/bin/python'),
  join(backend, '.venv/Scripts/python.exe'),
  process.platform === 'win32' ? 'python' : 'python3',
].filter(Boolean);

const python = pythonCandidates.find((p) => p === 'python' || p === 'python3' || existsSync(p)) || 'python3';

const chromeCandidates = [
  process.env.AXIOM_CHROME,
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
].filter(Boolean);

const chromeExec = chromeCandidates.find((p) => existsSync(p));

const projects = [];
if (chromeExec) {
  projects.push({
    name: 'chrome',
    use: {
      browserName: 'chromium',
      launchOptions: { executablePath: chromeExec, args: ['--no-sandbox'] },
    },
  });
} else if (!process.env.AXIOM_CROSS_BROWSER) {
  // Portable fallback when no system Chrome executable is installed
  projects.push({ name: 'firefox', use: { browserName: 'firefox' } });
}

if (process.env.AXIOM_CROSS_BROWSER) {
  projects.push({ name: 'firefox', use: { browserName: 'firefox' } });
  projects.push({ name: 'webkit', use: { browserName: 'webkit' } });
}

const storage = mkdtempSync(join(tmpdir(), 'axiom-playwright-'));

export default defineConfig({
  testDir: './tests/e2e',
  timeout: 35000,
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:5190',
    headless: true,
  },
  projects,
  webServer: [
    {
      command: `"${python}" -m uvicorn main:app --host 127.0.0.1 --port 8101`,
      cwd: backend,
      url: 'http://127.0.0.1:8101/api/health',
      reuseExistingServer: false,
      env: { ...process.env, AXIOM_STORAGE: storage, AXIOM_ORIGINS: 'http://127.0.0.1:5190' },
    },
    {
      command: 'npm run dev -- --port 5190 --strictPort',
      cwd: frontend,
      url: 'http://127.0.0.1:5190',
      reuseExistingServer: false,
      env: { ...process.env, VITE_API_URL: 'http://127.0.0.1:8101/api' },
    },
  ],
});

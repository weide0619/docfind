import { defineConfig } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const baseURL = 'http://127.0.0.1:8440';
export default defineConfig({
  testDir: 'e2e',
  workers: 1,
  timeout: 65000,
  expect: { timeout: 15000 },
  use: {
    baseURL,
    channel: process.platform === 'win32' ? 'chrome' : undefined,
    viewport: { width: 1440, height: 990 },
  },
  webServer: {
    command: 'python -m uvicorn app.main:app --app-dir backend --port 8440',
    cwd: '..',
    url: baseURL,
    timeout: 180000,
    env: { DOCFIND_DB: join(tmpdir(), randomUUID() + '.db') },
  },
});

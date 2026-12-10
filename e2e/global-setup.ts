import { request, type FullConfig } from '@playwright/test';
import { existsSync, readFileSync } from 'fs';
import { resolve } from 'path';

export const STORAGE_STATE = resolve(__dirname, '.auth/state.json');

/** Read KEY=value pairs from the project's .env (no dependency needed). */
function readDotEnv(): Record<string, string> {
  const file = resolve(__dirname, '../.env');
  if (!existsSync(file)) return {};
  const values: Record<string, string> = {};
  for (const line of readFileSync(file, 'utf-8').split(/\r?\n/)) {
    const match = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$/);
    if (match) values[match[1]] = match[2].replace(/^['"]|['"]$/g, '');
  }
  return values;
}

/**
 * Every page requires a login, so sign in once through the API and save the
 * session cookie for all tests. Credentials: E2E_EMAIL / E2E_PASSWORD, or the
 * ADMIN_EMAIL / ADMIN_PASSWORD that setup wrote to .env.
 */
export default async function globalSetup(config: FullConfig) {
  const env = readDotEnv();
  const email = process.env.E2E_EMAIL || env.ADMIN_EMAIL;
  const password = process.env.E2E_PASSWORD || env.ADMIN_PASSWORD;
  if (!email || !password) {
    throw new Error('Set E2E_EMAIL and E2E_PASSWORD (or ADMIN_EMAIL / ADMIN_PASSWORD in .env).');
  }

  const baseURL = config.projects[0].use.baseURL;
  const context = await request.newContext({ baseURL });
  const response = await context.post('/api/auth/login', { data: { email, password } });
  if (!response.ok()) {
    throw new Error(`Login as ${email} failed: HTTP ${response.status()} ${await response.text()}`);
  }
  await context.storageState({ path: STORAGE_STATE });
  await context.dispose();
}

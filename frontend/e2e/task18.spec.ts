import { test, expect } from '@playwright/test';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const EVIDENCE_DIR = path.join(__dirname, '../../.sisyphus/evidence');

test.describe('Task 18: Docker Compose E2E Flow', () => {
  test('Frontend loads patient list with seed data', async ({ page }) => {
    await page.goto('/patients');
    await page.waitForLoadState('networkidle');

    const table = page.locator('.ant-table');
    await expect(table).toBeVisible({ timeout: 15000 });

    await expect(page.locator('.ant-table-row')).toHaveCount(3, { timeout: 10000 });

    await expect(page.locator('text=王建国')).toBeVisible();
    await expect(page.locator('text=李芳')).toBeVisible();
    await expect(page.locator('text=陈志强')).toBeVisible();

    await page.screenshot({
      path: path.join(EVIDENCE_DIR, 'task-18-e2e-flow.png'),
      fullPage: true,
    });
  });

  test('Patient detail page loads with timeline', async ({ page, request }) => {
    const response = await request.get('http://localhost:8000/api/v1/patients');
    const data = await response.json();
    const patients = data.patients || data;
    const patient = patients.find((p: any) => p.name?.includes('王建国')) || patients[0];

    await page.goto(`/patients/${patient.id}`);
    await page.waitForLoadState('networkidle');

    await expect(page.locator('text=患者详情')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('.ant-descriptions')).toBeVisible();
    await expect(page.locator('.ant-timeline')).toBeVisible({ timeout: 10000 });
  });

  test('Analysis page loads', async ({ page, request }) => {
    const response = await request.get('http://localhost:8000/api/v1/patients');
    const data = await response.json();
    const patients = data.patients || data;
    const patient = patients[0];

    await page.goto(`/patients/${patient.id}/analysis`);
    await page.waitForLoadState('networkidle');

    await expect(page).toHaveURL(new RegExp('/analysis'));
    await expect(page.locator('text=分析仪表盘')).toBeVisible({ timeout: 10000 });
  });
});

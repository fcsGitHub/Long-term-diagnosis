import { test, expect } from '@playwright/test';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const EVIDENCE_DIR = path.join(__dirname, '../../.sisyphus/evidence');

test.describe('Task 17: Questions and Visit Entry', () => {
  let patientId: string;

  test.beforeAll(async ({ request }) => {
    const response = await request.get('http://localhost:8000/api/v1/patients');
    const data = await response.json();
    // API returns { patients: [...], total: N }
    const patients = data.patients || data;
    const patient = patients.find((p: any) => p.name && p.name.includes('王建国'));
    patientId = patient?.id || patients[0]?.id;
    expect(patientId).toBeTruthy();
  });

  test('Questions page loads without crash', async ({ page }) => {
    await page.goto(`/patients/${patientId}/questions`);
    await page.waitForLoadState('networkidle');

    // Page should load — verify URL contains /questions
    await expect(page).toHaveURL(new RegExp('/questions'));

    // Should see the "AI 追问管理" title or empty state
    await expect(
      page.getByRole('heading', { name: 'AI 追问管理' })
    ).toBeVisible({ timeout: 10000 });

    await page.screenshot({
      path: path.join(EVIDENCE_DIR, 'task-17-questions.png'),
      fullPage: true,
    });
  });

  test('Visit Entry form renders and accepts input', async ({ page }) => {
    await page.goto(`/patients/${patientId}/visits/new`);
    await page.waitForLoadState('networkidle');

    // Wait for form to appear — the page title is "新增随访记录"
    await expect(page.locator('text=新增随访记录')).toBeVisible({ timeout: 10000 });

    // Form should be present
    await expect(page.locator('form')).toBeVisible();

    // Fill the "主诉" field — it's an Ant Design TextArea inside Form.Item with name="chief_complaint"
    const chiefComplaintField = page.locator('#chief_complaint');
    await chiefComplaintField.fill('双手震颤加重，行走不稳');
    await expect(chiefComplaintField).toHaveValue('双手震颤加重，行走不稳');

    // Take screenshot of the filled form
    await page.screenshot({
      path: path.join(EVIDENCE_DIR, 'task-17-visit-form.png'),
      fullPage: true,
    });
  });
});

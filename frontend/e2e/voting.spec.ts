import { expect, test } from '@playwright/test';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const screenshots = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../attachments/screenshots');

async function login(page: import('@playwright/test').Page, email: string, password: string) {
  await page.goto('/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Пароль', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Войти' }).click();
  await expect(page).toHaveURL(/\/elections$/);
}

async function publishedElectionId(page: import('@playwright/test').Page) {
  const loginResponse = await page.request.post('/api/v1/auth/login', {
    data: { email: 'organizer@demo.example', password: 'DemoOrganizer123!' },
  });
  expect(loginResponse.ok()).toBeTruthy();
  const { access_token: token } = await loginResponse.json();
  const response = await page.request.get('/api/v1/elections?scope=organized&limit=100', {
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(response.ok()).toBeTruthy();
  const { items } = await response.json();
  return items.find((item: { title: string }) => item.title === 'DEMO: Опубликованное голосование').id;
}

test('voter can cast a ballot, save and verify a receipt', async ({ page }) => {
  await login(page, 'voter2@demo.example', 'DemoVoter123!');
  await page.screenshot({ path: path.join(screenshots, 'e2e-elections.png'), fullPage: true });
  await page.locator('a.election').filter({ hasText: 'DEMO: Активное голосование' }).click();
  const choice = page.getByRole('radio').first();
  await page.waitForFunction(() => document.querySelector('input[type="radio"]') || document.body.innerText.includes('Ваше право участия уже использовано.'));
  if (await choice.count()) {
    await choice.check();
    await page.getByRole('button', { name: 'Продолжить' }).click();
    await page.getByRole('button', { name: 'Подтвердить и отправить' }).click();
    await expect(page.getByRole('heading', { name: 'Бюллетень принят' })).toBeVisible();
    await page.screenshot({ path: path.join(screenshots, 'e2e-receipt.png'), fullPage: true });
    const downloadPromise = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Скачать JSON' }).click();
    const download = await downloadPromise;
    const receiptPath = await download.path();
    const receipt = await readFile(receiptPath!, 'utf-8');
    await page.getByRole('link', { name: 'Проверить квитанцию' }).click();
    await page.getByLabel('JSON-квитанция').fill(receipt);
    await page.getByRole('button', { name: 'Проверить', exact: true }).click();
    await expect(page.getByText('Квитанция действительна')).toBeVisible();
    await page.screenshot({ path: path.join(screenshots, 'e2e-receipt-valid.png'), fullPage: true });
  } else {
    await expect(page.getByText('Ваше право участия уже использовано.')).toBeVisible();
    await page.screenshot({ path: path.join(screenshots, 'e2e-already-voted.png'), fullPage: true });
  }
});

test('organizer can generate an aggregated AI-assisted summary', async ({ page }) => {
  await login(page, 'organizer@demo.example', 'DemoOrganizer123!');
  await page.getByRole('link', { name: 'Организация' }).click();
  const card = page.locator('.card').filter({ hasText: 'DEMO: Опубликованное голосование' });
  await card.getByRole('button', { name: 'Сформировать AI-отчёт' }).click();
  await expect(card.getByRole('heading', { name: 'Итоговый отчёт' })).toBeVisible();
  await expect(card.getByText('Локальное автоматическое резюме')).toBeVisible();
  await expect(card.getByText('подано 3 из 3')).toBeVisible();
  await page.screenshot({ path: path.join(screenshots, 'e2e-ai-summary.png'), fullPage: true });
});

test('published results and verification data are publicly accessible', async ({ page }) => {
  const id = await publishedElectionId(page);
  await page.goto(`/public/elections/${id}`);
  await expect(page.getByRole('heading', { name: 'DEMO: Опубликованное голосование' })).toBeVisible();
  await expect(page.getByText('Опубликовано бюллетеней: 3')).toBeVisible();
  await expect(page.getByText('Данные для проверки')).toBeVisible();
  await page.screenshot({ path: path.join(screenshots, 'e2e-public-results.png'), fullPage: true });
  const response = await page.request.get(`/api/v1/public/elections/${id}/export.json`);
  expect(response.ok()).toBeTruthy();
  const document = await response.json();
  expect(document.ballots).toHaveLength(3);
  expect(document.results.ballot_count).toBe(3);
  expect(JSON.stringify(document)).not.toContain('demo.example');
});

test('public results are usable on a mobile viewport', async ({ page }) => {
  const id = await publishedElectionId(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/public/elections/${id}`);
  await expect(page.getByRole('heading', { name: 'DEMO: Опубликованное голосование' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Скачать JSON' })).toBeVisible();
  const hasHorizontalOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(hasHorizontalOverflow).toBe(false);
  await page.screenshot({ path: path.join(screenshots, 'e2e-public-mobile.png'), fullPage: true });
});

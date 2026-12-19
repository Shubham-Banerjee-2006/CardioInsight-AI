import { expect, type Page } from "@playwright/test";

export const PASSWORD = "Str0ngPassw0rd!";
export const uniqueEmail = (p = "user") => `${p}.${Date.now()}.${Math.floor(Math.random() * 1e6)}@example.com`;

export async function register(page: Page, email = uniqueEmail(), name = "Test Person") {
  await page.goto("/register");
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await page.getByRole("checkbox", { name: /I have read and accept/ }).check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
  return email;
}

export const LOW: Record<string, number> = { age: 30, bmi: 23, resting_bp: 110, cholesterol: 170, max_heart_rate: 190, st_depression: 0, physical_activity: 200, stress_level: 2 };
const RADIOS: Record<string, number> = { sex: 0, fasting_blood_sugar: 0, chest_pain_type: 2, exercise_induced_angina: 0, rest_ecg: 0, st_slope: 0, smoking: 0, alcohol_consumption: 0, family_history: 0, diabetes: 0, hypertension: 0, previous_mi: 0 };

async function fillStep(page: Page, names: string[]) {
  for (const n of names) {
    if (n in LOW) await page.locator(`#${n}`).fill(String(LOW[n]));
    else await page.locator(`input[name="${n}"][value="${RADIOS[n]}"]`).check();
  }
}

export async function completeAssessment(page: Page, opts: { save: boolean; consent?: boolean }) {
  await page.goto("/assessment");
  await fillStep(page, ["age", "sex", "bmi"]); await page.getByRole("button", { name: "Next" }).click();
  await fillStep(page, ["resting_bp", "cholesterol", "fasting_blood_sugar", "max_heart_rate"]); await page.getByRole("button", { name: "Next" }).click();
  await fillStep(page, ["chest_pain_type", "exercise_induced_angina", "rest_ecg", "st_depression", "st_slope"]); await page.getByRole("button", { name: "Next" }).click();
  await fillStep(page, ["smoking", "alcohol_consumption", "physical_activity", "stress_level", "family_history", "diabetes", "hypertension", "previous_mi"]);
  if (opts.save) {
    await page.getByRole("checkbox", { name: /Save this assessment/ }).check();
    if (opts.consent !== false) await page.getByRole("checkbox", { name: /I consent to CardioInsight AI storing/ }).check();
  }
  await page.getByRole("button", { name: "Get model estimate" }).click();
}

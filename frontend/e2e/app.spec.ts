import { expect, test } from "@playwright/test";
import fs from "node:fs";
import { PASSWORD, completeAssessment, register, uniqueEmail } from "./helpers";

test("landing page shows product, model info and disclaimers", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Explainable cardiovascular data analytics/ })).toBeVisible();
  await expect(page.getByText(/appears synthetic/)).toBeVisible();
  await expect(page.getByText("Logistic Regression").first()).toBeVisible();
  await expect(page.getByText(/call 112/).first()).toBeVisible();
  await page.getByRole("link", { name: "Medical disclaimer" }).click();
  await expect(page.getByRole("heading", { name: "Medical Disclaimer" })).toBeVisible();
});

test("registration validates input and creates an account", async ({ page }) => {
  await page.goto("/register");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Enter your name")).toBeVisible();
  await expect(page.getByText("Enter a valid email address")).toBeVisible();
  await expect(page.getByText("You must accept the terms to continue")).toBeVisible();
  await page.getByLabel("Full name").fill("<script>x</script>");
  await page.getByLabel("Password", { exact: true }).fill("short");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText(/letters, spaces/)).toBeVisible();
  await register(page);
  await expect(page.getByRole("heading", { name: /Welcome, Test/ })).toBeVisible();
  await expect(page.getByText("No saved assessments yet")).toBeVisible();
});

test("login error state, logout and protected routes", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login/);
  await page.getByLabel("Email").fill("nobody@example.com");
  await page.getByLabel("Password").fill("WrongPassw0rd!");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Incorrect email or password." })).toBeVisible();
  const email = await register(page);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.goto("/history");
  await expect(page).toHaveURL(/\/login/);
  await page.getByLabel("Email").fill(email); await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/history/);
});

test("assessment form validates each step", async ({ page }) => {
  await register(page);
  await page.goto("/assessment");
  await page.locator("#age").fill("12");
  await page.locator("#bmi").fill("23");
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByText("Age must be at least 20 years")).toBeVisible();
  await expect(page.getByText("Choose an option for Sex")).toBeVisible();
  await expect(page.getByText("Step 1 of 4")).toBeVisible();
});

test("full flow: save assessment, view result, history, PDF and Excel", async ({ page }) => {
  await register(page);
  await completeAssessment(page, { save: true });
  await expect(page).toHaveURL(/\/assessments\/[0-9a-f-]{36}/);
  await expect(page.getByText("Negative model output")).toBeVisible();
  await expect(page.getByText("What shaped this estimate")).toBeVisible();
  await expect(page.locator("dd", { hasText: "Saved to your private history" })).toBeVisible();
  await expect(page.getByText(/not a diagnosis/).first()).toBeVisible();
  await expect(page.getByText(/chest pain/).first()).toBeVisible();
  const [pdf] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download PDF" }).click()]);
  const pdfPath = await pdf.path();
  expect(fs.readFileSync(pdfPath!).subarray(0, 5).toString()).toBe("%PDF-");
  await page.getByRole("link", { name: "History" }).click();
  await expect(page.getByRole("table")).toContainText("Negative model output");
  await page.getByLabel("Search").fill("positive");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page.getByText("No assessments match these filters.")).toBeVisible();
  await page.getByRole("button", { name: "Reset" }).click();
  const [xl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Export to Excel" }).click()]);
  expect(fs.readFileSync((await xl.path())!).subarray(0, 2).toString()).toBe("PK");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Dashboard" }).click();
  await expect(page.getByText("Model output over time")).toBeVisible();
  await expect(page.getByText(/not a measured change in health/)).toBeVisible();
});

test("unsaved assessment is shown once and not stored", async ({ page }) => {
  await register(page);
  await completeAssessment(page, { save: false });
  await expect(page).toHaveURL(/\/result/);
  await expect(page.getByText(/Not stored/)).toBeVisible();
  await page.getByRole("link", { name: "History" }).click();
  await expect(page.getByText("You have no saved assessments yet.")).toBeVisible();
});

test("saving requires explicit consent", async ({ page }) => {
  await register(page);
  await completeAssessment(page, { save: true, consent: false });
  await expect(page.getByRole("alert").filter({ hasText: "Tick the consent box" })).toBeVisible();
  await expect(page).toHaveURL(/\/assessment/);
  await page.getByRole("link", { name: "History" }).click();
  await expect(page.getByText("You have no saved assessments yet.")).toBeVisible();
});

test("user data isolation across accounts", async ({ browser }) => {
  const a = await (await browser.newContext()).newPage();
  await register(a, uniqueEmail("alice"), "Alice A");
  await completeAssessment(a, { save: true });
  await expect(a).toHaveURL(/\/assessments\//);
  const url = a.url();
  const b = await (await browser.newContext()).newPage();
  await register(b, uniqueEmail("bob"), "Bob B");
  await b.goto(url);
  await expect(b.getByText("Assessment not found.")).toBeVisible();
  await b.goto("/history");
  await expect(b.getByText("You have no saved assessments yet.")).toBeVisible();
  const id = url.split("/").pop();
  const res = await b.request.get(`/api/reports/${id}/pdf`);
  expect(res.status()).toBe(404);
});

test("settings: change password and delete account", async ({ page }) => {
  const email = await register(page);
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByLabel("Current password").fill(PASSWORD);
  await page.getByLabel("New password", { exact: true }).fill("An0therStrongPass");
  await page.getByLabel("Confirm new password").fill("An0therStrongPass");
  await page.getByRole("button", { name: "Update password" }).click();
  await expect(page.getByText(/Password changed/)).toBeVisible();
  await page.getByRole("button", { name: "Delete my account" }).click();
  const dlg = page.getByRole("dialog");
  await dlg.getByLabel("Password").fill("An0therStrongPass");
  await dlg.getByLabel(/Type "DELETE"/).fill("DELETE");
  await dlg.getByRole("button", { name: "Delete account" }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.goto("/login");
  await page.getByLabel("Email").fill(email); await page.getByLabel("Password").fill("An0therStrongPass");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Incorrect email or password.")).toBeVisible();
});

test("admin dashboard is restricted to admins", async ({ page, browser }) => {
  await register(page);
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/dashboard/);
  await expect(page.getByRole("link", { name: "Admin" })).toHaveCount(0);
  const admin = await (await browser.newContext()).newPage();
  await admin.goto("/login");
  await admin.getByLabel("Email").fill("e2e-admin@example.com"); await admin.getByLabel("Password").fill("E2eAdminPassw0rd!");
  await admin.getByRole("button", { name: "Sign in" }).click();
  await admin.getByRole("link", { name: "Admin" }).click();
  await expect(admin.getByRole("heading", { name: "Administration" })).toBeVisible();
  await expect(admin.getByText("Registered users")).toBeVisible();
  for (const tab of ["Users", "Model performance", "Monitoring", "Audit logs", "System"]) await admin.getByRole("tab", { name: tab }).click();
  await expect(admin.getByText("Dataset information")).toBeVisible();
  await admin.getByRole("tab", { name: "Model performance" }).click();
  await expect(admin.getByText("Confusion matrix (test set)")).toBeVisible();
  await expect(admin.getByText(/existing model retained/)).toBeVisible();
});

test("model insights page renders SHAP charts", async ({ page }) => {
  await register(page);
  await page.getByRole("link", { name: "Model insights" }).click();
  await expect(page.getByRole("heading", { name: "Global feature importance" })).toBeVisible();
  await expect(page.getByRole("img", { name: /SHAP summary plot/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Feature dependence" })).toBeVisible();
});

test("@mobile responsive layout and navigation", async ({ page }) => {
  await page.goto("/");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await register(page);
  await page.getByRole("button", { name: "Open menu" }).click();
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "New assessment" }).click();
  await expect(page.getByText("Step 1 of 4")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await completeAssessment(page, { save: true });
  await expect(page.getByText("What shaped this estimate")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

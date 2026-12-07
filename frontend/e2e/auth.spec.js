import { test, expect } from "@playwright/test";

/**
 * Assumes a running backend at whatever VITE_API_BASE_URL points the
 * frontend at, with a clean/seeded test database. In CI this would run
 * against a docker-compose stack (backend + disposable Mongo container) —
 * see docs/TEST_PLAN.md for the full environment setup.
 */

test.describe("Authentication", () => {
  test("student can register, see the verify-email screen", async ({ page }) => {
    await page.goto("/register");

    await page.getByLabel("Full Name").fill("Playwright Test Student");
    await page.getByLabel("Email").fill(`e2e-${Date.now()}@example.com`);
    await page.getByLabel("Password", { exact: true }).fill("Password123");
    await page.getByRole("button", { name: "Create Account" }).click();

    await expect(page.getByText("Verify your email")).toBeVisible();
  });

  test("shows a validation error for a too-short password", async ({ page }) => {
    await page.goto("/register");
    await page.getByLabel("Full Name").fill("Test");
    await page.getByLabel("Email").fill("test@example.com");
    await page.getByLabel("Password", { exact: true }).fill("short");
    await page.getByRole("button", { name: "Create Account" }).click();

    // HTML5 minlength validation should block submission; the request never fires
    await expect(page).toHaveURL(/register/);
  });

  test("login with invalid credentials shows an error message", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Email").fill("nonexistent@example.com");
    await page.getByLabel("Password").fill("WrongPassword123");
    await page.getByRole("button", { name: "Log In" }).click();

    await expect(page.getByText(/incorrect email or password|could not validate/i)).toBeVisible();
  });

  test("forgot password shows a generic confirmation regardless of email existing", async ({ page }) => {
    await page.goto("/forgot-password");
    await page.getByLabel("Email").fill("someone@example.com");
    await page.getByRole("button", { name: "Send Reset Link" }).click();

    await expect(page.getByText(/reset link has been sent/i)).toBeVisible();
  });

  test("unauthenticated user is redirected away from the dashboard", async ({ page }) => {
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/login/);
  });
});

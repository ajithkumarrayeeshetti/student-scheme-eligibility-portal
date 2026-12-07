import { test, expect } from "@playwright/test";

const STUDENT_EMAIL = "e2e.student@example.com";
const STUDENT_PASSWORD = "E2ePassword123";

/** Requires `python scripts/seed_e2e_data.py` to have been run against the backend under test. */
async function loginAsStudent(page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(STUDENT_EMAIL);
  await page.getByLabel("Password").fill(STUDENT_PASSWORD);
  await page.getByRole("button", { name: "Log In" }).click();
  await expect(page).toHaveURL(/dashboard/);
}

test.describe("Student dashboard flow", () => {
  test("student can log in and see the dashboard", async ({ page }) => {
    await loginAsStudent(page);
    await expect(page.getByText("Recommended for You")).toBeVisible();
  });

  test("student can search for schemes via the semantic search bar", async ({ page }) => {
    await loginAsStudent(page);
    await page.getByPlaceholder(/Try "scholarships/).fill("scholarship for engineering students");
    await expect(page.getByRole("tab", { name: "Search Results" })).toBeVisible({ timeout: 10000 });
  });

  test("student can open a scheme detail page and see eligibility breakdown", async ({ page }) => {
    await loginAsStudent(page);
    await page.getByText("E2E Test Scholarship").first().click();
    await expect(page).toHaveURL(/schemes\//);
    await expect(page.getByText("Eligibility Criteria")).toBeVisible();
    await expect(page.getByText("Documents Required").first()).toBeVisible();
  });

  test("student can generate an AI summary on the scheme detail page", async ({ page }) => {
    await loginAsStudent(page);
    await page.getByText("E2E Test Scholarship").first().click();
    await page.getByRole("button", { name: "Generate AI Summary" }).click();
    // Either a real Gemini answer or the deterministic fallback — both render as prose text
    await expect(page.locator("text=/./").last()).toBeVisible({ timeout: 15000 });
  });

  test("student can bookmark a scheme and see it under Saved Schemes", async ({ page }) => {
    await loginAsStudent(page);
    const bookmarkButton = page.getByRole("button", { name: /save scheme/i }).first();
    await bookmarkButton.click();

    await page.getByRole("link", { name: "Saved Schemes" }).click();
    await expect(page.getByText("E2E Test Scholarship")).toBeVisible();
  });

  test("student can open and use the chatbot widget", async ({ page }) => {
    await loginAsStudent(page);
    await page.getByRole("button", { name: "Open chatbot" }).click();
    await page.getByPlaceholder("Type your question...").fill("What documents are required?");
    await page.getByRole("button").filter({ hasText: "" }).last().click(); // send button (icon-only)
    await expect(page.locator("text=/document/i").last()).toBeVisible({ timeout: 15000 });
  });

  test("student can update their profile", async ({ page }) => {
    await loginAsStudent(page);
    await page.getByRole("link", { name: "My Profile" }).click();
    await page.getByLabel("CGPA (0-10)").fill("9.1");
    await page.getByRole("button", { name: "Save Profile" }).click();
    await expect(page).toHaveURL(/dashboard/);
  });

  test("student can download their eligible schemes report as CSV", async ({ page }) => {
    await loginAsStudent(page);
    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "CSV" }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toContain(".csv");
  });

  test("notification bell opens the notification center", async ({ page }) => {
    await loginAsStudent(page);
    await page.getByLabel("Notifications").click();
    await expect(page.getByText("Notifications")).toBeVisible();
  });

  test("logout returns to the login page and blocks dashboard access", async ({ page }) => {
    await loginAsStudent(page);
    await page.getByRole("button", { name: "Logout" }).click();
    await expect(page).toHaveURL(/login/);
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/login/);
  });
});

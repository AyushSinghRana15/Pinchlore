import { expect, test } from "@playwright/test";

const PAGES = { "/": "Learn the dish", "/how-it-works": "From her hands", "/privacy": "kitchen has a door", "/questions": "Questions people ask", "/start": "Start your family", "/sign-in": "Welcome back" };

for (const [name, width] of [["phone", 360], ["tablet", 768], ["laptop", 1366]] as const)
  test(`every page fits a ${name}`, async ({ browser }) => {
    const page = await (await browser.newContext({ viewport: { width, height: 800 } })).newPage();
    const broken: string[] = [];
    page.on("pageerror", (e) => broken.push(e.message));
    page.on("response", (r) => { if (r.status() >= 400) broken.push(`${r.status()} ${r.url()}`); });
    for (const [path, title] of Object.entries(PAGES)) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toContainText(title);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${path} scrolls sideways`).toBeLessThanOrEqual(0);
    }
    expect(broken).toEqual([]);
  });

test("finding the way in", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "See how it works" }).click();
  await expect(page).toHaveURL(/how-it-works/);
  await page.getByRole("banner").getByRole("link", { name: "Start your family" }).click();
  await expect(page.getByRole("button", { name: "Start our family" })).toBeVisible();
  await page.goto("/app"); // not signed in
  await expect(page).toHaveURL(/\/sign-in$/);
});

test("Google is a choice where it's set up, and its problems are explained", async ({ page }) => {
  await page.route("**/api/sign-in", (r) => r.fulfill({ json: { google: true } }));
  await page.goto("/sign-in?google=unknown");
  await expect(page.getByRole("alert").filter({ hasText: "isn't connected to a family yet" })).toBeVisible();
  await expect(page).toHaveURL(/\/sign-in$/);
  await expect(page.getByRole("button", { name: "Continue with Google" })).toBeVisible();
  await page.goto("/start");
  await page.getByLabel("Google").check();
  await expect(page.getByLabel("Password", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Start with Google" })).toBeVisible();
});

test("comparing two pans with the keyboard", async ({ page }) => {
  await page.goto("/");
  const slider = page.getByRole("slider");
  await slider.focus();
  await page.keyboard.press("End");
  await expect(page.locator(".frame img").nth(1)).toHaveCSS("clip-path", "inset(0px 0%)".replace("0px 0%", "0px 0% 0px 0px"));
});

test("the page is whole when 3D can't run", async ({ browser }) => {
  const page = await (await browser.newContext()).newPage();
  await page.addInitScript(() => { HTMLCanvasElement.prototype.getContext = () => null; });
  await page.goto("/");
  await expect(page.locator(".pan")).toHaveCSS("opacity", "1");
  await expect(page.locator("canvas.ready")).toHaveCount(0);
});

import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, speak, test, type Page } from "./fixtures";

// Narrow Android-sized screens and keyboard only. Chromium emulation: not evidence about a real phone.
const ACCESS = "synthetic-demo-employer-1";

async function fits(page: Page, screen: string) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((v) => `${screen} ${v.id}: ${v.nodes[0].html}`)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), screen).toBeLessThanOrEqual(0);
  // WCAG 2.2 target size (24px). Inline links are exempt; there are only buttons and fields here.
  const small = await page.locator("button, select, input:not([type=hidden]), textarea").evaluateAll((all) =>
    all.filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.width < 24 || r.height < 24); })
      .map((e) => e.outerHTML.slice(0, 80)));
  expect(small, screen).toEqual([]);
}

/** Tab to the control and press Enter, as someone with no touch or mouse would. */
async function press(page: Page, name: string | RegExp) {
  const target = page.getByRole("button", { name }).first();
  await expect(target).toBeEnabled();
  for (let i = 0; i < 80; i++) {
    await page.keyboard.press("Tab");
    if (await target.evaluate((e) => e === document.activeElement)) {
      // the focus must be visible, not only present
      expect(await target.evaluate((e) => getComputedStyle(e).outlineStyle + getComputedStyle(e).boxShadow)).not.toBe("nonenone");
      await page.keyboard.press("Enter");
      return;
    }
  }
  throw new Error(`Keyboard never reached ${name}`);
}

test.beforeAll(() => {
  execFileSync(process.env.PYTHON ?? "python", ["-m", "app.seed"], {
    cwd: path.join(__dirname, "../../backend"),
    env: {
      ...process.env,
      DEMO_EMPLOYER_CODE: ACCESS,
      DATABASE_URL: process.env.TEST_DATABASE_URL ?? "postgresql+psycopg://shramsetu:shramsetu@127.0.0.1:5432/shramsetu_test",
    },
  });
});

for (const width of [320, 360]) {
  test(`${width}px, Marathi, keyboard only: consent, profile, wages, sharing, jobs, employer`, async ({ page, browser }) => {
    test.setTimeout(90_000);
    await page.setViewportSize({ width, height: 640 });
    await page.goto("/");
    await fits(page, "language");
    await press(page, /मराठी/);
    await fits(page, "consent");
    await press(page, "हो, मला मान्य आहे");
    await page.getByLabel("नमुना निवडा").selectOption("mr-mason");
    await fits(page, "speak");
    await speak(page);
    await fits(page, "review");
    await press(page, /हो, सगळं बरोबर आहे/);
    await fits(page, "profile");

    await press(page, "मजुरीचा हिशोब");
    await page.getByLabel(/मालक किंवा ठेकेदाराचं नाव/).fill("डेमो बिल्डर्स");
    await page.getByLabel(/एका दिवसाची ठरलेली मजुरी/).fill("700");
    await fits(page, "new agreement");
    await press(page, "काम जोडा");
    await press(page, "कामाचा दिवस जोडा");
    await press(page, "दिवस लिहा");
    await expect(page.getByTestId("difference")).toBeVisible();
    await fits(page, "wages");
    await press(page, /मालकाकडून पुष्टी मागा/);
    const code = (await page.getByTestId("share-code").textContent())!;
    await fits(page, "share code");

    const other = await browser.newContext({ baseURL: "http://localhost:3100", viewport: { width, height: 640 } });
    const boss = await other.newPage();
    await boss.goto("/employer");
    await fits(boss, "employer sign-in");
    await boss.getByLabel("Your employer access code").fill(ACCESS);
    await press(boss, "Sign in");
    await boss.getByLabel("Code from the worker").fill(code);
    await press(boss, "Open record");
    await expect(boss.getByRole("button", { name: "Confirm: this is correct" })).toBeVisible();
    await fits(boss, "employer record");
    await press(boss, "Decline to answer");
    await expect(boss.getByRole("status")).toBeVisible();
    await press(boss, "New listing");
    await fits(boss, "employer listing form");
    await other.close();

    await page.goto("/");
    await press(page, "काम शोधा");
    await expect(page.getByRole("article").first()).toBeVisible();
    await fits(page, "jobs");
    await press(page, /मला हे काम हवं आहे/);
    await fits(page, "interest consent");
  });
}

test("an employer signing in on the worker's browser is refused, and the worker stays signed in", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /हिन्दी/ }).click();
  await page.getByRole("button", { name: "हाँ, मुझे मंज़ूर है" }).click();
  await expect(page.getByRole("button", { name: "दबाकर बोलिए" })).toBeVisible();
  await page.goto("/employer");
  await page.getByLabel("Your employer access code").fill(ACCESS);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert").first()).toContainText("A worker is signed in on this browser");
  await page.goto("/");
  await expect(page.getByRole("button", { name: "दबाकर बोलिए" })).toBeVisible();
});

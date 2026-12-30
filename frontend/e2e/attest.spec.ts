import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import path from "node:path";
import { begin, expect, speak, test, type Page } from "./fixtures";

const ACCESS = "synthetic-demo-employer-1";

async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes[0].html}`)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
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

test("worker shares a ₹700 wage record, employer confirms it, worker sees who did", async ({ page, browser }) => {
  await begin(page, "hi");
  await speak(page);
  await page.getByRole("button", { name: /हाँ, सब सही है/ }).click();
  await page.getByRole("button", { name: "मज़दूरी का हिसाब" }).click();
  await page.getByLabel("मालिक या ठेकेदार का नाम").fill("डेमो बिल्डर्स");
  await page.getByLabel("एक दिन की तय मज़दूरी (रुपये)").fill("700");
  await page.getByRole("button", { name: "काम जोड़िए" }).click();
  await page.getByRole("button", { name: "काम का दिन जोड़िए" }).click();
  await page.getByRole("button", { name: "दिन लिखिए" }).click();
  await page.getByRole("button", { name: "मिले पैसे जोड़िए" }).click();
  await page.getByLabel("कितने रुपये मिले").fill("500");
  await page.getByRole("button", { name: "पैसे लिखिए" }).click();
  await expect(page.getByTestId("difference")).toHaveText("₹200 मिलना बाकी है");
  await page.getByRole("button", { name: /मालिक से पुष्टि माँगिए/ }).click();
  const code = (await page.getByTestId("share-code").textContent())!;
  await accessible(page);

  const other = await browser.newContext({ baseURL: "http://localhost:3100", viewport: { width: 360, height: 740 } });
  const boss = await other.newPage();
  await boss.goto("/employer");
  await boss.getByLabel("Your employer access code").fill(ACCESS);
  await boss.getByRole("button", { name: "Sign in" }).click();
  await boss.getByLabel("Code from the worker").fill(code);
  await boss.getByRole("button", { name: "Open record" }).click();
  await expect(boss.getByText("Earned ₹700, paid ₹500, difference ₹200")).toBeVisible();
  await accessible(boss);
  await boss.getByRole("button", { name: "Confirm: this is correct" }).click();
  await expect(boss.getByRole("status")).toHaveText("You confirmed this record.");
  await other.close();

  await page.reload(); // persisted, not just on screen
  const answer = page.locator('[data-decision="confirmed"]');
  await expect(answer).toContainText("Demo Builders");
  await expect(answer).toContainText("सही बताया");
  await expect(answer).toContainText("₹700");
  await accessible(page);
  if (process.env.SCREENSHOTS) await page.screenshot({ path: `${process.env.SCREENSHOTS}/attested.png`, fullPage: true });
});

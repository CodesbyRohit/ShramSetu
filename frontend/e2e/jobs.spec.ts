import AxeBuilder from "@axe-core/playwright";
import { execFileSync } from "node:child_process";
import path from "node:path";
import { begin, expect, speak, test, type Page } from "./fixtures";

const ACCESS = "synthetic-demo-employer-1";
const shot = (page: Page, name: string) =>
  process.env.SCREENSHOTS ? page.screenshot({ path: `${process.env.SCREENSHOTS}/${name}.png`, fullPage: true }) : undefined;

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

test("worker sees why a job matches, shows interest, and withdraws it", async ({ page, browser }) => {
  await begin(page, "hi");
  await speak(page); // synthetic mason in ठाणे earning ₹850
  await page.getByRole("button", { name: /हाँ, सब सही है/ }).click();
  await page.getByRole("button", { name: "काम ढूँढिए" }).click();

  await expect(page.getByTestId("used")).toContainText("आपके प्रोफ़ाइल की जगह: ठाणे");
  await expect(page.getByLabel(/कम से कम रोज़ की मज़दूरी/)).toHaveValue(""); // not filled from what they earn now
  const first = page.getByRole("article").first();
  await expect(first).toHaveAttribute("data-job", "ठाणे");
  await expect(first).toContainText("आपके इलाके में: ठाणे");
  await expect(first).toContainText("₹950 रोज़");
  await expect(first).toContainText("काम मिलता है:");
  await accessible(page);
  await shot(page, "jobs");

  await first.getByRole("button", { name: /मुझे यह काम चाहिए/ }).click();
  await expect(first).toContainText("नाम, फ़ोन या प्रोफ़ाइल नहीं दिखेगा");
  await accessible(page);
  await first.getByRole("button", { name: "हाँ, मेरी रुचि बताइए" }).click();
  const reference = (await first.getByTestId("reference").textContent())!;

  const other = await browser.newContext({ baseURL: "http://localhost:3100", viewport: { width: 360, height: 740 } });
  const boss = await other.newPage();
  await boss.goto("/employer");
  await boss.getByLabel("Your employer access code").fill(ACCESS);
  await boss.getByRole("button", { name: "Sign in" }).click();
  const theirs = boss.getByTestId("interest").filter({ hasText: reference });
  await expect(theirs).toBeVisible();
  await expect(boss.getByText("रमेश")).toHaveCount(0);
  await accessible(boss);
  await shot(boss, "employer-jobs");

  await page.reload();
  await page.getByRole("button", { name: "काम ढूँढिए" }).click();
  await expect(first.getByTestId("reference")).toHaveText(reference); // saved, not just on screen
  await first.getByRole("button", { name: "रुचि वापस लीजिए" }).click();
  await expect(first.getByRole("button", { name: /मुझे यह काम चाहिए/ })).toBeVisible();
  await boss.getByRole("button", { name: "Refresh" }).click();
  await expect(theirs).toHaveCount(0);

  // Create and close a listing.
  await boss.getByRole("button", { name: "New listing" }).click();
  await boss.getByLabel("Area").selectOption("विरार");
  await boss.getByLabel("Pay per day (rupees)").fill("777");
  await accessible(boss);
  await boss.getByRole("button", { name: "Save listing" }).click();
  const added = boss.getByRole("listitem", { name: /विरार, ₹777/ }).first();
  await expect(added).toContainText("Status: open");
  await added.getByRole("button", { name: /^Close/ }).click();
  await expect(added).toContainText("Status: closed");
  await other.close();
});

test("Marathi: an impossible filter gives a clear empty state, and a failed load can be retried", async ({ page }) => {
  await begin(page, "mr");
  await page.getByLabel("नमुना निवडा").selectOption("mr-mason");
  await speak(page);
  await page.getByRole("button", { name: /हो, सगळं बरोबर आहे/ }).click();
  await page.route("**/api/v1/worker/jobs/search", (route) => route.abort());
  await page.getByRole("button", { name: "काम शोधा" }).click();
  await expect(page.getByRole("alert").first()).toContainText("इंटरनेट चालत नाही");
  await page.unroute("**/api/v1/worker/jobs/search");
  await page.getByRole("button", { name: /पुन्हा/ }).click();

  await expect(page.getByRole("article").first()).toBeVisible();
  await page.getByLabel(/कमीत कमी रोजची मजुरी/).fill("9000");
  await page.getByRole("button", { name: "कामं दाखवा" }).click();
  await expect(page.getByText("या पसंतीने काम सापडलं नाही")).toBeVisible();
  await accessible(page);
  await shot(page, "jobs-empty-marathi");
});

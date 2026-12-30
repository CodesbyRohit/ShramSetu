import AxeBuilder from "@axe-core/playwright";
import { begin, expect, speak, test, type Page } from "./fixtures";

const shot = (page: Page, name: string) =>
  process.env.SCREENSHOTS ? page.screenshot({ path: `${process.env.SCREENSHOTS}/${name}.png`, fullPage: true }) : undefined;

async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes[0].html}`)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
}

async function profile(page: Page) {
  await begin(page, "hi");
  await speak(page);
  await page.getByRole("button", { name: /हाँ, सब सही है/ }).click();
  await expect(page.getByRole("heading", { name: "आपका काम का प्रोफ़ाइल" })).toBeVisible();
}

const daysAgo = (n: number) => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(Date.now() - n * 86_400_000);

test("wage register: agreed rate, days and a part payment show exactly what is due", async ({ page }) => {
  await profile(page);
  await page.getByRole("button", { name: "मज़दूरी का हिसाब" }).click();
  await expect(page.getByLabel("एक दिन की तय मज़दूरी (रुपये)")).toHaveValue("850"); // from the confirmed profile
  await page.getByLabel("मालिक या ठेकेदार का नाम").fill("डेमो बिल्डर्स");
  await page.getByLabel("किस तारीख से काम शुरू हुआ").fill(daysAgo(5));
  await accessible(page);
  await page.getByRole("button", { name: "काम जोड़िए" }).click();

  const due = page.getByTestId("difference");
  await expect(due).toHaveText("हिसाब बराबर है");
  for (const [ago, how] of [[3, "2"], [2, "1"]] as const) {
    await page.getByRole("button", { name: "काम का दिन जोड़िए" }).click();
    await page.getByLabel("तारीख").fill(daysAgo(ago));
    await page.getByLabel("कितना काम").selectOption(how);
    await page.getByRole("button", { name: "दिन लिखिए" }).click();
    await expect(page.getByRole("button", { name: "काम का दिन जोड़िए" })).toBeVisible();
  }
  await expect(due).toHaveText("₹1,275 मिलना बाकी है"); // 850 + 425

  await page.getByRole("button", { name: "मिले पैसे जोड़िए" }).click();
  await page.getByLabel("तारीख").fill(daysAgo(1));
  await page.getByLabel("कितने रुपये मिले").fill("1000.50");
  await page.getByRole("button", { name: "पैसे लिखिए" }).click();
  await expect(due).toHaveText("₹274.50 मिलना बाकी है");
  await expect(page.getByText("कमाई ₹1,275, मिले ₹1,000.50")).toBeVisible();
  await accessible(page);
  await shot(page, "10-wages");

  // The same day twice is refused with a reason.
  await page.getByRole("button", { name: "काम का दिन जोड़िए" }).click();
  await page.getByLabel("तारीख").fill(daysAgo(3));
  await page.getByRole("button", { name: "दिन लिखिए" }).click();
  await expect(page.getByRole("alert").first()).toContainText("यह दिन पहले से लिखा है");
  await page.getByRole("button", { name: "रहने दीजिए" }).click();

  // A mistake is struck out, stays visible, and is no longer counted.
  await page.getByRole("button", { name: /काटिए.*पैसे मिले/ }).click();
  await expect(due).toHaveText("₹1,275 मिलना बाकी है");
  await expect(page.getByText("काटी गई, हिसाब में नहीं")).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "मज़दूरी का हिसाब" }).click();
  await expect(due).toHaveText("₹1,275 मिलना बाकी है");
});

test("recovery code opens the profile on a new phone and signs out the old one", async ({ page, browser }) => {
  await profile(page);
  await page.getByRole("button", { name: "वापसी कोड बनाइए" }).click();
  const code = await page.getByTestId("recovery-code").innerText();
  await accessible(page);
  await shot(page, "11-recovery");

  const phone = await browser.newContext({ baseURL: "http://localhost:3100", viewport: { width: 360, height: 740 } });
  const other = await phone.newPage();
  await other.goto("/");
  await other.getByRole("button", { name: /हिन्दी/ }).click();
  await other.getByRole("button", { name: "मेरे पास वापसी कोड है" }).click();
  await accessible(other);
  await other.getByLabel("अपना 16 अंकों का कोड भरिए").fill("0000 0000 0000 0000");
  await other.getByRole("button", { name: "मेरा प्रोफ़ाइल खोलिए" }).click();
  await expect(other.getByRole("alert").first()).toContainText("यह कोड सही नहीं है");
  await other.getByLabel("अपना 16 अंकों का कोड भरिए").fill(code);
  await other.getByRole("button", { name: "मेरा प्रोफ़ाइल खोलिए" }).click();
  await expect(other.locator("[data-claim=name]")).toContainText("रमेश यादव");
  await phone.close();

  await page.reload();
  await expect(page.getByRole("button", { name: /हिन्दी/ })).toBeVisible();
});

test("signing out of a shared phone warns if there is no recovery code", async ({ page }) => {
  await profile(page);
  await page.getByRole("button", { name: "इस फ़ोन से बाहर निकलिए" }).click();
  await expect(page.getByText("वापसी कोड के बिना आप अपना प्रोफ़ाइल फिर नहीं खोल पाएँगे।")).toBeVisible();
  await page.getByRole("button", { name: "हाँ, बाहर निकलिए" }).click();
  await page.reload();
  await expect(page.getByRole("button", { name: /हिन्दी/ })).toBeVisible();
});

test("the saved profile survives closing the browser", async ({ page, browser, context }) => {
  await profile(page);
  const state = await context.storageState();
  await context.close();
  const reopened = await browser.newContext({ storageState: state, baseURL: "http://localhost:3100" });
  const again = await reopened.newPage();
  await again.goto("/");
  await expect(again.locator("[data-claim=daily_wage_paise]")).toContainText("₹850");
  await reopened.close();
});

import AxeBuilder from "@axe-core/playwright";
import { begin, expect, record, speak, test, type Page } from "./fixtures";

const claim = (page: Page, field: string) => page.locator(`[data-claim=${field}]`);
const row = (page: Page, field: string) => page.locator(`[data-field=${field}]`);
const shot = (page: Page, name: string) =>
  process.env.SCREENSHOTS ? page.screenshot({ path: `${process.env.SCREENSHOTS}/${name}.png`, fullPage: true }) : undefined;

async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes[0].html}`)).toEqual([]);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
}

test("Hindi: speak, answer the missing question, confirm, and find the profile again", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Demo mode: speech recognition is simulated")).toBeVisible();
  await accessible(page);
  await shot(page, "1-language");
  await page.getByRole("button", { name: /हिन्दी/ }).click();
  await accessible(page);
  await shot(page, "2-consent");
  await page.getByRole("button", { name: "हाँ, मुझे मंज़ूर है" }).click();

  await page.getByLabel("नमूना चुनिए").selectOption("hi-cook");
  await accessible(page);
  await shot(page, "3-speak");

  const upload = page.waitForResponse((r) => r.url().endsWith("/voice-notes"));
  await speak(page);
  expect((await upload).status()).toBe(201); // the server checks the bytes, so a real recording was sent

  await expect(page.getByRole("heading", { name: "आप यह काम कितने साल से कर रहे हैं?" })).toBeVisible();
  await accessible(page);
  await shot(page, "4-question");
  await speak(page);

  await expect(page.getByRole("heading", { name: "क्या यह सही है?" })).toBeVisible();
  await expect(row(page, "experience_months")).toContainText("7 साल"); // not 35, which was her age
  await expect(row(page, "skills")).toContainText("नमूना वाक्य");
  await accessible(page);
  await shot(page, "5-review");
  await page.getByRole("button", { name: /हाँ, सब सही है/ }).click();

  await expect(page.getByRole("heading", { name: "आपका काम का प्रोफ़ाइल" })).toBeVisible();
  await page.reload();
  await expect(claim(page, "name")).toContainText("सुनीता");
  await expect(claim(page, "experience_months")).toContainText("7 साल");
  await expect(claim(page, "location")).toContainText("अंधेरी");
  await expect(page.getByText("अभी किसी मालिक ने पुष्टि नहीं की है")).toBeVisible();
  await accessible(page);
  await shot(page, "6-profile");
});

test("Marathi: an unclear range is asked about, then the worker corrects the wage", async ({ page }) => {
  await begin(page, "mr");
  await page.getByLabel("नमुना निवडा").selectOption("mr-painter");
  await speak(page);
  await expect(page.getByText("आम्ही “7 वर्षं” ऐकलं, पण खात्री नाही.")).toBeVisible();
  await page.getByRole("button", { name: "लिहून सांगा" }).click();
  await page.getByLabel("वर्षं").fill("6");
  await page.getByLabel("महिने").fill("6");
  await page.getByRole("button", { name: "हे ठेवा" }).click();

  await expect(page.getByRole("heading", { name: "हे बरोबर आहे का?" })).toBeVisible();
  await expect(row(page, "experience_months")).toContainText("तुम्ही स्वतः भरलं");
  await page.getByRole("button", { name: "एका दिवसाची मजुरी: जोडा" }).click();
  await page.getByLabel(/एका दिवसाची मजुरी/).fill("750.50");
  await accessible(page);
  await page.getByRole("button", { name: "हे ठेवा" }).click();
  await page.getByRole("button", { name: /हो, सगळं बरोबर आहे/ }).click();
  await expect(claim(page, "daily_wage_paise")).toContainText("₹750.50");
  await expect(claim(page, "experience_months")).toContainText("6 वर्षं 6 महिने");
  await shot(page, "7-profile-marathi");
});

test("uncertain value blocks saving until the worker accepts it", async ({ page }) => {
  await begin(page, "hi");
  await page.getByRole("button", { name: "लिखकर बताइए" }).click();
  await page.getByLabel("अपने काम के बारे में लिखिए").fill("मैं दस साल से प्लंबर हूँ, ठाणे में। आठ सौ रुपये मिलते हैं।");
  await page.getByRole("button", { name: "भेजिए" }).click();
  const confirm = page.getByRole("button", { name: /हाँ, सब सही है/ });
  await expect(confirm).toBeDisabled();
  await expect(row(page, "daily_wage_paise")).toContainText("आपने लिखा");
  await accessible(page);
  await shot(page, "8-uncertain");
  await page.getByRole("button", { name: "सही है", exact: true }).click();
  await expect(confirm).toBeEnabled();
});

test("dropped connection: the recording is kept and can be sent again", async ({ page, context }) => {
  await begin(page, "hi");
  await record(page);
  await context.setOffline(true);
  await page.getByRole("button", { name: "भेजिए" }).click();
  await expect(page.getByRole("alert").first()).toContainText("इंटरनेट नहीं चल रहा");
  await shot(page, "9-offline");
  await context.setOffline(false);
  await page.getByRole("button", { name: "भेजिए" }).click();
  await expect(page.getByRole("heading", { name: "क्या यह सही है?" })).toBeVisible();
});

test("understanding fails: retry works without recording again, even after a reload", async ({ page }) => {
  await begin(page, "hi");
  await page.route("**/extract", (route) =>
    route.fulfill({ status: 503, json: { error: { code: "provider_unavailable", message: "x" } } }));
  await speak(page);
  await expect(page.getByRole("alert").first()).toContainText("आवाज़ समझने की सेवा अभी बंद है");
  await page.unroute("**/extract");
  await page.reload();
  await page.getByRole("button", { name: "फिर कोशिश करें" }).click();
  await expect(page.getByRole("heading", { name: "क्या यह सही है?" })).toBeVisible();
});

test("withdrawing consent, then deleting everything", async ({ page }) => {
  await begin(page, "hi");
  await speak(page);
  await page.getByRole("button", { name: /हाँ, सब सही है/ }).click();
  await page.getByRole("button", { name: "आवाज़ की इजाज़त वापस लें" }).click();
  await expect(page.getByText("आवाज़ की इजाज़त बंद है")).toBeVisible();
  await expect(claim(page, "name")).toBeVisible();

  await page.getByRole("button", { name: "सब कुछ मिटाएँ" }).click();
  await accessible(page);
  await page.getByRole("button", { name: "हाँ, मिटा दीजिए" }).click();
  await expect(page.getByText("आपकी सारी जानकारी मिटा दी गई है।")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: /हिन्दी/ })).toBeVisible();
});

test("microphone refused: the worker is told and can type instead", async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException("no", "NotAllowedError"));
  });
  await begin(page, "hi");
  await page.getByRole("button", { name: "दबाकर बोलिए" }).click();
  await expect(page.getByRole("alert").first()).toContainText("माइक की इजाज़त नहीं मिली");
  await expect(page.getByRole("button", { name: "लिखकर बताइए" })).toBeVisible();
});

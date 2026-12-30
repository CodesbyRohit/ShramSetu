import { begin, expect, speak, test, type Page } from "./fixtures";

const mode = (page: Page, name: string) => page.request.get(`http://127.0.0.1:8199/mode/${name}`);
const DEMO_WORDS = ["रमेश यादव", "ठाणे", "नमूना वाक्य", "Demo mode"];

async function noScriptedText(page: Page) {
  const text = await page.locator("body").innerText();
  for (const words of DEMO_WORDS) expect(text).not.toContain(words);
}

test("consent names the company that receives the voice, and no demo label is shown", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /हिन्दी/ }).click();
  await expect(page.getByText("Google Gemini को भेजे जाएँगे")).toBeVisible();
  await expect(page.getByText(/Demo mode/)).toHaveCount(0);
});

for (const [name, message] of [
  ["down", "आवाज़ समझने की सेवा अभी बंद है"], ["quota", "आज आवाज़ की सीमा पूरी हो गई"],
  ["refused", "यह रिकॉर्डिंग समझी नहीं जा सकी"], ["garbage", "जवाब ठीक से नहीं मिला"], ["nospeech", "कोई शब्द सुनाई नहीं दिया"],
] as const) {
  test(`provider ${name}: a clear message, the recording kept, no scripted text`, async ({ page }) => {
    await begin(page, "hi");
    await mode(page, name);
    await speak(page);
    await expect(page.getByRole("alert").first()).toContainText(message);
    await noScriptedText(page);
    const me = await (await page.request.get("/api/v1/worker/me")).json();
    expect(me.draft?.notes ?? []).toEqual([]);
    expect(me.profile).toBeNull();

    await mode(page, "ok"); // the same recording can be sent again
    await page.getByRole("button", { name: "भेजिए" }).click();
    await expect(page.getByRole("heading", { name: "आपको कौन सा काम आता है?" })).toBeVisible();
  });
}

test("a confident, wrong model cannot save its mistakes", async ({ page }) => {
  await mode(page, "ok");
  await begin(page, "hi");
  await speak(page);
  // Wrong trade code: the words say painter, so the worker is asked about it.
  await expect(page.getByText("हमने “पेंटर” सुना, पर पक्का नहीं है।")).toBeVisible();
  await noScriptedText(page);
  const draft = (await (await page.request.get("/api/v1/worker/me")).json()).draft;
  const fields = Object.fromEntries(draft.fields.map((f: { field: string }) => [f.field, f]));
  expect(fields.skills).toMatchObject({ value: [{ code: "painter" }], state: "uncertain" });
  expect(fields.experience_months).toMatchObject({ value: 6, state: "uncertain" }); // not 6 years, not age 30
  expect(fields.name).toBeUndefined(); // invented quote
  await page.getByRole("button", { name: "सही है", exact: true }).click();
  await expect(page.getByRole("heading", { name: "आप यह काम कितने साल से कर रहे हैं?" })).toBeVisible();
  expect(fields.location.source).toMatchObject({ simulated: false, asr_provider: "gemini" });
});

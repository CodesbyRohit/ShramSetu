import { chromium, expect, test as base, type Page } from "@playwright/test";
import { audioFile } from "./make-audio";

type Mic = "tone" | "silence";

export const test = base.extend<object, { mic: Mic }>({
  mic: ["tone", { option: true, scope: "worker" }],
  // Chromium's fake microphone plays a WAV file, so the page's real recording code runs.
  browser: [
    async ({ mic }, provide) => {
      const browser = await chromium.launch({
        args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${audioFile(mic)}`],
      });
      await provide(browser);
      await browser.close();
    },
    { scope: "worker" },
  ],
});
export { expect, type Page };

export async function begin(page: Page, language: "hi" | "mr") {
  await page.goto("/");
  await page.getByRole("button", { name: language === "hi" ? /हिन्दी/ : /मराठी/ }).click();
  await page.getByRole("button", { name: language === "hi" ? "हाँ, मुझे मंज़ूर है" : "हो, मला मान्य आहे" }).click();
}

export async function record(page: Page) {
  await page.getByRole("button", { name: /दबाकर बोलिए|दाबून बोला/ }).click();
  await page.waitForTimeout(1200);
  await page.getByRole("button", { name: /बोल लिया, रोकिए|बोलून झालं, थांबवा/ }).click();
}

export async function speak(page: Page) {
  await record(page);
  await page.getByRole("button", { name: /^(भेजिए|पाठवा)$/ }).click();
}

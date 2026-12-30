import { begin, expect, record, test } from "./fixtures";

test.use({ mic: "silence" });

test("silence is caught on the phone and never uploaded", async ({ page }) => {
  let uploads = 0;
  page.on("request", (r) => { if (r.url().endsWith("/voice-notes")) uploads++; });
  await begin(page, "hi");
  await record(page);
  await expect(page.getByRole("alert").first()).toContainText("आवाज़ नहीं आई");
  expect(uploads).toBe(0);
});

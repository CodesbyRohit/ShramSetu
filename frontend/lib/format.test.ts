import { describe, expect, it } from "vitest";
import { experience, FIELDS, rupees, show, toPaise } from "./format";
import { copy, skillNames } from "./i18n";

describe("money", () => {
  it.each([[-27550, "-₹275.50"], [85000, "₹850"], [120050, "₹1,200.50"], [5, "₹0.05"], [1000000, "₹10,000"]])("%i paise is %s", (paise, text) => {
    expect(rupees(paise)).toBe(text);
  });
  it.each([["850", 85000], ["1,200.5", 120050], ["₹ 19.99", 1999], ["0.07", 7]])("%s parses exactly", (text, paise) => {
    expect(toPaise(text)).toBe(paise);
  });
  it.each(["", "abc", "-5", "1.234", "1e5", "12345678"])("rejects %j", (text) => expect(toPaise(text)).toBeNull());
});

describe("experience", () => {
  it("shows years and months", () => {
    expect(experience(144, "hi")).toBe("12 साल");
    expect(experience(18, "mr")).toBe("1 वर्षं 6 महिने");
    expect(experience(0, "hi")).toBe("0 महीने");
  });
});

describe("copy", () => {
  it("has every message in both languages", () => {
    expect(Object.keys(copy.mr).sort()).toEqual(Object.keys(copy.hi).sort());
    expect(Object.keys(copy.mr.errors).sort()).toEqual(Object.keys(copy.hi.errors).sort());
    for (const names of Object.values(skillNames)) expect(names.hi && names.mr).toBeTruthy();
  });
  it("names outside companies in the consent text", () => {
    for (const c of Object.values(copy)) {
      expect(c.consentPoints("Google Gemini").join()).toContain("Google Gemini");
      expect(c.consentPoints("").join()).not.toContain("Gemini");
    }
  });
  it("labels every field", () => {
    for (const f of FIELDS) expect(copy.hi.label[f] && copy.mr.question[f]).toBeTruthy();
    expect(show("skills", [{ code: "mason", spoken: "x" }, { code: "other", spoken: "मूर्तिकार" }], "hi")).toBe("राजमिस्त्री, मूर्तिकार");
  });
});

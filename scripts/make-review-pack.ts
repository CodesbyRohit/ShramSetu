// Writes the sheets Dwijesh fills in. Usage: node scripts/make-review-pack.ts
import { readFileSync, writeFileSync } from "node:fs";
import { copy, skillNames } from "../frontend/lib/i18n.ts";

const cell = (v: unknown) => `"${String(v).replaceAll('"', '""')}"`;
const save = (name: string, rows: unknown[][]) =>
  // The byte-order mark makes Excel read Devanagari correctly.
  writeFileSync(new URL(`../docs/review/${name}`, import.meta.url), "\ufeff" + rows.map((r) => r.map(cell).join(",")).join("\r\n") + "\r\n");

function flatten(value: unknown, path = ""): [string, string][] {
  if (typeof value === "string") return [[path, value]];
  if (typeof value === "function") return flatten(value(...["X", "Y"].slice(0, Math.max(1, value.length))), path);
  return Object.entries(value as object).flatMap(([k, v]) => flatten(v, path ? `${path}.${k}` : k));
}

const hi = flatten(copy.hi), mr = new Map(flatten(copy.mr));
const blank = ["", "", ""];
save("copy.csv", [
  ["Where", "Hindi", "Marathi", "OK? (yes/no)", "Better Hindi", "Better Marathi"],
  ...hi.map(([k, text]) => [k, text, mr.get(k), ...blank]),
  ...Object.entries(skillNames).map(([k, n]) => [`trade: ${k}`, n.hi, n.mr, ...blank]),
]);

const clips = readFileSync(new URL("../backend/eval/clips.jsonl", import.meta.url), "utf8").trim().split("\n").map((l) => JSON.parse(l));
save("clips.csv", [
  ["Clip file name", "Language", "What it tests", "Read this aloud, naturally", "Expected trades", "Expected experience (months)", "Expected place",
    "Expected daily wage (rupees)", "Script and labels OK? (yes/no)", "Correction", "Speaker agreed to recording? (yes/no)", "Recorded on (date, phone, quiet/noisy)"],
  ...clips.map((c) => [c.id, c.language, c.tests, c.transcript, c.expected.skills.join(", "), c.expected.experience_months ?? "nothing: should ask",
    c.expected.location, c.expected.daily_wage_paise ? c.expected.daily_wage_paise / 100 : "nothing: should not record", "", "", "", ""]),
]);

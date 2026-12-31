// Writes the sheets Dwijesh fills in. Usage: node scripts/make-review-pack.ts
// Safe to run again: filled cells are kept while the text they judged is unchanged.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { copy, skillNames } from "../frontend/lib/i18n.ts";

const review = (name: string) => new URL(`../docs/review/${name}`, import.meta.url);
const cell = (v: unknown) => `"${String(v ?? "").replaceAll('"', '""')}"`;
const save = (name: string, rows: unknown[][]) =>
  // The byte-order mark makes Excel read Devanagari correctly.
  writeFileSync(review(name), "\ufeff" + rows.map((r) => r.map(cell).join(",")).join("\r\n") + "\r\n");

function read(name: string): Record<string, string>[] {
  if (!existsSync(review(name))) return [];
  const rows: string[][] = [[""]];
  let quoted = false;
  const text = readFileSync(review(name), "utf8").replace(/^\ufeff/, "");
  for (let i = 0; i < text.length; i++) {
    const c = text[i], row = rows[rows.length - 1];
    if (quoted && c === '"' && text[i + 1] === '"') row[row.length - 1] += text[++i];
    else if (c === '"') quoted = !quoted;
    else if (!quoted && c === ",") row.push("");
    else if (!quoted && c === "\n") rows.push([""]);
    else if (quoted || c !== "\r") row[row.length - 1] += c;
  }
  const [head, ...body] = rows.filter((r) => r.some(Boolean));
  return body.map((r) => Object.fromEntries(head.map((h, i) => [h, r[i] ?? ""])));
}

// Every wording a function can produce: both amounts/names present, a yes/no flag each way, and an empty name.
function flatten(value: unknown, path = ""): [string, string][] {
  if (typeof value === "string") return [[path, value]];
  if (typeof value === "function") {
    if (value.length >= 2 && /chosen/.test(String(value))) {
      return [...flatten(value("X", true), `${path} (chosen by hand)`), ...flatten(value("X", false), `${path} (from profile)`)];
    }
    if (path === "consentPoints") {
      return [...flatten(value("X"), `${path} (speech company X)`), ...flatten(value(""), `${path} (no outside company)`)];
    }
    return flatten(value(...["X", "Y"].slice(0, Math.max(1, value.length))), path);
  }
  return Object.entries(value as object).flatMap(([k, v]) => flatten(v, path ? `${path}.${k}` : k));
}

// Read first: what a worker agrees to, and what others are told about them.
const priority = (where: string) =>
  /consent|disclaimer|withdraw|delete|jobs\.(agree|synthetic|sent)|attest|wages\.note/i.test(where) ? "1 consent and sharing"
    : /jobs|wages/.test(where) ? "2 jobs and wages" : "3 other";

const hi = flatten(copy.hi), mr = new Map(flatten(copy.mr));
const rows: [string, string, string][] = [
  ...hi.map(([k, text]): [string, string, string] => [k, text, mr.get(k) ?? ""]),
  ...Object.entries(skillNames).map(([k, n]): [string, string, string] => [`trade: ${k}`, n.hi, n.mr]),
  ["language choice heading", "अपनी भाषा चुनिए", "तुमची भाषा निवडा"],
];
const key = (r: { Where?: string; Hindi?: string; Marathi?: string }) => `${r.Where}|${r.Hindi}|${r.Marathi}`;
const before = new Map(read("copy.csv").map((r) => [key(r), r]));
const filled = (r?: Record<string, string>) => [r?.["OK? (yes/no)"] ?? "", r?.["Better Hindi"] ?? "", r?.["Better Marathi"] ?? ""];
const lost = [...before.values()].filter((r) => filled(r).some(Boolean) && !rows.some(([w, h, m]) => key(r) === `${w}|${h}|${m}`));
if (lost.length) throw new Error(`Filled rows whose text has changed: ${lost.map((r) => r.Where).join(", ")}. Copy them out first.`);

save("copy.csv", [
  ["Priority", "Where", "Hindi", "Marathi", "Status", "OK? (yes/no)", "Better Hindi", "Better Marathi"],
  ...rows
    .map(([where, h, m]) => {
      const done = filled(before.get(`${where}|${h}|${m}`));
      const status = done[0].trim().toLowerCase() === "yes" ? "native-speaker approved" : "review-ready, not approved";
      return [priority(where), where, h, m, status, ...done];
    })
    .sort((a, b) => String(a[0]).localeCompare(String(b[0]))),
]);

// The employer screens exist only in English. Each line is checked against the source, so the sheet cannot drift.
const employerSource = ["../frontend/app/employer/page.tsx", "../frontend/components/EmployerJobs.tsx"]
  .map((f) => readFileSync(new URL(f, import.meta.url), "utf8")).join("\n");
const employer = [
  "Employer (demo)", "Use a different browser or a private window from the worker’s.", "Your employer access code", "Sign in",
  "Signed in as", "(demo, synthetic)", "Code from the worker", "Open record", "The worker’s own statement",
  "Answer only about what you know first-hand. You cannot change the worker’s record.",
  "Confirm: this is correct", "Dispute: this is not correct", "Decline to answer", "this record.", "Sign out",
  "Load my job listings", "My job listings",
  "Demo listings only. You see a reference and matching trades, and only for workers who chose to show interest.",
  "New listing", "Refresh", "No listings yet.", "Interested workers:", "Reference", "no matching trade on their confirmed profile",
  "Edit", "Close", "Trade", "Second trade (optional)", "Area", "Pay per day (rupees)", "Start date", "Number of days", "Save listing", "Cancel",
  "A worker is signed in on this browser. Use a private window, or sign out as the worker first.",
  "That access code was not recognised.", "This worker code is not valid. It may have expired or been withdrawn.",
  "The record has changed since it was shared. Ask the worker for a new code.",
  "This code has already been answered. Ask the worker for a new one.", "Your session ended. Reload the page and sign in again.",
  "Too many wrong codes. Try again later.", "Check the dates, pay and number of days.", "This listing is closed.", "You have too many listings.",
];
const missing = employer.filter((line) => !employerSource.includes(line));
if (missing.length) throw new Error(`Employer lines no longer in the source: ${missing.join(" / ")}`);
const oldEnglish = new Map(read("employer.csv").map((r) => [r.English, r]));
save("employer.csv", [
  ["English", "Clear to an employer? (yes/no)", "Suggested wording"],
  ...employer.map((line) => [line, oldEnglish.get(line)?.["Clear to an employer? (yes/no)"], oldEnglish.get(line)?.["Suggested wording"]]),
]);

const clips = readFileSync(new URL("../backend/eval/clips.jsonl", import.meta.url), "utf8").trim().split("\n").map((l) => JSON.parse(l));
const filledColumns = ["Script and labels OK? (yes/no)", "Correction", "Speaker agreed to recording? (yes/no)", "Recorded on (date, phone, quiet/noisy)"];
const oldClips = new Map(read("clips.csv").map((r) => [`${r["Clip file name"]}|${r["Read this aloud, naturally"]}`, r]));
save("clips.csv", [
  ["Clip file name", "Language", "What it tests", "Read this aloud, naturally", "Expected trades", "Expected experience (months)", "Expected place",
    "Expected daily wage (rupees)", ...filledColumns],
  ...clips.map((c) => [c.id, c.language, c.tests, c.transcript, c.expected.skills.join(", "), c.expected.experience_months ?? "nothing: should ask",
    c.expected.location, c.expected.daily_wage_paise ? c.expected.daily_wage_paise / 100 : "nothing: should not record",
    ...filledColumns.map((h) => oldClips.get(`${c.id}|${c.transcript}`)?.[h])]),
]);

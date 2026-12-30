import { copy, skillNames } from "./i18n";
import type { Field, Lang, Skill, Value } from "./types";

export function rupees(paise: number): string {
  if (paise < 0) return `-${rupees(-paise)}`;
  const whole = Math.floor(paise / 100).toLocaleString("en-IN");
  const rest = paise % 100;
  return rest ? `₹${whole}.${String(rest).padStart(2, "0")}` : `₹${whole}`;
}

export function experience(total: number, lang: Lang): string {
  const years = Math.floor(total / 12);
  const months = total % 12;
  const c = copy[lang];
  const parts = [years && `${years} ${c.years}`, months && `${months} ${c.months}`].filter(Boolean);
  return parts.length ? parts.join(" ") : `0 ${c.months}`;
}

export const skillName = (skill: Skill, lang: Lang) => skillNames[skill.code]?.[lang] ?? skill.spoken;

export function show(field: Field, value: Value, lang: Lang): string {
  if (field === "skills") return (value as Skill[]).map((s) => skillName(s, lang)).join(", ");
  if (field === "experience_months") return experience(value as number, lang);
  if (field === "daily_wage_paise") return rupees(value as number);
  return value as string;
}

/** Rupees typed by a person to integer paise, without floating point. null if not an amount. */
export function toPaise(text: string): number | null {
  const match = /^(\d{1,6})(?:\.(\d{1,2}))?$/.exec(text.replace(/[,\s₹]/g, ""));
  return match ? Number(match[1]) * 100 + Number((match[2] ?? "").padEnd(2, "0")) : null;
}

/** Today in India as YYYY-MM-DD, whatever the phone's own time zone. */
export const todayInIndia = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date());

export const shortDate = (iso: string, lang: Lang) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString(`${lang}-IN`, { day: "numeric", month: "short", timeZone: "UTC" });

export const FIELDS: Field[] = ["name", "skills", "experience_months", "location", "daily_wage_paise"];

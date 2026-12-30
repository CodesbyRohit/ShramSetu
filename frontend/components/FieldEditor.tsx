"use client";

import { useId, useState } from "react";
import { toPaise } from "@/lib/format";
import { copy, skillNames } from "@/lib/i18n";
import type { Field, Lang, Skill, Value } from "@/lib/types";
import { Button } from "./ui";

const box = "min-h-14 w-full rounded-md border-2 border-ink bg-page px-3 text-xl";

type Props = {
  field: Field;
  value: Value | undefined;
  lang: Lang;
  busy: boolean;
  onSave: (value: Value) => void;
  onCancel?: () => void;
  onRemove?: () => void;
};

export function FieldEditor({ field, value, lang, busy, onSave, onCancel, onRemove }: Props) {
  const c = copy[lang];
  const id = useId();
  const [text, setText] = useState(typeof value === "string" ? value : field === "daily_wage_paise" && value ? String((value as number) / 100) : "");
  const [years, setYears] = useState(field === "experience_months" && value !== undefined ? String(Math.floor((value as number) / 12)) : "");
  const [months, setMonths] = useState(field === "experience_months" && value ? String((value as number) % 12) : "");
  const initial = field === "skills" ? ((value as Skill[]) ?? []) : [];
  const [skills, setSkills] = useState<string[]>(initial.filter((s) => s.code !== "other").map((s) => s.code));
  const [other, setOther] = useState(initial.filter((s) => s.code === "other").map((s) => s.spoken).join(", "));

  const result = (): Value | null => {
    if (field === "skills") {
      const extra = other.split(",").map((s) => s.trim()).filter(Boolean).map((spoken) => ({ code: "other", spoken }));
      const all = [...skills.map((code) => ({ code, spoken: "" })), ...extra];
      return all.length ? all : null;
    }
    if (field === "experience_months") {
      if (!/^\d{0,2}$/.test(years) || !/^\d{0,2}$/.test(months) || (!years && !months)) return null;
      return Number(years) * 12 + Number(months);
    }
    if (field === "daily_wage_paise") return toPaise(text) || null;
    return text.trim() || null;
  };
  const ready = result();

  return (
    <form
      className="space-y-4 py-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready !== null) onSave(ready);
      }}
    >
      {field === "skills" && (
        <>
          <fieldset>
            <legend className="sr-only">{c.label.skills}</legend>
            <div className="flex flex-wrap gap-2">
              {Object.entries(skillNames).map(([code, names]) => (
                <label key={code} className="flex min-h-12 cursor-pointer items-center rounded-md border-2 border-ink px-3 font-semibold has-checked:bg-ink has-checked:text-white has-focus-visible:outline-4 has-focus-visible:outline-offset-2">
                  <input
                    type="checkbox" className="sr-only" checked={skills.includes(code)}
                    onChange={(e) => setSkills(e.target.checked ? [...skills, code] : skills.filter((s) => s !== code))}
                  />
                  {names[lang]}
                </label>
              ))}
            </div>
          </fieldset>
          <label htmlFor={id} className="block font-semibold">{c.otherSkill}</label>
          <input id={id} className={box} value={other} maxLength={60} onChange={(e) => setOther(e.target.value)} />
        </>
      )}
      {field === "experience_months" && (
        <div className="flex gap-4">
          {([[c.years, years, setYears, "y"], [c.months, months, setMonths, "m"]] as const).map(([label, v, set, key]) => (
            <label key={key} className="flex-1 font-semibold">
              {label}
              <input inputMode="numeric" className={box} value={v} maxLength={2} onChange={(e) => set(e.target.value.replace(/\D/g, ""))} />
            </label>
          ))}
        </div>
      )}
      {field === "daily_wage_paise" && (
        <label className="block font-semibold">
          {c.label[field]} ({c.rupees})
          <input inputMode="decimal" className={box} value={text} maxLength={9} onChange={(e) => setText(e.target.value)} />
        </label>
      )}
      {(field === "name" || field === "location") && (
        <label className="block font-semibold">
          {c.label[field]}
          <input className={box} value={text} maxLength={80} autoComplete="off" onChange={(e) => setText(e.target.value)} />
        </label>
      )}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" className="bg-ink text-white disabled:border-soft disabled:bg-soft" disabled={busy || ready === null}>{c.save}</Button>
        {onCancel && <Button onClick={onCancel}>{c.cancel}</Button>}
        {onRemove && <Button look="quiet" className="text-margin" onClick={onRemove} disabled={busy}>{c.remove}</Button>}
      </div>
    </form>
  );
}

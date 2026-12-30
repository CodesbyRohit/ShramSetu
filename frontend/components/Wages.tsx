"use client";

import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { api } from "@/lib/api";
import { rupees, shortDate, todayInIndia, toPaise } from "@/lib/format";
import { copy } from "@/lib/i18n";
import type { Lang, Statement } from "@/lib/types";
import { ShareRecord } from "./Attest";
import { Button, inputBox, Row } from "./ui";

type Attempt = (label: string, work: () => Promise<void>) => Promise<boolean>;
type Props = { lang: Lang; usualRate?: number; busy: boolean; attempt: Attempt };

/** The worker's own register. All sums come from the server; nothing is added up here. */
export function Wages({ lang, usualRate, busy, attempt }: Props) {
  const c = copy[lang];
  const w = c.wages;
  const [registers, setRegisters] = useState<Statement[] | null>(null);
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    void attempt(c.loading, async () => setRegisters(await api.agreements()));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, when the screen opens
  }, []);

  if (!registers) {
    return busy ? <p role="status" className="text-xl font-bold">{c.loading}</p>
      : <Button look="main" onClick={() => void attempt(c.loading, async () => setRegisters(await api.agreements()))}>{c.retry}</Button>;
  }
  const put = (s: Statement) => setRegisters((all) => [s, ...(all ?? []).filter((x) => x.id !== s.id)]);

  return (
    <>
      {registers.map((s) => <Register key={s.id} s={s} lang={lang} busy={busy} attempt={attempt} onChange={put} />)}
      {adding || registers.length === 0 ? (
        <NewAgreement lang={lang} usualRate={usualRate} busy={busy} onSave={async (name, rate, start) => {
          if (await attempt(c.loading, async () => put(await api.addAgreement(name, rate, start)))) setAdding(false);
        }} />
      ) : (
        <Button className="w-full" onClick={() => setAdding(true)}>{w.newTitle}</Button>
      )}
      <p>{w.note}</p>
    </>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="block text-lg font-semibold">{label}{children}</label>;
}

const submit = (work: () => void) => (e: FormEvent) => { e.preventDefault(); work(); };

function NewAgreement({ lang, usualRate, busy, onSave }: { lang: Lang; usualRate?: number; busy: boolean; onSave: (name: string, rate: number, start: string) => void }) {
  const w = copy[lang].wages;
  const [name, setName] = useState("");
  const [rate, setRate] = useState(usualRate ? String(usualRate / 100) : "");
  const [start, setStart] = useState(todayInIndia());
  const paise = toPaise(rate);
  return (
    <form className="space-y-4 border-y-2 border-ink py-4" onSubmit={submit(() => paise && onSave(name, paise, start))}>
      <h2 className="text-xl font-bold">{w.newTitle}</h2>
      <Field label={w.employer}><input className={inputBox} maxLength={80} autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} /></Field>
      <Field label={w.rate}><input className={inputBox} inputMode="decimal" maxLength={9} value={rate} onChange={(e) => setRate(e.target.value)} /></Field>
      <Field label={w.start}><input className={inputBox} type="date" required max={todayInIndia()} value={start} onChange={(e) => setStart(e.target.value)} /></Field>
      <Button look="main" type="submit" disabled={busy || !name.trim() || !paise}>{w.saveAgreement}</Button>
    </form>
  );
}

function Register({ s, lang, busy, attempt, onChange }: { s: Statement; lang: Lang; busy: boolean; attempt: Attempt; onChange: (s: Statement) => void }) {
  const c = copy[lang];
  const w = c.wages;
  const [form, setForm] = useState<"day" | "payment" | null>(null);
  const [on, setOn] = useState(todayInIndia());
  const [halves, setHalves] = useState(2);
  const [amount, setAmount] = useState("");
  const paise = toPaise(amount);
  const result = s.status === "settled" ? w.settled : s.status === "due" ? w.due(rupees(s.difference_paise)) : w.ahead(rupees(-s.difference_paise));

  const save = async (work: () => Promise<Statement>) => {
    if (await attempt(c.loading, async () => onChange(await work()))) { setForm(null); setAmount(""); }
  };
  const what = (kind: "work" | "payment", h: number | null) => (kind === "work" ? w.halves[h!] : w.paid);

  return (
    <article aria-labelledby={s.id} className="space-y-4">
      <div className="ledger divide-y divide-rule border-y border-rule">
        <Row icon="daily_wage_paise" tone="py-3">
          <h2 id={s.id} className="text-xl font-bold">{s.employer_name}</h2>
          <p className="text-soft">{w.perDay(rupees(s.daily_rate_paise))}</p>
          <p data-testid="difference" className={`mt-2 text-3xl leading-snug font-bold ${s.status === "due" ? "text-margin" : ""}`}>{result}</p>
          <p className="text-lg">{w.working(rupees(s.earned_paise), rupees(s.paid_paise))}</p>
          {/* keyed on the totals, so a code for an older version is not left on screen */}
          <ShareRecord key={`${s.earned_paise}-${s.paid_paise}-${s.lines.length}`} type="agreement" id={s.id} about={s.employer_name} lang={lang} busy={busy} attempt={attempt} />
        </Row>
        {s.lines.length === 0 && <Row tone="py-3"><p>{w.none}</p></Row>}
        {s.lines.map((line) => (
          <Row key={line.id} icon={line.kind === "work" ? "skills" : "check"} tone="py-2">
            <div data-line={line.kind} className="flex items-baseline justify-between gap-3">
              <p>
                <span className="block text-soft">{shortDate(line.on, lang)}</span>
                <span className="text-lg font-semibold">{what(line.kind, line.halves)}</span>
              </p>
              <p className="text-right tabular-nums">
                <span className="block text-lg font-bold">{line.kind === "work" ? "+" : "−"}{rupees(line.paise)}</span>
                <span className="text-soft">{w.balance(rupees(line.balance))}</span>
              </p>
            </div>
            <Button look="quiet" className="text-base" disabled={busy} aria-label={`${w.strike}: ${shortDate(line.on, lang)}, ${what(line.kind, line.halves)}`}
              onClick={() => void save(() => api.strike(s.id, line.kind, line.id))}>{w.strike}</Button>
          </Row>
        ))}
        {s.struck.map((e) => (
          <Row key={e.id} tone="py-2">
            <p className="text-soft">
              <s>{shortDate(e.on, lang)}, {what(e.kind, e.halves)}{e.paise ? ` ${rupees(e.paise)}` : ""}</s>
              <span className="block">{w.struck}</span>
            </p>
          </Row>
        ))}
      </div>
      {form ? (
        <form className="space-y-4" onSubmit={submit(() => void (form === "day" ? save(() => api.addDay(s.id, on, halves)) : paise && save(() => api.addPayment(s.id, on, paise))))}>
          <Field label={w.date}><input type="date" required max={todayInIndia()} className={inputBox} value={on} onChange={(e) => setOn(e.target.value)} /></Field>
          {form === "day" ? (
            <Field label={w.howMuch}>
              <select className={inputBox} value={halves} onChange={(e) => setHalves(Number(e.target.value))}>
                {[2, 1, 3, 4].map((h) => <option key={h} value={h}>{w.halves[h]}</option>)}
              </select>
            </Field>
          ) : (
            <Field label={w.amount}><input inputMode="decimal" maxLength={9} className={inputBox} value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
          )}
          <Button look="main" type="submit" disabled={busy || (form === "payment" && !paise)}>{form === "day" ? w.saveDay : w.savePayment}</Button>
          <Button className="w-full" onClick={() => setForm(null)}>{c.cancel}</Button>
        </form>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          <Button look="main" onClick={() => setForm("day")}>{w.addDay}</Button>
          <Button className="w-full" onClick={() => setForm("payment")}>{w.addPayment}</Button>
        </div>
      )}
    </article>
  );
}

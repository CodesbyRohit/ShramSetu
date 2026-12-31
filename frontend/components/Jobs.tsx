"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { rupees, shortDate, skillName, toPaise } from "@/lib/format";
import { copy, placeName } from "@/lib/i18n";
import type { Interest, Job, Lang, Match, Search, SearchChoices } from "@/lib/types";
import { Button, inputBox, Row } from "./ui";

type Attempt = (label: string, work: () => Promise<void>) => Promise<boolean>;
type Props = { lang: Lang; busy: boolean; attempt: Attempt };

/** Jobs that share a trade with the worker. The server decides the order and gives the reasons. */
export function Jobs({ lang, busy, attempt }: Props) {
  const c = copy[lang];
  const j = c.jobs;
  const [data, setData] = useState<{ search: Search; mine: Interest[] } | null>(null);
  const [choices, setChoices] = useState<SearchChoices>({});
  const [trade, setTrade] = useState("");
  const [locality, setLocality] = useState("");
  const [pay, setPay] = useState("");
  const paise = toPaise(pay);
  const badPay = pay.trim() !== "" && !paise;

  const load = useCallback(
    (next: SearchChoices) => attempt(c.loading, async () => {
      const [search, mine] = await Promise.all([api.searchJobs(next), api.interests()]);
      setData({ search, mine });
      setChoices(next);
    }),
    [attempt, c.loading],
  );
  useEffect(() => {
    void load({});
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, when the screen opens
  }, []);

  if (!data) {
    return busy ? <p role="status" className="text-xl font-bold">{c.loading}</p>
      : <Button look="main" onClick={() => void load(choices)}>{c.retry}</Button>;
  }
  const { search, mine } = data;
  const trades = search.skills_used.map((code) => skillName({ code, spoken: "" }, lang)).join(", ");
  const act = async (work: () => Promise<unknown>) => {
    await attempt(c.loading, async () => { await work(); });
    // Reload either way: the job may have closed or changed while it was on screen.
    const [fresh, list] = await Promise.all([api.searchJobs(choices), api.interests()]).catch(() => [search, mine] as const);
    setData({ search: fresh, mine: list });
  };
  const express = (job: Job) => act(() => api.expressInterest(job, search.consent_version));
  const withdraw = (job: Job) => act(() => api.withdrawInterest(job.id));
  const shown = new Set(search.results.map((m) => m.job.id));

  return (
    <>
      <p>{j.synthetic}</p>
      <div className="border-y border-rule bg-page px-4 py-3" data-testid="used">
        <p>{search.skills_used.length ? j.yourTrades(trades, search.skill_basis === "chosen") : j.askTrade}</p>
        <p>{search.locality_used ? j.yourPlace(placeName(search.locality_used, lang), search.locality_basis === "chosen") : j.askPlace}</p>
      </div>
      <form className="space-y-3" aria-label={j.filters} onSubmit={(e) => {
        e.preventDefault();
        if (!badPay) void load({ trade: trade || undefined, locality: locality || undefined, min_daily_pay_paise: paise ?? undefined });
      }}>
        <label className="block text-lg font-semibold">{j.trade}
          <select className={inputBox} value={trade} onChange={(e) => setTrade(e.target.value)}>
            <option value="">{j.fromProfile}</option>
            {search.trades.map((code) => <option key={code} value={code}>{skillName({ code, spoken: "" }, lang)}</option>)}
          </select>
        </label>
        <label className="block text-lg font-semibold">{j.place}
          <select className={inputBox} value={locality} onChange={(e) => setLocality(e.target.value)}>
            <option value="">{j.anyPlace}</option>
            {search.localities.map((p) => <option key={p} value={p}>{placeName(p, lang)}</option>)}
          </select>
        </label>
        <label className="block text-lg font-semibold">{j.minPay}
          <input className={inputBox} inputMode="decimal" maxLength={8} value={pay} onChange={(e) => setPay(e.target.value)} />
        </label>
        {badPay && <p role="alert" className="font-semibold text-margin">{c.errors.invalid_value}</p>}
        <Button type="submit" className="w-full" disabled={busy || badPay}>{j.show}</Button>
      </form>

      <section aria-labelledby="results" className="space-y-4">
        <h2 id="results" className="text-xl font-bold">{j.results(search.results.length)}</h2>
        {search.results.length === 0 && <p>{search.skills_used.length ? j.none : j.askTrade}</p>}
        {search.results.map((match) => (
          <JobCard key={match.job.id} match={match} lang={lang} busy={busy} onExpress={express} onWithdraw={withdraw} />
        ))}
      </section>

      {mine.some((i) => !shown.has(i.job.id)) && (
        <section aria-labelledby="mine" className="space-y-3">
          <h2 id="mine" className="text-xl font-bold">{j.mine}</h2>
          {mine.filter((i) => !shown.has(i.job.id)).map((i) => (
            <div key={i.job.id} className="border-2 border-dashed border-soft px-4 py-3">
              <p className="font-bold">{i.job.skills.map((code) => skillName({ code, spoken: "" }, lang)).join(", ")}, {placeName(i.job.locality, lang)}, {j.perDay(rupees(i.job.daily_pay_paise))}</p>
              <Sent interest={i} lang={lang} busy={busy} onWithdraw={() => withdraw(i.job)} />
            </div>
          ))}
        </section>
      )}
    </>
  );
}

function Sent({ interest, lang, busy, onWithdraw }: { interest: Interest; lang: Lang; busy: boolean; onWithdraw: () => void }) {
  const j = copy[lang].jobs;
  return (
    <div role="status" className="space-y-1">
      <p className="font-semibold">{interest.visible_to_employer ? j.sent : interest.job.status === "open" ? j.changed : j.over}</p>
      <p>{j.reference} <strong data-testid="reference" className="tabular-nums">{interest.reference}</strong></p>
      <Button disabled={busy} onClick={onWithdraw}>{j.withdraw}</Button>
    </div>
  );
}

type CardProps = { match: Match; lang: Lang; busy: boolean; onExpress: (job: Job) => Promise<void>; onWithdraw: (job: Job) => Promise<void> };

function JobCard({ match, lang, busy, onExpress, onWithdraw }: CardProps) {
  const c = copy[lang];
  const j = c.jobs;
  const { job, interest } = match;
  const [asking, setAsking] = useState(false);
  const name = (code: string) => skillName({ code, spoken: "" }, lang);
  const title = `${job.skills.map(name).join(", ")}, ${placeName(job.locality, lang)}`;
  const id = `job-${job.id}`;

  return (
    <article aria-labelledby={id} data-job={job.locality} className="ledger border-y border-rule">
      <Row icon="skills" tone="py-3">
        <h3 id={id} className="text-xl font-bold">{title}</h3>
        <p className="text-soft">{job.employer_name}</p>
        <p className="text-3xl font-bold tabular-nums">{j.perDay(rupees(job.daily_pay_paise))}</p>
        <p>{j.dates(shortDate(job.starts_on, lang), job.duration_days)}</p>
        <h4 className="mt-2 font-semibold">{j.why}</h4>
        <ul className="list-disc pl-5">
          <li>{j.tradeMatch(match.matched_skills.map(name).join(", "))}</li>
          <li>{j.placeMatch[match.locality_match](placeName(job.locality, lang))}</li>
          <li>{j.offered(rupees(job.daily_pay_paise))}</li>
        </ul>
        <div className="mt-3">
          {interest?.visible_to_employer ? (
            <Sent interest={interest} lang={lang} busy={busy} onWithdraw={() => void onWithdraw(job)} />
          ) : asking ? (
            <div className="space-y-3 bg-doubt px-3 py-3">
              <p className="font-semibold">{j.consent}</p>
              <Button look="main" disabled={busy} onClick={() => void onExpress(job).then(() => setAsking(false))}>{j.agree}</Button>
              <Button className="w-full" onClick={() => setAsking(false)}>{c.cancel}</Button>
            </div>
          ) : (
            <>
              {interest && <p className="font-semibold">{j.changed}</p>}
              <Button look="main" disabled={busy} aria-label={`${j.interested}: ${title}`} onClick={() => setAsking(true)}>{j.interested}</Button>
              {interest && <Button look="quiet" disabled={busy} onClick={() => void onWithdraw(job)}>{j.withdraw}</Button>}
            </>
          )}
        </div>
      </Row>
    </article>
  );
}

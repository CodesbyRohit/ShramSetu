"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { rupees, show } from "@/lib/format";
import { copy } from "@/lib/i18n";
import type { History, Lang, RecordShare, SharedRecord } from "@/lib/types";
import { Button } from "./ui";

type Attempt = (label: string, work: () => Promise<void>) => Promise<boolean>;
type Base = { lang: Lang; busy: boolean; attempt: Attempt };

/** One record, one code. `about` names the record for screen-reader users. */
export function ShareRecord({ type, id, about, lang, busy, attempt, onShared }: Base & { type: "claim" | "agreement"; id: string; about: string; onShared?: () => void }) {
  const c = copy[lang];
  const a = c.attest;
  const [share, setShare] = useState<RecordShare | null>(null);

  if (!share) {
    return (
      <Button look="quiet" className="text-base" disabled={busy} aria-label={`${a.share}: ${about}`}
        onClick={() => void attempt(c.loading, async () => { setShare(await api.shareRecord(type, id)); onShared?.(); })}>
        {a.share}
      </Button>
    );
  }
  return (
    <div role="status" className="mt-2 border-2 border-ink bg-page px-3 py-2">
      <p className="font-semibold">{a.give}</p>
      <p data-testid="share-code" className="text-2xl font-bold break-all">{share.code}</p>
    </div>
  );
}

function describe(subject: "claim" | "agreement", record: SharedRecord, lang: Lang) {
  if (subject === "claim") return `${copy[lang].label[record.field!]}: ${show(record.field!, record.value!, lang)}`;
  const w = copy[lang].wages;
  return `${record.employer_name}, ${w.perDay(rupees(record.daily_rate_paise!))}. ${w.working(rupees(record.earned_paise!), rupees(record.paid_paise!))}`;
}

/** Who answered what. Shown apart from the worker's own statements. */
export function Attestations({ lang, busy, attempt, version }: Base & { version: number }) {
  const c = copy[lang];
  const a = c.attest;
  const [history, setHistory] = useState<History | null>(null);
  const load = () => attempt(c.loading, async () => setHistory(await api.attestations()));

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- on open and after a new share
  }, [version]);

  return (
    <section aria-labelledby="attested" className="space-y-3 border-2 border-dashed border-soft px-4 py-3">
      <h2 id="attested" className="text-xl font-bold">{c.attested}</h2>
      {history?.attestations.length === 0 && <p>{c.noneAttested}</p>}
      <ul className="space-y-3">
        {history?.attestations.map((x) => (
          <li key={x.id} data-decision={x.decision} className="border-t border-rule pt-2">
            <p className="text-lg font-bold">{x.employer_name}{x.demo_employer ? ` (${a.demo})` : ""}: {a.decision[x.decision]}</p>
            <p>{describe(x.subject_type, x.record, lang)}</p>
            <p className="text-soft">{new Date(x.decided_at).toLocaleString(`${lang}-IN`, { dateStyle: "medium", timeStyle: "short" })}</p>
            {!x.current && <p className="font-semibold text-margin">{a.outdated}</p>}
          </li>
        ))}
      </ul>
      {history && history.shares.length > 0 && (
        <div>
          <h3 className="font-semibold">{a.active}</h3>
          <ul>
            {history.shares.map((s, i) => (
              <li key={s.id} className="border-t border-rule pt-1">
                <p>{s.record ? describe(s.subject_type, s.record, lang) : a.outdated}</p>
                <Button look="quiet" disabled={busy} onClick={() => void attempt(c.loading, async () => { await api.revokeShare(s.id); setHistory(await api.attestations()); })}>
                  {a.stop} {i + 1}
                </Button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <Button disabled={busy} onClick={() => void load()}>{a.refresh}</Button>
    </section>
  );
}

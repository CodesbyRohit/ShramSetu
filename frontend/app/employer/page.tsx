"use client";

import { useState, type FormEvent } from "react";
import { EmployerJobs } from "@/components/EmployerJobs";
import { Alert, Button, inputBox } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { rupees, shortDate, show } from "@/lib/format";
import { copy } from "@/lib/i18n";
import type { Decision, SharedView } from "@/lib/types";

const messages: Record<string, string> = {
  worker_signed_in: "A worker is signed in on this browser. Use a private window, or sign out as the worker first.",
  bad_access_code: "That access code was not recognised.",
  not_found: "This worker code is not valid. It may have expired or been withdrawn.",
  record_changed: "The record has changed since it was shared. Ask the worker for a new code.",
  already_decided: "This code has already been answered. Ask the worker for a new one.",
  not_signed_in: "Your session ended. Reload the page and sign in again.",
  too_many_attempts: "Too many wrong codes. Try again later.",
  invalid_request: "Check the dates, pay and number of days.",
  job_closed: "This listing is closed.",
  too_many: "You have too many listings.",
};
const said: Record<Decision, string> = { confirmed: "confirmed", disputed: "disputed", declined: "declined to answer about" };

export default function EmployerPage() {
  const [employer, setEmployer] = useState<{ name: string; is_demo: boolean } | null>(null);
  const [access, setAccess] = useState("");
  const [code, setCode] = useState("");
  const [view, setView] = useState<SharedView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (e) {
      setError((e instanceof ApiError && messages[e.code]) || "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }
  const submit = (work: () => Promise<void>) => (e: FormEvent) => { e.preventDefault(); void run(work); };
  const record = view?.record;

  return (
    <main lang="en" className="mx-auto max-w-md space-y-5 p-4">
      <h1 className="text-2xl font-bold">Employer (demo)</h1>
      {error && <Alert>{error}</Alert>}
      {!employer ? (
        <form className="space-y-4" onSubmit={submit(async () => setEmployer(await api.employerSignIn(access.trim())))}>
          <p>Use a different browser or a private window from the worker’s.</p>
          <label className="block text-lg font-semibold">Your employer access code
            <input type="password" autoComplete="off" className={inputBox} value={access} onChange={(e) => setAccess(e.target.value)} />
          </label>
          <Button look="main" type="submit" disabled={busy || access.trim().length < 8}>Sign in</Button>
        </form>
      ) : (
        <>
          <p className="font-semibold">Signed in as {employer.name}{employer.is_demo ? " (demo, synthetic)" : ""}</p>
          <form className="space-y-4" onSubmit={submit(async () => { setView(null); setView(await api.viewRecord(code.trim())); })}>
            <label className="block text-lg font-semibold">Code from the worker
              <input autoComplete="off" autoCapitalize="off" spellCheck={false} className={inputBox} value={code}
                onChange={(e) => { setCode(e.target.value); setView(null); }} />
            </label>
            <Button look="main" type="submit" disabled={busy || code.trim().length < 8}>Open record</Button>
          </form>
          {view && record && (
            <section aria-labelledby="shared" className="space-y-3 border-y-2 border-ink py-4">
              <h2 id="shared" className="text-xl font-bold">The worker’s own statement</h2>
              {view.subject_type === "claim" ? (
                <p className="text-xl">{copy.hi.label[record.field!]}: {show(record.field!, record.value!, "hi")}</p>
              ) : (
                <>
                  <p className="text-lg font-semibold">{record.employer_name}, {rupees(record.daily_rate_paise!)} a day, from {shortDate(record.starts_on!, "hi")}</p>
                  <table className="w-full text-left">
                    <thead><tr><th>Date</th><th>Entry</th><th className="text-right">Amount</th></tr></thead>
                    <tbody>
                      {record.lines!.map((l) => (
                        <tr key={l.id} className="border-t border-rule">
                          <td>{shortDate(l.on, "hi")}</td>
                          <td>{l.kind === "work" ? `Work, ${l.halves! / 2} day` : "Paid"}</td>
                          <td className="text-right tabular-nums">{rupees(l.paise)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="font-semibold">Earned {rupees(record.earned_paise!)}, paid {rupees(record.paid_paise!)}, difference {rupees(record.difference_paise!)}</p>
                </>
              )}
              {view.decision ? (
                <p role="status" className="text-lg font-bold">You {said[view.decision]} this record.</p>
              ) : (
                <div className="space-y-3">
                  <p>Answer only about what you know first-hand. You cannot change the worker’s record.</p>
                  <Button look="main" disabled={busy} onClick={() => void run(async () => setView(await api.decide(code.trim(), "confirmed")))}>Confirm: this is correct</Button>
                  <Button className="w-full" disabled={busy} onClick={() => void run(async () => setView(await api.decide(code.trim(), "disputed")))}>Dispute: this is not correct</Button>
                  <Button className="w-full" disabled={busy} onClick={() => void run(async () => setView(await api.decide(code.trim(), "declined")))}>Decline to answer</Button>
                </div>
              )}
            </section>
          )}
          <EmployerJobs run={run} busy={busy} />
          <Button look="quiet" onClick={() => void run(async () => { await api.signOut(); setEmployer(null); setView(null); setAccess(""); setCode(""); })}>Sign out</Button>
        </>
      )}
    </main>
  );
}

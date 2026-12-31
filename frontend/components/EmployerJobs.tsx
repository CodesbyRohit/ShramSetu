"use client";

import { useEffect, useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { rupees, shortDate, skillName, todayInIndia, toPaise } from "@/lib/format";
import type { EmployerJob, EmployerJobs as Listings, JobDraft } from "@/lib/types";
import { Button, inputBox } from "./ui";

const trade = (code: string) => skillName({ code, spoken: "" }, "hi");

/** The signed-in employer's own demo listings. `run` shows errors on the page. */
export function EmployerJobs({ run, busy }: { run: (work: () => Promise<void>) => Promise<void>; busy: boolean }) {
  const [data, setData] = useState<Listings | null>(null);
  const [editing, setEditing] = useState<EmployerJob | "new" | null>(null);
  const load = async () => setData(await api.ownJobs());

  useEffect(() => {
    void run(load);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, after sign-in
  }, []);

  if (!data) return <Button disabled={busy} onClick={() => void run(load)}>Load my job listings</Button>;
  return (
    <section aria-labelledby="listings" className="space-y-3 border-t-2 border-ink pt-4">
      <h2 id="listings" className="text-xl font-bold">My job listings</h2>
      <p>Demo listings only. You see a reference and matching trades, and only for workers who chose to show interest.</p>
      {editing ? (
        <JobForm key={editing === "new" ? "new" : editing.id} job={editing === "new" ? null : editing} data={data} busy={busy}
          onCancel={() => setEditing(null)}
          onSave={(draft) => run(async () => { await api.saveJob(editing === "new" ? null : editing.id, draft); setEditing(null); await load(); })} />
      ) : (
        <div className="flex gap-3">
          <Button onClick={() => setEditing("new")}>New listing</Button>
          <Button disabled={busy} onClick={() => void run(load)}>Refresh</Button>
        </div>
      )}
      {data.jobs.length === 0 && <p>No listings yet.</p>}
      <ul className="space-y-3">
        {data.jobs.map((job) => {
          const title = `${job.skills.map(trade).join(", ")}, ${job.locality}, ${rupees(job.daily_pay_paise)} a day`;
          return (
            <li key={job.id} aria-label={title} className="border-2 border-ink px-3 py-2">
              <p className="text-lg font-bold">{title}</p>
              <p>From {shortDate(job.starts_on, "hi")}, {job.duration_days} days. Status: {job.status}.</p>
              <p className="font-semibold">Interested workers: {job.interests.length}</p>
              <ul>
                {job.interests.map((i) => (
                  <li key={i.reference} data-testid="interest">
                    Reference <strong>{i.reference}</strong>: {i.shared_skills.length ? i.shared_skills.map(trade).join(", ") : "no matching trade on their confirmed profile"}
                  </li>
                ))}
              </ul>
              {job.status !== "closed" && (
                <div className="mt-2 flex gap-3">
                  <Button aria-label={`Edit: ${title}`} onClick={() => setEditing(job)}>Edit</Button>
                  <Button aria-label={`Close: ${title}`} disabled={busy} onClick={() => void run(async () => { await api.closeJob(job.id); await load(); })}>Close</Button>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function JobForm({ job, data, busy, onSave, onCancel }: { job: EmployerJob | null; data: Listings; busy: boolean; onSave: (d: JobDraft) => void; onCancel: () => void }) {
  const [skill, setSkill] = useState(job?.skills[0] ?? "mason");
  const [second, setSecond] = useState(job?.skills[1] ?? "");
  const [locality, setLocality] = useState(job?.locality ?? data.localities[0]);
  const [pay, setPay] = useState(job ? String(job.daily_pay_paise / 100) : "");
  const [start, setStart] = useState(job?.starts_on ?? todayInIndia());
  const [days, setDays] = useState(String(job?.duration_days ?? 5));
  const paise = toPaise(pay);
  const valid = !!paise && paise % 50 === 0 && /^\d+$/.test(days) && Number(days) >= 1 && Number(days) <= 180;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (valid) onSave({ skills: [skill, second, ...(job?.skills.slice(2) ?? [])].filter(Boolean), locality, daily_pay_paise: paise, starts_on: start, duration_days: Number(days) });
  };
  const options = data.trades.map((code) => <option key={code} value={code}>{trade(code)} ({code})</option>);
  return (
    <form className="space-y-3 border-y-2 border-ink py-3" aria-label="Job listing" onSubmit={submit}>
      <label className="block font-semibold">Trade<select className={inputBox} value={skill} onChange={(e) => setSkill(e.target.value)}>{options}</select></label>
      <label className="block font-semibold">Second trade (optional)<select className={inputBox} value={second} onChange={(e) => setSecond(e.target.value)}><option value="">None</option>{options}</select></label>
      <label className="block font-semibold">Area<select className={inputBox} value={locality} onChange={(e) => setLocality(e.target.value)}>{data.localities.map((p) => <option key={p}>{p}</option>)}</select></label>
      <label className="block font-semibold">Pay per day (rupees)<input className={inputBox} inputMode="decimal" value={pay} onChange={(e) => setPay(e.target.value)} /></label>
      <label className="block font-semibold">Start date<input className={inputBox} type="date" required value={start} onChange={(e) => setStart(e.target.value)} /></label>
      <label className="block font-semibold">Number of days<input className={inputBox} inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value)} /></label>
      <Button look="main" type="submit" disabled={busy || !valid}>Save listing</Button>
      <Button className="w-full" onClick={onCancel}>Cancel</Button>
    </form>
  );
}

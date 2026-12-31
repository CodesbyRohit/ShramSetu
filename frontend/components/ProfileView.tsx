"use client";

import { useRef, useState } from "react";
import { show } from "@/lib/format";
import { api } from "@/lib/api";
import { copy } from "@/lib/i18n";
import type { Lang, Profile } from "@/lib/types";
import { Attestations, ShareRecord } from "./Attest";
import { Evidence } from "./Review";
import { Button, Row } from "./ui";

type Props = {
  profile: Profile;
  lang: Lang;
  voiceConsent: boolean;
  hasCode: boolean;
  onWages: () => void;
  onJobs: () => void;
  onSignOut: () => void;
  attempt: (label: string, work: () => Promise<void>) => Promise<boolean>;
  busy: boolean;
  onUpdate: () => void;
  onAllowAgain: () => void;
  onWithdraw: () => void;
  onDelete: () => void;
};

export function ProfileView({ profile, lang, voiceConsent, hasCode, onWages, onJobs, onSignOut, attempt, busy, onUpdate, onAllowAgain, onWithdraw, onDelete }: Props) {
  const c = copy[lang];
  const dialog = useRef<HTMLDialogElement>(null);
  const leave = useRef<HTMLDialogElement>(null);
  const [code, setCode] = useState<string | null>(null);
  const [shares, setShares] = useState(0);
  const safe = hasCode || code !== null;
  const date = new Date(profile.self_reported[0].confirmed_at).toLocaleDateString(`${lang}-IN`, { day: "numeric", month: "long", year: "numeric" });

  return (
    <>
      <section aria-labelledby="self" className="ledger divide-y divide-rule border-y border-rule">
        <Row icon="check" tone="py-3">
          <h2 id="self" className="text-xl font-bold">{c.selfReported}</h2>
          <p className="text-soft">{c.confirmedOn(date)}</p>
        </Row>
        {profile.self_reported.map((claim) => (
          <Row key={claim.id} icon={claim.field} tone="py-3">
            <div data-claim={claim.field}>
              <h3 className="font-semibold text-soft">{c.label[claim.field]}</h3>
              <p className="text-2xl leading-snug font-bold">{show(claim.field, claim.value, lang)}</p>
              <Evidence source={claim.source} c={c} />
              <ShareRecord type="claim" id={claim.id} about={c.label[claim.field]} lang={lang} busy={busy} attempt={attempt} onShared={() => setShares((n) => n + 1)} />
            </div>
          </Row>
        ))}
      </section>
      <Attestations lang={lang} busy={busy} attempt={attempt} version={shares} />
      <p>{c.disclaimer}</p>
      <Button className="w-full" onClick={onWages}>{c.wages.open}</Button>
      <Button className="w-full" onClick={onJobs}>{c.jobs.open}</Button>
      {voiceConsent ? (
        <Button look="main" disabled={busy} onClick={onUpdate}>{c.updateProfile}</Button>
      ) : (
        <div className="space-y-3">
          <p className="text-lg font-semibold">{c.withdrawn}</p>
          <Button look="main" disabled={busy} onClick={onAllowAgain}>{c.allowAgain}</Button>
        </div>
      )}
      <section aria-labelledby="recovery" className="space-y-3 border-t-2 border-ink pt-4">
        <h2 id="recovery" className="text-xl font-bold">{c.recovery.title}</h2>
        {code ? (
          <div role="status">
            <p className="bg-page px-4 py-3 text-3xl font-bold tracking-wide tabular-nums" data-testid="recovery-code">{code.match(/.{4}/g)!.join(" ")}</p>
            <p className="mt-2 font-semibold">{c.recovery.show}</p>
          </div>
        ) : (
          <>
            <p>{hasCode ? c.recovery.has : c.recovery.why}</p>
            <Button disabled={busy} onClick={() => attempt(c.loading, async () => setCode((await api.makeRecoveryCode()).code))}>
              {hasCode ? c.recovery.remake : c.recovery.make}
            </Button>
          </>
        )}
      </section>
      <section aria-labelledby="rights" className="space-y-3 border-t-2 border-ink pt-4">
        <h2 id="rights" className="text-xl font-bold">{c.privacy}</h2>
        {voiceConsent && (
          <div>
            <Button disabled={busy} onClick={onWithdraw}>{c.withdraw}</Button>
            <p className="mt-1 text-soft">{c.withdrawInfo}</p>
          </div>
        )}
        <Button className="block" disabled={busy} onClick={() => (safe ? onSignOut() : leave.current?.showModal())}>{c.recovery.signOut}</Button>
        <Button className="border-margin text-margin" disabled={busy} onClick={() => dialog.current?.showModal()}>{c.deleteAll}</Button>
      </section>
      <dialog ref={leave} aria-labelledby="leave-ask" className="m-auto w-[min(26rem,92vw)] rounded-md p-5 text-ink backdrop:bg-ink/60">
        <p id="leave-ask" className="mb-5 text-xl font-bold">{c.recovery.signOutAsk}</p>
        <div className="space-y-3">
          <Button className="w-full" autoFocus onClick={() => leave.current?.close()}>{c.cancel}</Button>
          <Button look="danger" disabled={busy} onClick={onSignOut}>{c.recovery.signOutYes}</Button>
        </div>
      </dialog>
      <dialog ref={dialog} aria-labelledby="delete-ask" className="m-auto w-[min(26rem,92vw)] rounded-md p-5 text-ink backdrop:bg-ink/60">
        <p id="delete-ask" className="mb-5 text-xl font-bold">{c.deleteAsk}</p>
        <div className="space-y-3">
          <Button className="w-full" autoFocus onClick={() => dialog.current?.close()}>{c.cancel}</Button>
          <Button look="danger" disabled={busy} onClick={onDelete}>{c.deleteYes}</Button>
        </div>
      </dialog>
    </>
  );
}

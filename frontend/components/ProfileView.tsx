"use client";

import { useRef } from "react";
import { show } from "@/lib/format";
import { copy } from "@/lib/i18n";
import type { Lang, Profile } from "@/lib/types";
import { Evidence } from "./Review";
import { Button, Row } from "./ui";

type Props = {
  profile: Profile;
  lang: Lang;
  voiceConsent: boolean;
  busy: boolean;
  onUpdate: () => void;
  onAllowAgain: () => void;
  onWithdraw: () => void;
  onDelete: () => void;
};

export function ProfileView({ profile, lang, voiceConsent, busy, onUpdate, onAllowAgain, onWithdraw, onDelete }: Props) {
  const c = copy[lang];
  const dialog = useRef<HTMLDialogElement>(null);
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
            </div>
          </Row>
        ))}
      </section>
      <section aria-labelledby="attested" className="border-2 border-dashed border-soft px-4 py-3">
        <h2 id="attested" className="text-xl font-bold">{c.attested}</h2>
        <p>{c.noneAttested}</p>
      </section>
      <p>{c.disclaimer}</p>
      {voiceConsent ? (
        <Button look="main" disabled={busy} onClick={onUpdate}>{c.updateProfile}</Button>
      ) : (
        <div className="space-y-3">
          <p className="text-lg font-semibold">{c.withdrawn}</p>
          <Button look="main" disabled={busy} onClick={onAllowAgain}>{c.allowAgain}</Button>
        </div>
      )}
      <section aria-labelledby="rights" className="space-y-3 border-t-2 border-ink pt-4">
        <h2 id="rights" className="text-xl font-bold">{c.privacy}</h2>
        {voiceConsent && (
          <div>
            <Button disabled={busy} onClick={onWithdraw}>{c.withdraw}</Button>
            <p className="mt-1 text-soft">{c.withdrawInfo}</p>
          </div>
        )}
        <Button className="border-margin text-margin" disabled={busy} onClick={() => dialog.current?.showModal()}>{c.deleteAll}</Button>
      </section>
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

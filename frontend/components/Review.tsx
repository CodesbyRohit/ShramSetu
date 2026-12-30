"use client";

import { useState } from "react";
import { FIELDS, show } from "@/lib/format";
import { copy, type Copy } from "@/lib/i18n";
import type { Draft, DraftField, Field, Lang, Source, Value } from "@/lib/types";
import { FieldEditor } from "./FieldEditor";
import { Button, Row } from "./ui";

/** Where a value came from, in the worker's own words. */
export function Evidence({ source, c }: { source: Source; c: Copy }) {
  if (source.kind === "manual") return <p className="text-soft">{c.youFilled}</p>;
  const lead = source.simulated ? c.sampleWords : source.kind === "voice" ? c.youSaid : c.youTyped;
  return <p className="text-soft">{lead}: “{source.evidence}”</p>;
}

type Props = {
  draft: Draft;
  lang: Lang;
  busy: boolean;
  onSettle: (field: Field, action: "accept" | "edit" | "remove", value?: Value) => Promise<boolean>;
  onConfirm: () => void;
  onStartOver: () => void;
};

export function Review({ draft, lang, busy, onSettle, onConfirm, onStartOver }: Props) {
  const c = copy[lang];
  const [editing, setEditing] = useState<Field | null>(null);
  const rows = new Map<Field, DraftField>(draft.fields.map((f) => [f.field, f]));
  const unsure = draft.fields.some((f) => f.state === "uncertain");
  const optional = (field: Field) => field === "name" || field === "daily_wage_paise";

  const settle = async (...args: Parameters<Props["onSettle"]>) => {
    if (await onSettle(...args)) setEditing(null);
  };

  return (
    <>
      <div className="ledger divide-y divide-rule border-y border-rule">
        {FIELDS.map((field) => {
          const row = rows.get(field);
          const doubt = row?.state === "uncertain";
          return (
            <Row key={field} icon={doubt ? "question" : field} tone={`py-3 ${doubt ? "bg-doubt/70" : ""}`}>
              <div data-field={field}>
                <h2 className="font-semibold text-soft">{c.label[field]}</h2>
                {editing === field ? (
                  <FieldEditor
                    field={field} value={row?.value} lang={lang} busy={busy}
                    onSave={(value) => settle(field, "edit", value)} onCancel={() => setEditing(null)}
                    onRemove={row && optional(field) ? () => settle(field, "remove") : undefined}
                  />
                ) : row ? (
                  <>
                    <p className="text-2xl leading-snug font-bold">{show(field, row.value, lang)}</p>
                    <Evidence source={row.source} c={c} />
                    {doubt && <p className="font-bold">{c.checkThis}</p>}
                    <div className="mt-1 flex flex-wrap gap-3">
                      {doubt && <Button disabled={busy} onClick={() => settle(field, "accept")}>{c.isRight}</Button>}
                      <Button look="quiet" aria-label={`${c.label[field]}: ${c.change}`} onClick={() => setEditing(field)}>{c.change}</Button>
                    </div>
                  </>
                ) : (
                  <Button look="quiet" aria-label={`${c.label[field]}: ${c.add}`} onClick={() => setEditing(field)}>{c.add}</Button>
                )}
              </div>
            </Row>
          );
        })}
      </div>
      {unsure && <p className="text-lg font-semibold">{c.confirmBlocked}</p>}
      <Button look="main" disabled={busy || unsure || editing !== null} onClick={onConfirm}>{c.confirmAll}</Button>
      <Button look="quiet" disabled={busy} onClick={onStartOver}>{c.startOver}</Button>
    </>
  );
}

"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { api, ApiError } from "@/lib/api";
import { show } from "@/lib/format";
import { copy } from "@/lib/i18n";
import { useReadAloud } from "@/lib/speech";
import type { Config, Draft, Field, Lang, Me, Note, Value } from "@/lib/types";
import { FieldEditor } from "./FieldEditor";
import { Jobs } from "./Jobs";
import { ProfileView } from "./ProfileView";
import { Review } from "./Review";
import { Speak } from "./Speak";
import { Alert, Button, Icon, inputBox, Row } from "./ui";
import { Wages } from "./Wages";

export function WorkerApp() {
  const [config, setConfig] = useState<Config | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [chosen, setChosen] = useState<Lang | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [deleted, setDeleted] = useState<Lang | null>(null);
  const [asking, setAsking] = useState(false); // showing consent again to an existing worker

  const [recovering, setRecovering] = useState(false);
  const [wages, setWages] = useState(false);
  const [jobs, setJobs] = useState(false);

  const load = useCallback(async () => {
    try {
      const [nextConfig, nextMe] = await Promise.all([
        api.config(),
        api.me().catch((e: ApiError) => {
          // An employer signed in on this browser is not a worker: start afresh.
          if (e.code === "not_signed_in" || e.code === "wrong_role") return null;
          throw e;
        }),
      ]);
      setConfig(nextConfig);
      setMe(nextMe);
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError && e.code === "network" ? "network" : "server");
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- first load from the server
    void load();
  }, [load]);

  const lang: Lang = me?.language ?? chosen ?? deleted ?? "hi";
  const c = copy[lang];
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  /** Run one request at a time; turn any failure into words the worker can act on. */
  const attempt = async (label: string, work: () => Promise<void>): Promise<boolean> => {
    setBusy(label);
    setError(null);
    try {
      await work();
      return true;
    } catch (e) {
      const code = e instanceof ApiError ? e.code : "server";
      if (["not_signed_in", "wrong_role", "consent_required", "consent_outdated", "not_found", "draft_closed", "draft_changed", "conflict"].includes(code)) await load();
      setError(code);
      return false;
    } finally {
      setBusy(null);
    }
  };

  if (!config) {
    return (
      <Page lang={lang} title={error ? "ShramSetu" : c.loading}>
        {error && <Alert>{c.errors[error]}</Alert>}
        {error && <Button look="main" onClick={() => void load()}>{c.retry}</Button>}
      </Page>
    );
  }

  const problem = error && <Alert>{c.errors[error] ?? c.errors.server}</Alert>;

  if (!me && !chosen) {
    return (
      <Page lang={lang} title="अपनी भाषा चुनिए / तुमची भाषा निवडा" config={config}>
        {problem}
        {deleted && <p role="status" className="text-lg font-bold">{copy[deleted].deleted}</p>}
        {(["hi", "mr"] as const).map((l) => (
          <button key={l} type="button" lang={l} onClick={() => { setChosen(l); setDeleted(null); }}
            className="flex min-h-32 w-full flex-col items-start justify-center rounded-md border-2 border-ink bg-page px-6 text-left">
            <span className="text-4xl leading-snug font-bold">{l === "hi" ? "हिन्दी" : "मराठी"}</span>
            <span className="text-xl">{copy[l].hello}</span>
          </button>
        ))}
      </Page>
    );
  }

  if (!me && recovering) {
    return (
      <Page lang={lang} title={c.recovery.enter} config={config}>
        {problem}
        <RecoverForm lang={lang} busy={!!busy} onSend={(code) => attempt(c.loading, async () => { setMe(await api.recover(code)); setRecovering(false); })} />
        <Button className="w-full" onClick={() => { setRecovering(false); setError(null); }}>{c.disagree}</Button>
      </Page>
    );
  }

  if (!me || asking || (!me.voice_consent && !me.profile)) {
    const points = c.consentPoints(config.recipients.join(", "));
    const agree = () =>
      attempt(c.loading, async () => {
        setMe(me ? await api.consentAgain(config) : await api.start(lang, config));
        setAsking(false);
      });
    return (
      <Page lang={lang} title={c.consentTitle} read={points.join(" ")} config={config}>
        <div className="ledger divide-y divide-rule border-y border-rule">
          {points.map((point) => <Row key={point} icon="check" tone="py-3"><p className="text-lg">{point}</p></Row>)}
        </div>
        {problem}
        <Button look="main" disabled={!!busy} onClick={agree}>{c.agree}</Button>
        {(!me || me.profile) && (
          <Button className="w-full" onClick={() => { setChosen(null); setAsking(false); setError(null); }}>{c.disagree}</Button>
        )}
        {!me && <Button look="quiet" onClick={() => { setRecovering(true); setError(null); }}>{c.recovery.have}</Button>}
      </Page>
    );
  }

  const setDraft = (draft: Draft | null) => setMe((m) => m && { ...m, draft });
  const newDraft = () => attempt(c.loading, async () => setDraft(await api.newDraft()));

  if (me.profile && !me.draft && wages) {
    const rate = me.profile.self_reported.find((f) => f.field === "daily_wage_paise")?.value as number | undefined;
    return (
      <Page lang={lang} title={c.wages.title} read={c.wages.intro} config={config}>
        {problem}
        <Wages lang={lang} usualRate={rate} busy={!!busy} attempt={attempt} />
        <Button className="w-full" onClick={() => { setWages(false); setError(null); }}>{c.wages.back}</Button>
      </Page>
    );
  }

  if (me.profile && !me.draft && jobs) {
    return (
      <Page lang={lang} title={c.jobs.title} read={c.jobs.intro} config={config}>
        {problem}
        <Jobs lang={lang} busy={!!busy} attempt={attempt} />
        <Button className="w-full" onClick={() => { setJobs(false); setError(null); }}>{c.jobs.back}</Button>
      </Page>
    );
  }

  if (me.profile && !me.draft) {
    const facts = me.profile.self_reported.map((f) => `${c.label[f.field]}: ${show(f.field, f.value, lang)}.`).join(" ");
    return (
      <Page lang={lang} title={c.profileTitle} read={`${facts} ${c.disclaimer}`} config={config}>
        {problem}
        <ProfileView
          profile={me.profile} lang={lang} voiceConsent={me.voice_consent} busy={!!busy}
          hasCode={me.has_recovery_code} onWages={() => { setWages(true); setError(null); }}
          onJobs={() => { setJobs(true); setError(null); }} attempt={attempt}
          onSignOut={() => attempt(c.loading, async () => { await api.signOut(); setMe(null); setChosen(null); })}
          onUpdate={newDraft} onAllowAgain={() => setAsking(true)}
          onWithdraw={() => attempt(c.loading, async () => { await api.withdrawVoice(); await load(); })}
          onDelete={() => attempt(c.loading, async () => { await api.deleteEverything(); setMe(null); setChosen(null); setDeleted(lang); })}
        />
      </Page>
    );
  }

  return <DraftFlow {...{ config, me, lang, busy, problem, attempt, setDraft, newDraft, setMe }} />;
}

type FlowProps = {
  config: Config;
  me: Me;
  lang: Lang;
  busy: string | null;
  problem: ReactNode;
  attempt: (label: string, work: () => Promise<void>) => Promise<boolean>;
  setDraft: (draft: Draft | null) => void;
  setMe: (update: (me: Me | null) => Me | null) => void;
  newDraft: () => Promise<boolean>;
};

const SCENARIO_KEY = "shramsetu-demo-scenario";

function DraftFlow({ config, me, lang, busy, problem, attempt, setDraft, setMe, newDraft }: FlowProps) {
  const c = copy[lang];
  const draft = me.draft;
  const scenarios = config.scenarios.filter((s) => s.language === lang);
  const [scenario, setScenario] = useState<string | null>(() => {
    let saved: string | null = null;
    try { saved = sessionStorage.getItem(SCENARIO_KEY); } catch { /* storage may be blocked */ }
    return scenarios.find((s) => s.id === saved)?.id ?? scenarios[0]?.id ?? null;
  });
  const [typing, setTyping] = useState(false);
  const [confused, setConfused] = useState(false);

  const pending = draft?.notes.find((n) => !n.extracted) ?? null;
  const question = draft?.next_question ?? null;

  const understand = async (draftId: string, note: Note) => {
    setConfused(false);
    await attempt(c.understanding, async () => {
      const result = await api.extract(draftId, note.id);
      setDraft(result.draft);
      setConfused(!result.understood);
      setTyping(false);
    });
  };

  const deliver = async (send: (draftId: string) => Promise<Note>) => {
    let target = draft;
    let note: Note | null = null;
    const sent = await attempt(c.sending, async () => {
      target ??= await api.newDraft();
      note = await send(target.id);
    });
    if (!sent || !target || !note) return;
    const saved: Note = note;
    // Show the words straight away; working out the facts is a separate, retryable step.
    setDraft({ ...target, notes: [...target.notes, saved] });
    await understand(target.id, saved);
  };

  const settle = (field: Field, action: "accept" | "edit" | "remove", value?: Value) =>
    attempt(c.loading, async () => setDraft(await api.settle(draft!.id, field, action, value)));

  if (draft && pending) {
    return (
      <Page lang={lang} title={busy ?? c.youSaid} config={config}>
        <blockquote className="border-y border-rule bg-page px-5 py-4 text-xl">
          {pending.simulated && <span className="block font-bold">{c.sampleWords}</span>}
          {pending.transcript}
        </blockquote>
        {problem}
        {!busy && <Button look="main" onClick={() => understand(draft.id, pending)}>{c.retry}</Button>}
        {!busy && <Button className="w-full" onClick={newDraft}>{c.startOver}</Button>}
      </Page>
    );
  }

  if (draft && draft.notes.length > 0 && !question) {
    const facts = draft.fields.map((f) => `${c.label[f.field]}: ${show(f.field, f.value, lang)}.`).join(" ");
    return (
      <Page lang={lang} title={c.reviewTitle} read={`${facts} ${c.reviewTitle}`} auto config={config}>
        {problem}
        <Review
          draft={draft} lang={lang} busy={!!busy} onSettle={settle} onStartOver={newDraft}
          onConfirm={() => attempt(c.loading, async () => {
            const profile = await api.confirm(draft.id, draft.version);
            setMe((m) => m && { ...m, draft: null, profile });
          })}
        />
      </Page>
    );
  }

  const heard = question ? draft?.fields.find((f) => f.field === question) : undefined;
  const title = question ? c.question[question] : c.introAsk;
  return (
    <Page
      key={question ?? "intro"} lang={lang} title={title} auto config={config}
      read={question ? title : `${title}. ${c.introHints.join(", ")}.`}
      demo={
        scenarios.length > 0 && (
          <label className="mt-2 block font-semibold">
            {c.demoPick}
            <select
              className="mt-1 min-h-12 w-full rounded-md border-2 border-ink bg-page px-2" value={scenario ?? ""}
              onChange={(e) => {
                setScenario(e.target.value);
                try { sessionStorage.setItem(SCENARIO_KEY, e.target.value); } catch { /* storage may be blocked */ }
              }}
            >
              {scenarios.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
            </select>
          </label>
        )
      }
    >
      {(stopReading) => (
        <>
          {heard && (
            <div className="space-y-3 bg-doubt px-4 py-3">
              <p className="text-xl font-semibold">{c.unclearHeard(show(heard.field, heard.value, lang))}</p>
              {!busy && <Button onClick={() => void settle(heard.field, "accept")}>{c.isRight}</Button>}
            </div>
          )}
          {!question && <p className="text-lg">{c.introHints.join(", ")}</p>}
          {confused && !problem && <Alert>{c.notUnderstood}</Alert>}
          {problem}
          {typing && question ? (
            <FieldEditor field={question} value={heard?.value} lang={lang} busy={!!busy} onSave={(value) => void settle(question, "edit", value)} />
          ) : typing ? (
            <TypeIntro lang={lang} demo={config.extraction.provider === "offline_rules"} busy={!!busy} onSend={(text) => deliver((id) => api.sendText(id, text, null))} />
          ) : (
            <Speak
              lang={lang} maxSeconds={config.asr.max_seconds} busy={busy} onStart={stopReading}
              onSend={(blob) => deliver((id) => api.sendVoice(id, blob, question, config.asr.simulated ? scenario : null))}
            />
          )}
          {!busy && <Button look="quiet" className="mx-auto block" onClick={() => setTyping(!typing)}>{typing ? c.speakInstead : c.typeInstead}</Button>}
        </>
      )}
    </Page>
  );
}

function TypeIntro({ lang, demo, busy, onSend }: { lang: Lang; demo: boolean; busy: boolean; onSend: (text: string) => void }) {
  const c = copy[lang];
  const [text, setText] = useState("");
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (text.trim()) onSend(text); }}>
      <label className="block text-lg font-semibold">
        {c.typeLabel}
        <textarea rows={5} maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} className="mt-1 w-full rounded-md border-2 border-ink bg-page p-3 text-xl" />
      </label>
      {demo && <p>{c.demoTyped}</p>}
      <Button look="main" type="submit" disabled={busy || !text.trim()}>{c.send}</Button>
    </form>
  );
}

function RecoverForm({ lang, busy, onSend }: { lang: Lang; busy: boolean; onSend: (code: string) => void }) {
  const c = copy[lang];
  const [code, setCode] = useState("");
  const digits = code.replace(/[^\d०-९]/g, "");
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (digits.length === 16) onSend(digits); }}>
      <label className="block text-lg font-semibold">
        {c.recovery.enter}
        <input inputMode="numeric" autoComplete="off" maxLength={24} className={inputBox} value={code} onChange={(e) => setCode(e.target.value)} />
      </label>
      <Button look="main" type="submit" disabled={busy || digits.length !== 16}>{c.recovery.openIt}</Button>
    </form>
  );
}

type PageProps = {
  lang: Lang;
  title: string;
  read?: string; // what "listen" says after the title
  auto?: boolean; // read out as soon as the screen appears
  config?: Config;
  demo?: ReactNode;
  children: ReactNode | ((stopReading: () => void) => ReactNode);
};

function Page({ lang, title, read, auto, config, demo, children }: PageProps) {
  const c = copy[lang];
  const { available, speaking, read: say, stop } = useReadAloud(lang);
  const heading = useRef<HTMLHeadingElement>(null);
  const spoken = useRef(false);

  useEffect(() => {
    heading.current?.focus(); // screen readers announce each new step
  }, [title]);
  useEffect(() => {
    if (!auto || !read || !available || spoken.current) return;
    spoken.current = true;
    say(read);
  }, [auto, read, available, say]);

  return (
    <>
      {config?.asr.simulated && (
        <aside aria-label="Demo mode" className="bg-ink px-4 py-3 text-white">
          <div className="mx-auto max-w-xl">
            <p className="font-semibold">{c.demoStrip}</p>
            <p lang="en" className="text-base">Demo mode: speech recognition is simulated with synthetic samples.</p>
            {demo && <div className="[&_select]:text-ink">{demo}</div>}
          </div>
        </aside>
      )}
      <main className="mx-auto max-w-xl space-y-6 px-4 py-6">
        <div className="space-y-3">
          <h1 ref={heading} tabIndex={-1} className="text-3xl leading-snug font-bold">{title}</h1>
          {read && (available
            ? <Button className="inline-flex items-center gap-2" onClick={() => (speaking ? stop() : say(read))}><Icon name="speaker" />{speaking ? c.stopListening : c.listen}</Button>
            : <p className="text-soft">{c.noVoice}</p>)}
        </div>
        {typeof children === "function" ? children(stop) : children}
      </main>
    </>
  );
}

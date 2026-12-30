"use client";

import { useEffect, useRef, useState } from "react";
import { copy } from "@/lib/i18n";
import { useRecorder } from "@/lib/recorder";
import type { Lang } from "@/lib/types";
import { Alert, Button, Icon } from "./ui";

type Props = {
  lang: Lang;
  maxSeconds: number;
  busy: string | null; // what is happening now, in the worker's language
  onStart: () => void;
  onSend: (blob: Blob) => void;
};

/** The big button. States: ready, recording, listen back and send. */
export function Speak({ lang, maxSeconds, busy, onStart, onSend }: Props) {
  const c = copy[lang];
  const { state, start, stop } = useRecorder(maxSeconds);
  const sendRef = useRef<HTMLButtonElement>(null);
  const [touched, setTouched] = useState(false);

  useEffect(() => {
    if (state.step === "recorded") sendRef.current?.focus();
  }, [state.step]);

  const begin = () => {
    setTouched(true);
    onStart();
    void start();
  };

  if (busy) return <p role="status" className="py-10 text-center text-2xl font-bold">{busy}</p>;

  if (state.step === "recorded") {
    return (
      <div className="space-y-4">
        <p className="text-lg font-semibold">{c.recorded}</p>
        <audio controls src={state.url} className="w-full" aria-label={c.recorded} />
        <button ref={sendRef} type="button" onClick={() => onSend(state.blob)} className="min-h-16 w-full rounded-md bg-ink px-5 text-xl font-bold text-white">
          {c.send}
        </button>
        <Button className="w-full" onClick={begin}>{c.again}</Button>
      </div>
    );
  }

  const recording = state.step === "recording";
  return (
    <div className="space-y-4">
      {state.step === "idle" && state.problem && touched && <Alert>{c.errors[state.problem]}</Alert>}
      <button
        type="button"
        onClick={recording ? stop : begin}
        disabled={state.step === "starting"}
        aria-pressed={recording}
        className={`mx-auto flex size-52 flex-col items-center justify-center gap-2 rounded-full px-6 text-xl leading-snug font-bold ${recording ? "bg-margin text-white" : "bg-haldi text-ink"}`}
        style={recording ? { boxShadow: `0 0 0 ${6 + Math.min(state.level, 1) * 26}px color-mix(in srgb, var(--color-margin) 28%, transparent)` } : undefined}
      >
        {recording ? <span aria-hidden="true" className="size-12 rounded-sm bg-white" /> : <Icon name="mic" size={64} />}
        {recording ? c.tapToStop : state.step === "starting" ? c.starting : c.tapToSpeak}
      </button>
      <p role="status" className="min-h-8 text-center text-lg font-semibold">{recording ? c.recording : ""}</p>
      {recording && <p className="text-center text-lg">{c.secondsLeft(state.secondsLeft)}</p>}
    </div>
  );
}

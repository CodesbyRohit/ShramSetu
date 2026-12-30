"use client";

import { useCallback, useEffect, useState } from "react";
import type { Lang } from "./types";

/** Read aloud with the phone's own voices. A Hindi voice reads Marathi if no Marathi voice exists. */
export function useReadAloud(lang: Lang) {
  const [voice, setVoice] = useState<SpeechSynthesisVoice | null>(null);
  const [speaking, setSpeaking] = useState(false);

  useEffect(() => {
    const synth = window.speechSynthesis;
    if (!synth) return;
    const pick = () => {
      const voices = synth.getVoices();
      const find = (l: string) => voices.find((v) => v.lang.toLowerCase().replace("_", "-").startsWith(l));
      setVoice(find(lang) ?? find("hi") ?? null);
    };
    pick();
    synth.addEventListener?.("voiceschanged", pick);
    return () => {
      synth.removeEventListener?.("voiceschanged", pick);
      synth.cancel();
    };
  }, [lang]);

  const stop = useCallback(() => {
    window.speechSynthesis?.cancel();
    setSpeaking(false);
  }, []);

  const read = useCallback(
    (text: string) => {
      if (!voice) return;
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.voice = voice;
      utterance.lang = voice.lang;
      utterance.rate = 0.9;
      utterance.onend = utterance.onerror = () => setSpeaking(false);
      setSpeaking(true);
      window.speechSynthesis.speak(utterance);
    },
    [voice],
  );

  return { available: voice !== null, speaking, read, stop };
}

"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export type RecorderState =
  | { step: "idle"; problem: "mic_denied" | "mic_missing" | "silent" | null }
  | { step: "starting" }
  | { step: "recording"; secondsLeft: number; level: number }
  | { step: "recorded"; blob: Blob; url: string };

const FORMATS = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];
const SILENCE = 0.01; // peak amplitude, 0 to 1

/** Records in the browser. Nothing leaves the phone until the worker presses send. */
export function useRecorder(maxSeconds: number) {
  const [state, setState] = useState<RecorderState>({ step: "idle", problem: null });
  const stopRef = useRef<() => void>(() => {});
  const aliveRef = useRef(true);
  const urlRef = useRef<string | null>(null);

  const release = () => {
    if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    urlRef.current = null;
  };

  useEffect(() => {
    aliveRef.current = true;
    return () => {
      aliveRef.current = false;
      stopRef.current();
      release();
    };
  }, []);

  const start = useCallback(async () => {
    release();
    setState({ step: "starting" });
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setState({ step: "idle", problem: "mic_missing" }); // also happens on plain http, except localhost
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, noiseSuppression: true, echoCancellation: true, autoGainControl: true },
      });
    } catch (error) {
      const denied = error instanceof DOMException && error.name === "NotAllowedError";
      if (aliveRef.current) setState({ step: "idle", problem: denied ? "mic_denied" : "mic_missing" });
      return;
    }
    if (!aliveRef.current) return stream.getTracks().forEach((t) => t.stop());

    const mimeType = FORMATS.find((f) => MediaRecorder.isTypeSupported(f));
    // 24 kbit/s keeps a one-minute note near 180 KB for slow connections.
    const recorder = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 24_000 });
    const chunks: Blob[] = [];
    recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);

    let peak: number | null = null; // stays null if the phone cannot measure level
    let level = 0;
    const context = new AudioContext();
    const analyser = context.createAnalyser();
    context.createMediaStreamSource(stream).connect(analyser);
    const samples = new Float32Array(analyser.fftSize);

    const began = performance.now();
    const timer = setInterval(() => {
      if (context.state === "running") {
        analyser.getFloatTimeDomainData(samples);
        level = samples.reduce((max, s) => Math.max(max, Math.abs(s)), 0);
        peak = Math.max(peak ?? 0, level);
      }
      const left = maxSeconds - (performance.now() - began) / 1000;
      if (left <= 0) return stopRef.current();
      if (aliveRef.current) setState({ step: "recording", secondsLeft: Math.ceil(left), level });
    }, 120);

    recorder.onstop = () => {
      clearInterval(timer);
      stream.getTracks().forEach((t) => t.stop());
      void context.close();
      if (!aliveRef.current) return;
      if (peak !== null && peak < SILENCE) return setState({ step: "idle", problem: "silent" });
      const blob = new Blob(chunks, { type: recorder.mimeType });
      const url = URL.createObjectURL(blob);
      urlRef.current = url;
      setState({ step: "recorded", blob, url });
    };
    stopRef.current = () => {
      if (recorder.state !== "inactive") recorder.stop();
    };
    recorder.start();
    setState({ step: "recording", secondsLeft: maxSeconds, level: 0 });
  }, [maxSeconds]);

  const stop = useCallback(() => stopRef.current(), []);
  return { state, start, stop };
}

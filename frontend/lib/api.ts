import type { Config, Draft, Field, Lang, Me, Note, Profile, Value } from "./types";

export class ApiError extends Error {
  constructor(public code: string) {
    super(code);
  }
}

async function call<T>(method: string, path: string, body?: unknown, timeoutMs = 20_000): Promise<T> {
  let response: Response;
  const form = body instanceof FormData;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      body: form ? body : body === undefined ? undefined : JSON.stringify(body),
      headers: form || body === undefined ? undefined : { "content-type": "application/json" },
      signal: AbortSignal.timeout(timeoutMs),
      cache: "no-store",
    });
  } catch {
    throw new ApiError("network");
  }
  if (response.status === 204) return undefined as T;
  const json = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(json?.error?.code ?? "server");
  if (json === null) throw new ApiError("server");
  return json as T;
}

const consent = (config: Config) => ({
  text_version: config.consent_text_version,
  recipients: config.recipients,
  voice_processing: true,
  profile_storage: true,
});

export const api = {
  config: () => call<Config>("GET", "/config"),
  me: () => call<Me>("GET", "/worker/me"),
  start: (language: Lang, config: Config) => call<Me>("POST", "/auth/worker", { language, consent: consent(config) }),
  consentAgain: (config: Config) => call<Me>("POST", "/worker/consents/voice", consent(config)),
  withdrawVoice: () => call<void>("DELETE", "/worker/consents/voice"),
  deleteEverything: () => call<void>("DELETE", "/worker/me"),
  newDraft: () => call<Draft>("POST", "/worker/drafts"),
  sendVoice: (draftId: string, audio: Blob, target: Field | null, scenario: string | null) => {
    const form = new FormData();
    form.set("audio", audio, "note");
    if (target) form.set("target_field", target);
    if (scenario) form.set("scenario", scenario);
    return call<Note>("POST", `/worker/drafts/${draftId}/voice-notes`, form, 60_000);
  },
  sendText: (draftId: string, text: string, target: Field | null) =>
    call<Note>("POST", `/worker/drafts/${draftId}/text-notes`, { text, target_field: target }),
  extract: (draftId: string, noteId: string) =>
    call<{ understood: boolean; draft: Draft }>("POST", `/worker/drafts/${draftId}/notes/${noteId}/extract`, undefined, 60_000),
  settle: (draftId: string, field: Field, action: "accept" | "edit" | "remove", value?: Value) =>
    call<Draft>("PATCH", `/worker/drafts/${draftId}/fields/${field}`, { action, value: value ?? null }),
  confirm: (draftId: string, version: number) =>
    call<Profile>("POST", `/worker/drafts/${draftId}/confirm`, { version }),
};

import type { Config, Decision, Draft, EmployerJobs, Field, History, Interest, Job, JobDraft, Lang, Me, Note, Profile, RecordShare, Search, SearchChoices, SharedView, Statement, Value } from "./types";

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
  recover: (code: string) => call<Me>("POST", "/auth/worker/recover", { code }),
  makeRecoveryCode: () => call<{ code: string }>("POST", "/worker/recovery-code"),
  signOut: () => call<void>("POST", "/auth/sign-out"),
  agreements: () => call<Statement[]>("GET", "/worker/agreements"),
  addAgreement: (employer_name: string, daily_rate_paise: number, starts_on: string) =>
    call<Statement>("POST", "/worker/agreements", { employer_name, daily_rate_paise, starts_on }),
  addDay: (id: string, worked_on: string, halves: number) =>
    call<Statement>("POST", `/worker/agreements/${id}/days`, { worked_on, halves }),
  addPayment: (id: string, paid_on: string, amount_paise: number) =>
    call<Statement>("POST", `/worker/agreements/${id}/payments`, { paid_on, amount_paise }),
  strike: (id: string, kind: "work" | "payment", entry: string) =>
    call<Statement>("POST", `/worker/agreements/${id}/${kind === "work" ? "days" : "payments"}/${entry}/strike`),
  shareRecord: (subject_type: "claim" | "agreement", subject_id: string) =>
    call<RecordShare>("POST", "/worker/record-shares", { subject_type, subject_id }),
  attestations: () => call<History>("GET", "/worker/attestations"),
  revokeShare: (id: string) => call<void>("DELETE", `/worker/shares/${id}`),
  employerSignIn: (access_code: string) => call<{ name: string; is_demo: boolean }>("POST", "/auth/employer", { access_code }),
  viewRecord: (code: string) => call<SharedView>("POST", "/employer/record", { code }),
  decide: (code: string, decision: Decision) => call<SharedView>("POST", "/employer/record/decision", { code, decision }),
  searchJobs: (choices: SearchChoices) => call<Search>("POST", "/worker/jobs/search", choices),
  interests: () => call<Interest[]>("GET", "/worker/interests"),
  expressInterest: (job: Job, consent_version: string) =>
    call<Interest>("POST", `/worker/jobs/${job.id}/interest`, { share: true, consent_version, job_version: job.version }),
  withdrawInterest: (jobId: string) => call<void>("DELETE", `/worker/jobs/${jobId}/interest`),
  ownJobs: () => call<EmployerJobs>("GET", "/employer/jobs"),
  saveJob: (id: string | null, draft: JobDraft) =>
    id ? call<Job>("PUT", `/employer/jobs/${id}`, draft) : call<Job>("POST", "/employer/jobs", draft),
  closeJob: (id: string) => call<Job>("POST", `/employer/jobs/${id}/close`),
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

export type Lang = "hi" | "mr";
export type Field = "name" | "skills" | "experience_months" | "location" | "daily_wage_paise";
export type Skill = { code: string; spoken: string };
export type Value = string | number | Skill[];

export type Source = {
  kind: "voice" | "typed" | "manual";
  evidence: string | null;
  simulated: boolean;
  asr_provider: string | null;
  extractor: string | null;
};
export type DraftField = {
  field: Field;
  value: Value;
  state: "clear" | "uncertain" | "accepted";
  note: string | null;
  source: Source;
};
export type Note = {
  id: string;
  kind: "voice" | "typed";
  target_field: Field | null;
  transcript: string | null;
  simulated: boolean;
  extracted: boolean;
};
export type Draft = { id: string; version: number; fields: DraftField[]; next_question: Field | null; notes: Note[] };
export type Claim = { id: string; field: Field; value: Value; label: "SELF_REPORTED"; confirmed_at: string; source: Source };
export type Profile = { self_reported: Claim[]; employer_attested: unknown[] };
export type Me = { language: Lang; voice_consent: boolean; has_recovery_code: boolean; draft: Draft | null; profile: Profile | null };
export type LedgerLine = { id: string; on: string; kind: "work" | "payment"; halves: number | null; paise: number; balance: number };
export type Statement = {
  id: string;
  employer_name: string;
  daily_rate_paise: number;
  starts_on: string;
  earned_paise: number;
  paid_paise: number;
  difference_paise: number;
  status: "due" | "settled" | "paid_ahead";
  lines: LedgerLine[];
  struck: { id: string; on: string; kind: "work" | "payment"; halves: number | null; paise: number | null }[];
};
export type Config = {
  asr: { provider: string; model: string; simulated: boolean; max_seconds: number };
  extraction: { provider: string; model: string };
  recipients: string[];
  consent_text_version: string;
  scenarios: { id: string; language: Lang; title: string }[];
};

export type Decision = "confirmed" | "disputed" | "declined";
export type SharedRecord = {
  field?: Field;
  value?: Value;
  employer_name?: string;
  daily_rate_paise?: number;
  starts_on?: string;
  earned_paise?: number;
  paid_paise?: number;
  difference_paise?: number;
  lines?: { id: string; on: string; kind: "work" | "payment"; halves: number | null; paise: number }[];
};
export type RecordShare = { id: string; code: string | null; subject_type: "claim" | "agreement"; record: SharedRecord | null };
export type SharedView = { subject_type: "claim" | "agreement"; record: SharedRecord; decision: Decision | null };
export type History = {
  shares: RecordShare[];
  attestations: {
    id: string;
    subject_type: "claim" | "agreement";
    record: SharedRecord;
    decision: Decision;
    employer_name: string;
    demo_employer: boolean;
    decided_at: string;
    current: boolean;
  }[];
};

export type Job = {
  id: string;
  version: number;
  employer_name: string;
  skills: string[];
  locality: string;
  daily_pay_paise: number;
  starts_on: string;
  duration_days: number;
  status: "open" | "closed" | "ended";
};
export type Interest = { job: Job; reference: string; visible_to_employer: boolean };
export type LocalityMatch = "same" | "within" | "city" | "other" | "unknown";
export type Match = { job: Job; matched_skills: string[]; locality_match: LocalityMatch; interest: Interest | null };
export type SearchChoices = { trade?: string; locality?: string; min_daily_pay_paise?: number };
export type Search = {
  skills_used: string[];
  skill_basis: "profile" | "chosen";
  locality_used: string | null;
  locality_basis: "profile" | "chosen";
  results: Match[];
  localities: string[];
  trades: string[];
  consent_version: string;
};
export type JobDraft = { skills: string[]; locality: string; daily_pay_paise: number; starts_on: string; duration_days: number };
export type EmployerJob = Job & { interests: { reference: string; shared_skills: string[] }[] };
export type EmployerJobs = { jobs: EmployerJob[]; localities: string[]; trades: string[] };

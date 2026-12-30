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
export type Me = { language: Lang; voice_consent: boolean; draft: Draft | null; profile: Profile | null };
export type Config = {
  asr: { provider: string; model: string; simulated: boolean; max_seconds: number };
  extraction: { provider: string; model: string };
  recipients: string[];
  consent_text_version: string;
  scenarios: { id: string; language: Lang; title: string }[];
};

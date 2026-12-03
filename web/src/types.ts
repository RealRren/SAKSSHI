export type Counts = {
  observations: number;
  proposed: number;
  unverified: number;
  accepted: number;
  edited: number;
  officer_added: number;
  rejected: number;
  superseded: number;
  flagged: number;
  integrity_warnings: number;
};

export type IntegrityFlag = {
  id: number;
  inspection_id: string;
  code: string;
  severity: "info" | "warning";
  component: string | null;
  evidence: Record<string, unknown>;
  explanation: string;
  status: "open" | "acknowledged";
  ack_by: string | null;
  ack_reason: string | null;
  created_at: string;
};

export type Inspection = {
  id: string;
  household_ref: string;
  gn_division: string;
  building_type: string;
  language: string;
  status: string;
  created_at: string;
  counts?: Counts;
};

export type Clip = {
  id: number;
  component: string;
  media_kind: "video" | "image";
  sha256: string;
  metadata: Record<string, unknown>;
  uploaded_at: string;
  frames: number;
  frame_ids: string[];
};

export type ObservationPayload = {
  component: string;
  indicator_code: string;
  description_en: string;
  frame_ids: string[];
  visibility: "visible" | "needs_measurement";
  confidence: "low" | "medium" | "high";
  voice_note_excerpt?: string | null;
};

export type Recheck = { supported: "yes" | "no" | "unclear"; reason: string };

export type ObservationRow = {
  id: number;
  inspection_id: string;
  component: string;
  source: "model" | "officer";
  review_status: string;
  review_reason: string | null;
  reviewer: string | null;
  reviewed_at: string | null;
  model: string | null;
  prompt_sha256: string | null;
  observation: ObservationPayload;
  recheck: Recheck | null;
};

export type CriterionResult = {
  id: string;
  section: string;
  kind: string;
  status: string;
  explanation: string;
  advisory: boolean;
  advisory_note: string | null;
};

export type WeightedDamage = {
  building_type: string;
  percent: number | null;
  weights: Record<string, number>;
  component_damage_percent: Record<string, number>;
  missing_components: string[];
  advisory: boolean;
  advisory_note: string;
};

export type AssessmentResult = {
  ruleset_id: string;
  ruleset_effective_from: string;
  building_type: string;
  status: string;
  referral: string;
  weighted_damage: WeightedDamage;
  criteria: CriterionResult[];
};

export type VoiceSummary = {
  detected_language?: string;
  transcript_original?: string | null;
  english_summary?: string;
  key_terms?: string[];
  intelligible?: boolean;
  error?: string;
};

export type Note = {
  id: number;
  inspection_id: string;
  component: string;
  kind: "typed" | "voice";
  text: string | null;
  lang: string | null;
  summary: VoiceSummary | null;
  has_audio: boolean;
  created_by: string;
  created_at: string;
};

export type Detail = {
  inspection: Inspection;
  clips: Clip[];
  observations: ObservationRow[];
  rejected_observations: {
    id: number;
    component: string;
    reason: string;
    observation: ObservationPayload;
  }[];
  assessment_input: { payload: AssessmentPayload } | null;
  latest_assessment: {
    id: number;
    ruleset_id: string;
    result: AssessmentResult;
    created_by: string;
    created_at: string;
  } | null;
  notes: Note[];
  counts: Counts;
};

export type AssessmentPayload = {
  building_type: string;
  component_damage_percent: Record<string, number>;
  [key: string]: unknown;
};

export type WeightEntry = { key: string; percent: number };

export type MeasurementField = {
  input: string;
  section: string;
  indicator_id: string;
  operator: string | null;
  threshold: number | string | null;
  unit: string | null;
  notes: string | null;
  measurable_from_video: boolean | string | null;
};

export type BooleanField = {
  input: string;
  section: string;
  indicator_id: string;
  expected: boolean;
  nbro: boolean;
  notes: string | null;
  measurable_from_video: boolean | string | null;
};

export type Ruleset = {
  ruleset_id: string;
  title: string;
  issuer: string;
  effective_from: string;
  source_url: string;
  decision_authority: string;
  allowed_outputs: string[];
  components: string[];
  indicator_codes: string[];
  /** Recorded as evidence only; never read by the rules engine (SPEC-010). */
  non_indicator_codes?: string[];
  weights_advisory: boolean;
  weights: Record<string, WeightEntry[]>;
  weight_input: string;
  materials: Record<string, string[]>;
  measurements: MeasurementField[];
  booleans: BooleanField[];
};

export type Health = { status: string; fake_llm: boolean };

export type ReportVersion = {
  id: number;
  inspection_id: string;
  report_ref: string;
  version: number;
  lang: "si" | "en";
  assessment_id: number;
  html_sha256: string;
  created_by: string;
  created_at: string;
};

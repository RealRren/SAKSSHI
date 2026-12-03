import type { Detail, Ruleset } from "../types";

export const ruleset: Ruleset = {
  ruleset_id: "ndrsc_drs_10_2026",
  title: "Test ruleset",
  issuer: "NDRSC with NBRO",
  effective_from: "2026-06-30",
  source_url: "https://example.invalid/rules",
  decision_authority: "Divisional Valuation Committee",
  allowed_outputs: [
    "criterion_met",
    "criterion_not_met",
    "needs_measurement",
    "needs_nbro_certificate",
    "insufficient_evidence",
    "refer_to_divisional_valuation_committee",
  ],
  components: [
    "roof",
    "walls",
    "foundation",
    "floor",
    "doors_windows",
    "electrical",
    "water_marks",
    "surroundings_slope",
  ],
  indicator_codes: ["wall_cracking_or_spalling", "visible_foundation_cracks"],
  weights_advisory: true,
  weight_input: "component_damage_percent",
  weights: {
    load_bearing_wall_building: [
      { key: "foundation_and_load_bearing_walls", percent: 70 },
      { key: "roof", percent: 15 },
      { key: "electrical", percent: 10 },
      { key: "floor", percent: 5 },
    ],
  },
  materials: {
    wall_material: ["polythene_tarpaulin", "permanent"],
    roof_material: ["illuk_reeds", "permanent"],
  },
  measurements: [
    {
      input: "wall_tilt_mm",
      section: "5.III",
      indicator_id: "wall_tilt",
      operator: ">",
      threshold: 25,
      unit: "mm",
      notes: null,
      measurable_from_video: false,
    },
  ],
  booleans: [
    {
      input: "nbro_unsuitable_certificate",
      section: "5.II",
      indicator_id: "s5_II_nbro_unsuitable",
      expected: true,
      nbro: true,
      notes: null,
      measurable_from_video: null,
    },
    {
      input: "nbro_landslide_recommendation",
      section: "5.III",
      indicator_id: "landslide_interaction",
      expected: true,
      nbro: true,
      notes: null,
      measurable_from_video: false,
    },
  ],
};

const inspection = {
  id: "insp-001",
  household_ref: "HH-001",
  gn_division: "GN-42",
  building_type: "load_bearing_wall_building",
  language: "si",
  status: "extracted",
  created_at: "2026-12-03T10:00:00+00:00",
};

export const detail: Detail = {
  inspection,
  clips: [
    {
      id: 1,
      component: "walls",
      media_kind: "video",
      sha256: "a".repeat(64),
      metadata: {},
      uploaded_at: "2026-12-03T10:01:00+00:00",
      frames: 3,
      frame_ids: ["insp-001-walls-0000", "insp-001-walls-0001", "insp-001-walls-0002"],
    },
  ],
  observations: [
    {
      id: 7,
      inspection_id: "insp-001",
      component: "walls",
      source: "model",
      review_status: "proposed",
      review_reason: null,
      reviewer: null,
      reviewed_at: null,
      model: "test-model",
      prompt_sha256: "b".repeat(64),
      observation: {
        component: "walls",
        indicator_code: "wall_cracking_or_spalling",
        description_en: "Crack above the door.",
        frame_ids: ["insp-001-walls-0000", "insp-001-walls-0001"],
        visibility: "visible",
        confidence: "medium",
      },
      recheck: { supported: "yes", reason: "Crack is visible." },
    },
  ],
  rejected_observations: [],
  assessment_input: null,
  latest_assessment: null,
  counts: {
    observations: 1,
    proposed: 1,
    unverified: 0,
    accepted: 0,
    edited: 0,
    officer_added: 0,
    rejected: 0,
    superseded: 0,
    flagged: 0,
    integrity_warnings: 0,
  },
};

/** The same inspection after the officer reviewed and assessed it. */
export const assessedDetail: Detail = {
  ...detail,
  observations: [{ ...detail.observations[0], review_status: "accepted" }],
  counts: { ...detail.counts, proposed: 0, accepted: 1 },
  latest_assessment: {
    id: 3,
    ruleset_id: "ndrsc_drs_10_2026",
    created_by: "officer-a",
    created_at: "2026-12-03T10:20:00+00:00",
    result: {
      ruleset_id: "ndrsc_drs_10_2026",
      ruleset_effective_from: "2026-06-30",
      building_type: "load_bearing_wall_building",
      status: "criterion_met",
      referral: "Final decision rests with the Divisional Valuation Committee (Guideline 10/2026 s5.VIII)",
      weighted_damage: {
        building_type: "load_bearing_wall_building",
        percent: 72,
        weights: { foundation_and_load_bearing_walls: 70 },
        component_damage_percent: { foundation_and_load_bearing_walls: 90 },
        missing_components: [],
        advisory: true,
        advisory_note: "interpretation unresolved",
      },
      criteria: [
        {
          id: "s5_I_overall_damage",
          section: "5.I",
          kind: "threshold",
          status: "criterion_met",
          explanation: "Weighted damage 72% >= 65%.",
          advisory: true,
          advisory_note: "interpretation unresolved",
        },
      ],
    },
  },
};

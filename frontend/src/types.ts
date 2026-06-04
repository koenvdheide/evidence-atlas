export type SourceDb =
  | "chembl"
  | "clinicaltrials"
  | "pubmed"
  | "opentargets"
  | "dailymed"
  | "unavailable_source";

export type SafetyState =
  | "triggered"
  | "checked_not_triggered"
  | "unknown_or_not_ingested"
  | string;

export type EvidenceSubject =
  | string
  | {
      subject_type: string;
      subject_id: string;
    };

export type ProvenanceRecord = {
  source_db?: SourceDb | null;
  source_record_id?: string | null;
  source_url?: string | null;
  pmid?: string | null;
  doi?: string | null;
  license_or_terms?: string | null;
  snapshot_run_id?: string | null;
  subjects?: EvidenceSubject[];
};

export type AdverseEffectBodySystem =
  | "cardiovascular"
  | "neuropsychiatric"
  | "perceptual"
  | "genitourinary"
  | "cognitive"
  | "gastrointestinal"
  | "general"
  | "other";

export type AdverseEffectTimeframe =
  | "acute"
  | "subacute"
  | "chronic_repeat_exposure"
  | "persistent_or_delayed"
  | "long_term_followup"
  | "unknown";

export type AdverseEffectEvidenceTier =
  | "label_human"
  | "trial_human"
  | "literature_human"
  | "case_report_human"
  | "preclinical_in_vitro"
  | "preclinical_in_vivo"
  | "review_only";

export type AdverseEffectCausalityLanguage =
  | "reported"
  | "associated"
  | "warned"
  | "monitored"
  | "mechanistic_concern"
  | "inferred_from_assay"
  | "not_assessed";

export type CardiovascularCategory =
  | "5HT2B_valvulopathy"
  | "hERG_QT"
  | "blood_pressure_heart_rate"
  | "arrhythmia_conduction"
  | "cardiomyopathy_structural"
  | "long_term_cardiac_followup";

export type FatalOutcomeMarker = "source_reported";

export type CardiovascularCoverage =
  | "curated_records_present"
  | "not_yet_curated";

type AdverseEffectProvenanceRecord = Omit<
  ProvenanceRecord,
  "subjects" | "snapshot_run_id"
>;

export type AdverseEffectRecord = AdverseEffectProvenanceRecord & {
  evidence_item_id: string;
  compound_id: string;
  effect_term: string;
  body_system: AdverseEffectBodySystem;
  timeframe: AdverseEffectTimeframe;
  evidence_tier: AdverseEffectEvidenceTier;
  causality_language: AdverseEffectCausalityLanguage;
  source_unavailable_reason?: string | null;
  notes?: string | null;
  cardiovascular_category?: CardiovascularCategory | null;
  fatal_outcome_marker?: FatalOutcomeMarker | null;
  safety_flag_id?: string | null;
  safety_flag_label?: string | null;
};

export type CardiovascularCategorySummary = {
  category: CardiovascularCategory;
  coverage: CardiovascularCoverage;
  record_ids: string[];
};

export type CardiovascularSummary = {
  categories: CardiovascularCategorySummary[];
  caveats_by_category: Record<string, string>;
  general_caveat: string;
};

export type ClinicalProgram = {
  id: string;
  name: string;
  program_class?: string | null;
  public_status?: string | null;
  notes?: string | null;
};

export type TargetLink = {
  id: string;
  name: string;
  aliases: string[];
};

export type CompoundSummary = {
  id: string;
  name: string;
  aliases: string[];
  compound_class: string;
  public_status: string;
  plasticity_relevance: string;
  known_liability_tags: string[];
  primary_targets: string[];
  clinical_programs: Array<string | ClinicalProgram>;
  clinical_status_badges: string[];
  safety_summary: SafetyState;
  latest_snapshot_timestamp: string | null;
};

export type CuratedClaim = ProvenanceRecord & {
  id: string;
  claim_type: string;
  claim_text: string;
  evidence_source?: string | null;
  study_type?: string | null;
  support_direction?: string | null;
};

export type AssayActivity = ProvenanceRecord & {
  compound_id?: string;
  compound_name?: string;
  chembl_molecule_id?: string | null;
  target_id?: string | null;
  target_chembl_id?: string | null;
  target_name?: string | null;
  standard_type?: string | null;
  standard_value?: number | string | null;
  standard_units?: string | null;
  assay_type?: string | null;
  organism?: string | null;
  confidence_score?: number | null;
  document_chembl_id?: string | null;
};

export type TrialRecord = ProvenanceRecord & {
  nct_id: string;
  compound_id?: string;
  phase?: string | null;
  sponsor?: string | null;
  conditions?: string[];
  interventions?: string[];
  overall_status?: string | null;
  last_update_date?: string | null;
};

export type PublicationRecord = ProvenanceRecord & {
  pmid: string;
  compound_id?: string;
  title: string;
  journal?: string | null;
  publication_date?: string | null;
  publication_year?: number | null;
  publication_types?: string[];
};

export type DiseaseAssociation = ProvenanceRecord & {
  target_id: string;
  atlas_target_id?: string | null;
  disease_id: string;
  disease_name: string;
  score?: number | null;
};

export type SafetyStateRecord = {
  flag_id: string;
  label: string;
  state: SafetyState;
  evidence_item_ids: string[];
};

export type EvidenceItem = CuratedClaim & {
  claim_value?: string | null;
  claim_unit?: string | null;
  curated_at?: string | null;
  manual_curation_note?: string | null;
  source_unavailable_reason?: string | null;
  claim_qualifiers?: Record<string, string>;
};

export type CompoundDetail = {
  id: string;
  name: string;
  aliases: string[];
  compound_class: string;
  public_status: string;
  plasticity_relevance: string;
  known_liability_tags: string[];
  target_links: TargetLink[];
  clinical_programs: ClinicalProgram[];
  curated_claims: CuratedClaim[];
  assay_activities: AssayActivity[];
  trials: TrialRecord[];
  publications: PublicationRecord[];
  disease_associations: DiseaseAssociation[];
  safety_states: SafetyStateRecord[];
  adverse_effects: AdverseEffectRecord[];
  cardiovascular_summary: CardiovascularSummary;
  evidence_items: EvidenceItem[];
  snapshot_timestamp: string | null;
};

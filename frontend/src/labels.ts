import type {
  AdverseEffectBodySystem,
  AdverseEffectCausalityLanguage,
  AdverseEffectEvidenceTier,
  AdverseEffectTimeframe,
  CardiovascularCategory,
  CardiovascularCoverage,
  SafetyState
} from "./types";

const safetyStateLabels: Record<string, string> = {
  triggered: "Source-backed safety evidence",
  checked_not_triggered: "No source-backed flag in snapshot",
  unknown_or_not_ingested: "Not assessed in this snapshot"
};

const evidenceTierLabels: Record<string, string> = {
  label_human: "Human drug label",
  trial_human: "Human trial registry",
  literature_human: "Human literature",
  case_report_human: "Human case report",
  preclinical_in_vivo: "Preclinical (animal)",
  preclinical_in_vitro: "Preclinical (in vitro)",
  review_only: "Review article"
};

const cardiovascularCategoryLabels: Record<string, string> = {
  "5HT2B_valvulopathy": "5-HT2B / valvulopathy",
  hERG_QT: "hERG / QT",
  blood_pressure_heart_rate: "Blood pressure / heart rate",
  arrhythmia_conduction: "Arrhythmia / conduction",
  cardiomyopathy_structural: "Cardiomyopathy / structural findings",
  long_term_cardiac_followup: "Long-term cardiac follow-up"
};

const cardiovascularCoverageLabels: Record<string, string> = {
  curated_records_present: "Curated rows present",
  not_yet_curated: "Not curated yet"
};

const adverseEffectTimeframeLabels: Record<string, string> = {
  acute: "Acute",
  subacute: "Subacute",
  chronic_repeat_exposure: "Chronic/repeat exposure",
  persistent_or_delayed: "Persistent or delayed",
  long_term_followup: "Long-term follow-up",
  unknown: "Unknown"
};

const adverseEffectCausalityLabels: Record<string, string> = {
  reported: "Reported",
  associated: "Associated",
  warned: "Warned",
  monitored: "Monitored",
  mechanistic_concern: "Mechanistic concern",
  inferred_from_assay: "Inferred from assay",
  not_assessed: "Not assessed"
};

const adverseEffectBodySystemLabels: Record<string, string> = {
  cardiovascular: "Cardiovascular",
  neuropsychiatric: "Neuropsychiatric",
  perceptual: "Perceptual",
  genitourinary: "Genitourinary",
  cognitive: "Cognitive",
  gastrointestinal: "Gastrointestinal",
  general: "General",
  other: "Other"
};

const claimTypeLabels: Record<string, string> = {
  bioactivity: "Bioactivity",
  plasticity: "Plasticity",
  mechanism: "Mechanism",
  clinical_trial: "Clinical trial",
  disease_association: "Disease association",
  safety: "Safety",
  adverse_effect: "Adverse effect",
  subjective_effects_reported: "Subjective effects reported",
  behavioral_assay: "Behavioral assay",
  target_metadata: "Target metadata"
};

const studyTypeLabels: Record<string, string> = {
  in_vitro: "In vitro",
  animal: "Animal",
  human_phase1: "Human phase 1",
  human_phase2: "Human phase 2",
  human_phase3: "Human phase 3",
  approved_use: "Approved use",
  review_only: "Review only"
};

const supportDirectionLabels: Record<string, string> = {
  supports: "Supports",
  refutes: "Refutes",
  mixed: "Mixed",
  neutral: "Neutral"
};

const statusLabels: Record<string, string> = {
  approved_use: "Approved use",
  ACTIVE_NOT_RECRUITING: "Active, not recruiting",
  APPROVED_FOR_MARKETING: "Approved for marketing",
  AVAILABLE: "Available",
  COMPLETED: "Completed",
  Completed: "Completed",
  ENROLLING_BY_INVITATION: "Enrolling by invitation",
  NO_LONGER_AVAILABLE: "No longer available",
  NOT_YET_RECRUITING: "Not yet recruiting",
  RECRUITING: "Recruiting",
  SUSPENDED: "Suspended",
  TEMPORARILY_NOT_AVAILABLE: "Temporarily not available",
  TERMINATED: "Terminated",
  UNKNOWN: "Unknown",
  WITHDRAWN: "Withdrawn",
  WITHHELD: "Withheld"
};

const safetyFlagIdLabels: Record<string, string> = {
  "5HT2B_cardiac_liability": "5-HT2B cardiac liability",
  hERG_QT_or_cardiovascular: "hERG, QT, or cardiovascular concern",
  mania_psychosis_vulnerability: "Mania or psychosis vulnerability",
  dissociative_or_sedative_effects: "Dissociative or sedative effects",
  abuse_liability_or_dependence_unclear: "Abuse liability or dependence unclear",
  human_evidence_absent: "Human evidence absent",
  chronic_or_repeat_dose_uncertainty: "Chronic or repeat-dose uncertainty"
};

const licenseOrTermsLabels: Record<string, string> = {
  chembl_cc_by_sa_3: "ChEMBL CC BY-SA 3.0",
  opentargets_cc0: "Open Targets CC0",
  pubmed_nlm_terms: "PubMed/NLM terms",
  clinicaltrials_public_domain: "ClinicalTrials.gov public domain",
  dailymed_nlm_terms: "DailyMed/NLM terms",
  company_report_terms: "Company report terms",
  preprint_server_terms: "Preprint server terms"
};

function fallbackLabel(value: string): string {
  return value
    .toLowerCase()
    .replace(/_/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function labelFor(value: string | number | null | undefined, labels: Record<string, string>) {
  if (value === null || value === undefined || value === "") {
    return null;
  }

  const key = String(value);
  return labels[key] ?? fallbackLabel(key);
}

export function safetyStateLabel(value: SafetyState | null | undefined) {
  if (value === null || value === undefined || value === "") {
    return null;
  }

  return safetyStateLabels[String(value)] ?? "Unmapped safety state in snapshot";
}

export function evidenceTierLabel(value: AdverseEffectEvidenceTier | null | undefined) {
  return labelFor(value, evidenceTierLabels);
}

export function cardiovascularCategoryLabel(value: CardiovascularCategory | null | undefined) {
  return labelFor(value, cardiovascularCategoryLabels);
}

export function cardiovascularCoverageLabel(value: CardiovascularCoverage | null | undefined) {
  return labelFor(value, cardiovascularCoverageLabels);
}

export function adverseEffectTimeframeLabel(value: AdverseEffectTimeframe | null | undefined) {
  return labelFor(value, adverseEffectTimeframeLabels);
}

export function adverseEffectCausalityLabel(
  value: AdverseEffectCausalityLanguage | null | undefined
) {
  return labelFor(value, adverseEffectCausalityLabels);
}

export function adverseEffectBodySystemLabel(value: AdverseEffectBodySystem | null | undefined) {
  return labelFor(value, adverseEffectBodySystemLabels);
}

export function claimTypeLabel(value: string | null | undefined) {
  return labelFor(value, claimTypeLabels);
}

export function studyTypeLabel(value: string | null | undefined) {
  return labelFor(value, studyTypeLabels);
}

export function supportDirectionLabel(value: string | null | undefined) {
  return labelFor(value, supportDirectionLabels);
}

export function statusLabel(value: string | null | undefined) {
  return labelFor(value, statusLabels);
}

export function safetyFlagIdLabel(value: string | null | undefined) {
  return labelFor(value, safetyFlagIdLabels);
}

export function licenseOrTermsLabel(value: string | null | undefined) {
  return labelFor(value, licenseOrTermsLabels);
}

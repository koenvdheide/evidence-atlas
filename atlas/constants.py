from enum import StrEnum


class SourceDb(StrEnum):
    chembl = "chembl"
    clinicaltrials = "clinicaltrials"
    pubmed = "pubmed"
    opentargets = "opentargets"
    dailymed = "dailymed"
    unavailable_source = "unavailable_source"


class EvidenceSource(StrEnum):
    public_database = "public_database"
    peer_reviewed_primary = "peer_reviewed_primary"
    peer_reviewed_review = "peer_reviewed_review"
    preprint = "preprint"
    trial_registry = "trial_registry"
    company_report = "company_report"


class StudyType(StrEnum):
    in_vitro = "in_vitro"
    animal = "animal"
    human_phase1 = "human_phase1"
    human_phase2 = "human_phase2"
    human_phase3 = "human_phase3"
    approved_use = "approved_use"
    review_only = "review_only"


class ClaimType(StrEnum):
    bioactivity = "bioactivity"
    plasticity = "plasticity"
    mechanism = "mechanism"
    clinical_trial = "clinical_trial"
    disease_association = "disease_association"
    safety = "safety"
    adverse_effect = "adverse_effect"
    subjective_effects_reported = "subjective_effects_reported"
    behavioral_assay = "behavioral_assay"
    target_metadata = "target_metadata"


class SupportDirection(StrEnum):
    supports = "supports"
    refutes = "refutes"
    mixed = "mixed"
    neutral = "neutral"


class LicenseOrTerms(StrEnum):
    chembl_cc_by_sa_3 = "chembl_cc_by_sa_3"
    opentargets_cc0 = "opentargets_cc0"
    pubmed_nlm_terms = "pubmed_nlm_terms"
    clinicaltrials_public_domain = "clinicaltrials_public_domain"
    dailymed_nlm_terms = "dailymed_nlm_terms"
    company_report_terms = "company_report_terms"
    preprint_server_terms = "preprint_server_terms"


class SourceUnavailableReason(StrEnum):
    source_record_not_found = "source_record_not_found"
    preprint_only_pre_indexing = "preprint_only_pre_indexing"
    withdrawn_record = "withdrawn_record"
    behind_paywall_no_pmid = "behind_paywall_no_pmid"
    unpublished_conference_talk = "unpublished_conference_talk"


class ProfileDepth(StrEnum):
    core = "core"
    thin = "thin"


class IdentifierUnavailableReason(StrEnum):
    pipeline_compound_no_public_id = "pipeline_compound_no_public_id"
    identifier_not_found_after_curated_search = "identifier_not_found_after_curated_search"


class SafetyState(StrEnum):
    triggered = "triggered"
    checked_not_triggered = "checked_not_triggered"
    unknown_or_not_ingested = "unknown_or_not_ingested"


class EvidenceSubjectType(StrEnum):
    compound = "compound"
    target = "target"
    clinical_program = "clinical_program"
    compound_clinical_program = "compound_clinical_program"
    safety_flag = "safety_flag"

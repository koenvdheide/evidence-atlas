# Methodology

## Evidence Taxonomy

The MVP uses controlled values so source records, curated claims, and later API responses can be compared without free-text category drift.

Evidence labels are triage aids for source review. They are not efficacy or safety predictions, and they must not be converted into medical advice, dosing guidance, synthesis instructions, procurement advice, compound optimization guidance, self-experimentation guidance, or therapeutic recommendations.

`source_db` values are `chembl`, `clinicaltrials`, `pubmed`, `opentargets`, `dailymed`, and `unavailable_source`.

`evidence_source` values are `public_database`, `peer_reviewed_primary`, `peer_reviewed_review`, `preprint`, `trial_registry`, and `company_report`.

`study_type` values are `in_vitro`, `animal`, `human_phase1`, `human_phase2`, `human_phase3`, `approved_use`, and `review_only`.

`claim_type` values are `bioactivity`, `plasticity`, `mechanism`, `clinical_trial`, `disease_association`, `safety`, `adverse_effect`, `subjective_effects_reported`, `behavioral_assay`, and `target_metadata`.

`support_direction` values are `supports`, `refutes`, `mixed`, and `neutral`. They describe the direction of the curated claim relative to the claim text, not a global verdict about a compound.

## Claim Qualifiers

Curated evidence can include `claim_qualifiers_json` for source-bound details that are useful for filtering or display. The MVP accepts these documented keys:

- `species`
- `assay_context`
- `brain_region`
- `timepoint`
- `effect_direction`
- `value_range`
- `qualifier_note`

Qualifiers should preserve what the source supports. They should not add inferred efficacy, dose guidance, or therapeutic advice.

## Adverse-Effect Evidence Boundaries

Adverse-effect evidence is source triage. Adverse-effect rows describe public source records and curated source framing. They are not incidence estimates, comparative safety statements, predictions of clinical risk, therapeutic recommendations, or treatment advice.

Fatal-outcome records are source reports or associations. Fatal-outcome records are displayed only as source-backed source reports or associations and must not be converted into causal conclusions.

DailyMed is a source-attribution value for curated adverse-effect rows. DailyMed is attribution metadata only in this MVP; there is no DailyMed snapshot ingester.

Adverse-effect `claim_qualifiers_json` can use these qualifier keys: `effect_term`, `body_system`, `timeframe`, `evidence_tier`, `causality_language`, `cardiovascular_category`, `fatal_outcome_marker`.

FAERS analytics, frequency buckets, source severity classifications, and MedDRA mapping are deferred; absence is a scope boundary, not evidence that an effect is absent.

## Fixture-Backed Snapshot Policy

The MVP is fixture-backed. Snapshot manifests identify the source, query parameters, retrieval timestamp, source version, status, record count, and license-or-terms value. Tests should use bundled fixtures instead of outbound network calls so builds are repeatable and reviewable.

Promotion from fixture to loaded atlas data should keep the original source identifier and snapshot run ID. If a public source cannot be represented directly, the curation record must state why through source metadata rather than silently dropping provenance.

## Trial Registry Limits

ClinicalTrials.gov records and company pipeline pages can show that a trial or program exists. Trial existence is not efficacy evidence. Outcomes, safety findings, and mechanistic claims need their own source records and should be labeled separately from the existence of a clinical program.

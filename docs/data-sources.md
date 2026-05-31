# Data Sources

The atlas is designed around public biomedical sources and local fixtures. Source use is recorded at the evidence-item or snapshot level so later displays can show where each claim came from.

The repository code is licensed under the repository `LICENSE`. Source data and bundled fixtures keep their own upstream data licenses or terms. A code license does not relicense upstream source data.

## ChEMBL

ChEMBL is used for public bioactivity and target-linked assay metadata. The MVP should treat ChEMBL records as source data, not as direct clinical evidence. ChEMBL data bundled with this repository is under CC BY-SA 3.0 and is expected to carry `license_or_terms=chembl_cc_by_sa_3`.

## ClinicalTrials.gov

ClinicalTrials.gov is used for public trial and program-existence metadata. A trial registry record can support a `clinical_trial` evidence item or a program join, but registry presence alone is not evidence of efficacy. Bundled ClinicalTrials.gov fixtures are expected to carry `license_or_terms=clinicaltrials_public_domain`.

## PubMed

PubMed is used for publication metadata and stable PMID-backed links to primary papers or reviews. PubMed metadata should be kept separate from full-text article licensing. Bundled PubMed fixtures are expected to carry `license_or_terms=pubmed_nlm_terms`.

## Open Targets

Open Targets is used for public target and disease association metadata. These associations are source-framed signals for review, not proof that a compound is effective for a condition. Bundled Open Targets fixtures are expected to carry `license_or_terms=opentargets_cc0`.

## DailyMed

DailyMed can be used as a public label source for curated adverse-effect evidence rows. In this MVP, `source_db=dailymed` is attribution metadata for curated rows; the project does not ingest DailyMed snapshots.

DailyMed rows should carry `license_or_terms=dailymed_nlm_terms`.

## Bundled Fixtures

Bundled fixtures are local test inputs used to make ingestion deterministic. They should be small, source-labeled, and covered by snapshot manifests. Fixture presence in the repository does not change the upstream license or terms for the original source.

## License Or Terms Values

The controlled `license_or_terms` values are:

- `chembl_cc_by_sa_3`
- `opentargets_cc0`
- `pubmed_nlm_terms`
- `dailymed_nlm_terms`
- `clinicaltrials_public_domain`
- `company_report_terms`
- `preprint_server_terms`

These values describe per-source data licenses or terms. They are separate from the repository code license.

# Roadmap

This roadmap tracks delivery work for the Evidence Atlas MVP. The safety boundary remains fixed: the project does not provide medical advice, dosing guidance, synthesis instructions, procurement advice, compound optimization guidance, self-experimentation guidance, or therapeutic recommendations.

## MVP

- Keep fixture-backed ingestion deterministic across ChEMBL, ClinicalTrials.gov, PubMed, and Open Targets fixtures.
- Keep source provenance visible in the API and frontend.
- Keep evidence labels tied to source review. Evidence labels are triage aids for source review, not efficacy or safety predictions.
- Run Python and frontend checks in CI.
- Keep screenshots and review artifacts under `docs/screenshots/` when they are added.

## Next

- Add more source fixtures only when the license or terms value is recorded with the snapshot manifest.
- Add frontend filters for source database, study type, and safety state.
- Add exportable source-review summaries that preserve source IDs and snapshot run IDs.
- Add a small deployment note after the MVP workflow is stable.

import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fetchCompound } from "../api";
import type { CompoundDetail } from "../types";
import CompoundCard from "./CompoundCard";

vi.mock("../api", () => ({
  fetchCompound: vi.fn()
}));

const trazodoneDetail: CompoundDetail = {
  id: "trazodone",
  name: "Trazodone",
  aliases: ["Desyrel", "Oleptro"],
  compound_class: "serotonin antagonist and reuptake inhibitor",
  public_status: "approved drug",
  plasticity_relevance: "Modulates serotonergic signaling linked to synaptic plasticity.",
  known_liability_tags: ["hERG_QT_or_cardiovascular"],
  target_links: [{ id: "htr2a", name: "5-hydroxytryptamine receptor 2A", aliases: [] }],
  clinical_programs: [
    {
      id: "generic-trazodone",
      name: "Generic trazodone",
      program_class: "approved medicine",
      public_status: "approved_use",
      notes: "Registry-backed program."
    }
  ],
  curated_claims: [
    {
      id: "trazodone-ampar-plasticity",
      claim_type: "plasticity",
      claim_text: "HTR2A modulation is linked to downstream AMPAR plasticity signaling.",
      evidence_source: "peer_reviewed_primary",
      study_type: "animal",
      support_direction: "supports",
      source_db: "pubmed",
      source_record_id: "36334766",
      source_url: "https://pubmed.ncbi.nlm.nih.gov/36334766/",
      pmid: "36334766",
      doi: null,
      license_or_terms: "pubmed_nlm_terms",
      snapshot_run_id: null,
      subjects: [{ subject_type: "compound", subject_id: "trazodone" }]
    },
    {
      id: "trazodone-behavioral-assay",
      claim_type: "behavioral_assay",
      claim_text: "Rodent behavioral assay showed a plasticity-linked response.",
      evidence_source: "peer_reviewed_primary",
      study_type: "animal",
      support_direction: "mixed",
      source_db: "pubmed",
      source_record_id: "EXAMPLE-001",
      source_url: "https://pubmed.ncbi.nlm.nih.gov/EXAMPLE-001/",
      pmid: null,
      doi: null,
      license_or_terms: "pubmed_nlm_terms",
      snapshot_run_id: null,
      subjects: [{ subject_type: "compound", subject_id: "trazodone" }]
    }
  ],
  assay_activities: [
    {
      source_db: "chembl",
      source_record_id: "CHEMBL_ACT_1",
      source_url: "https://www.ebi.ac.uk/chembl/api/data/activity/CHEMBL_ACT_1",
      license_or_terms: "chembl_cc_by_sa_3",
      snapshot_run_id: "2026-05-22T153000Z",
      chembl_molecule_id: "CHEMBL742",
      target_chembl_id: "CHEMBL330",
      target_name: "Glutamate receptor ionotropic, NMDA 2B",
      standard_type: "Ki",
      standard_value: 500,
      standard_units: "nM",
      assay_type: "B",
      organism: "Homo sapiens",
      document_chembl_id: "CHEMBL_DOC_1"
    }
  ],
  trials: [
    {
      nct_id: "NCT00775203",
      source_db: "clinicaltrials",
      source_record_id: "NCT00775203",
      license_or_terms: "clinicaltrials_public_domain",
      snapshot_run_id: "2026-05-22T153000Z",
      phase: "Phase 3",
      sponsor: "Labopharm Inc.",
      conditions: ["Major Depressive Disorder"],
      interventions: ["Trazodone Contramid OAD"],
      overall_status: "COMPLETED",
      last_update_date: "2012-01-01",
      source_url: "https://clinicaltrials.gov/study/NCT00775203"
    }
  ],
  publications: [
    {
      pmid: "36334766",
      source_db: "pubmed",
      source_record_id: "36334766",
      license_or_terms: "pubmed_nlm_terms",
      snapshot_run_id: "2026-05-22T153000Z",
      title: "Trazodone and synaptic plasticity",
      journal: "Neuropharmacology",
      publication_date: "2022-12-01",
      publication_year: 2022,
      publication_types: ["Journal Article"],
      source_url: "https://pubmed.ncbi.nlm.nih.gov/36334766/"
    }
  ],
  disease_associations: [
    {
      source_db: "opentargets",
      target_id: "ENSG00000100030",
      atlas_target_id: "htr2a",
      disease_id: "MONDO:0002009",
      disease_name: "depressive disorder",
      score: 0.42,
      source_record_id: "ENSG00000100030:MONDO:0002009",
      license_or_terms: "opentargets_cc0",
      snapshot_run_id: "2026-05-22T153000Z",
      source_url: "https://platform.opentargets.org/"
    }
  ],
  safety_states: [
    {
      flag_id: "hERG_QT_or_cardiovascular",
      label: "hERG, QT, or cardiovascular concern",
      state: "triggered",
      evidence_item_ids: ["trazodone-blood-pressure-label"]
    },
    {
      flag_id: "human_evidence_absent",
      label: "Human evidence absent",
      state: "checked_not_triggered",
      evidence_item_ids: []
    }
  ],
  adverse_effects: [
    {
      evidence_item_id: "trazodone-adverse-bp",
      compound_id: "trazodone",
      effect_term: "labile blood pressure",
      body_system: "cardiovascular",
      timeframe: "acute",
      evidence_tier: "label_human",
      causality_language: "warned",
      source_db: "dailymed",
      source_record_id: "ed3039d8-3d27-4b71-a4b0-812943c9457f",
      source_url: "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=ed3039d8-3d27-4b71-a4b0-812943c9457f",
      license_or_terms: "dailymed_nlm_terms",
      cardiovascular_category: "blood_pressure_heart_rate",
      safety_flag_id: "hERG_QT_or_cardiovascular",
      safety_flag_label: null
    }
  ],
  cardiovascular_summary: {
    general_caveat: "Cardiovascular entries are source-triage records, not risk estimates.",
    caveats_by_category: {},
    categories: [
      {
        category: "blood_pressure_heart_rate",
        coverage: "curated_records_present",
        record_ids: ["trazodone-adverse-bp"]
      },
      {
        category: "arrhythmia_conduction",
        coverage: "not_yet_curated",
        record_ids: []
      }
    ]
  },
  evidence_items: [
    {
      id: "trazodone-blood-pressure-label",
      claim_type: "safety",
      claim_text: "Cardiovascular monitoring is indicated as a safety consideration.",
      evidence_source: "peer_reviewed_primary",
      study_type: "human_phase3",
      support_direction: "supports",
      source_db: "pubmed",
      source_record_id: "36334766",
      source_url: "https://pubmed.ncbi.nlm.nih.gov/36334766/",
      pmid: "36334766",
      doi: "10.1016/j.neuropharm.2022.109307",
      license_or_terms: "pubmed_nlm_terms",
      snapshot_run_id: "2026-05-22T153000Z",
      subjects: [
        { subject_type: "compound", subject_id: "trazodone" },
        { subject_type: "safety_flag", subject_id: "hERG_QT_or_cardiovascular" }
      ]
    },
    {
      id: "trazodone-adverse-bp",
      claim_type: "adverse_effect",
      claim_text: "Adverse-effect evidence record: labile blood pressure; source language: warned.",
      evidence_source: "public_database",
      study_type: null,
      support_direction: "neutral",
      source_db: "dailymed",
      source_record_id: "ed3039d8-3d27-4b71-a4b0-812943c9457f",
      source_url: "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=ed3039d8-3d27-4b71-a4b0-812943c9457f",
      license_or_terms: "dailymed_nlm_terms",
      snapshot_run_id: null,
      subjects: [
        { subject_type: "compound", subject_id: "trazodone" },
        { subject_type: "adverse_effect", subject_id: "labile_blood_pressure" }
      ]
    },
    {
      id: "opentargets:ENSG00000100030:MONDO:0002009",
      claim_type: "disease_association",
      claim_text: "Open Targets disease association metadata for a target.",
      evidence_source: "public_database",
      study_type: null,
      support_direction: null,
      source_db: "opentargets",
      source_record_id: "ENSG00000100030:MONDO:0002009",
      source_url: "https://platform.opentargets.org/target/ENSG00000100030",
      license_or_terms: "opentargets_cc0",
      snapshot_run_id: "2026-05-22T153000Z",
      subjects: [{ subject_type: "target", subject_id: "htr2a" }]
    }
  ],
  snapshot_timestamp: "2026-05-22T15:30:00Z"
};

describe("CompoundCard", () => {
  beforeEach(() => {
    vi.mocked(fetchCompound).mockResolvedValue(trazodoneDetail);
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("calls fetchCompound and renders detail sections with provenance", async () => {
    render(
      <MemoryRouter initialEntries={["/compounds/trazodone"]}>
        <Routes>
          <Route path="/compounds/:compoundId" element={<CompoundCard />} />
        </Routes>
      </MemoryRouter>
    );

    expect(fetchCompound).toHaveBeenCalledWith("trazodone");
    expect(await screen.findByRole("heading", { name: "Trazodone" })).toBeVisible();

    expect(screen.getByText("Desyrel")).toBeVisible();
    expect(screen.getByText("Oleptro")).toBeVisible();
    expect(screen.getByText("serotonin antagonist and reuptake inhibitor")).toBeVisible();
    expect(screen.getByText("Curated liability tags")).toBeVisible();
    expect(screen.getByText("Generic trazodone")).toBeVisible();
    expect(
      screen.getByText("HTR2A modulation is linked to downstream AMPAR plasticity signaling.")
    ).toBeVisible();
    expect(screen.getByText("Rodent behavioral assay showed a plasticity-linked response.")).toBeVisible();

    expect(screen.getByRole("heading", { name: "ChEMBL Activity" })).toBeVisible();
    expect(screen.getByRole("table", { name: "ChEMBL Activity" })).toBeVisible();
    expect(screen.getByRole("table", { name: "Clinical Programs" })).toBeVisible();
    expect(screen.getByText("Glutamate receptor ionotropic, NMDA 2B")).toBeVisible();
    expect(screen.getByText("500 nM")).toBeVisible();
    const chemblTable = screen.getByRole("table", { name: "ChEMBL Activity" });
    expect(within(chemblTable).getByText("CHEMBL_ACT_1")).toBeVisible();
    expect(within(chemblTable).getByRole("link", { name: "ChEMBL CHEMBL_ACT_1" })).toHaveAttribute(
      "href",
      "https://www.ebi.ac.uk/chembl/api/data/activity/CHEMBL_ACT_1"
    );

    expect(screen.getByRole("heading", { name: "ClinicalTrials.gov Records" })).toBeVisible();
    expect(screen.getByText("NCT00775203")).toBeVisible();
    expect(screen.getByText("Completed")).toHaveAttribute(
      "data-value",
      "COMPLETED"
    );

    expect(screen.getByRole("heading", { name: "PubMed Records" })).toBeVisible();
    expect(screen.getByText("Trazodone and synaptic plasticity")).toBeVisible();

    expect(screen.getByRole("heading", { name: "Open Targets Target-Disease Associations" })).toBeVisible();
    expect(screen.getByText("depressive disorder")).toBeVisible();

    expect(screen.getByRole("heading", { name: "Adverse Effects & Safety Evidence" })).toBeVisible();
    expect(
      screen.getByText(
        "Safety flags summarize source coverage in the bundled snapshot. Missing rows and reviewed-but-empty rows are not evidence of absence."
      )
    ).toBeVisible();
    const safetySection = screen.getByRole("region", { name: "Safety Flag Review" });
    expect(within(safetySection).getByRole("heading", { name: "Safety Flag Review", level: 3 })).toBeVisible();
    expect(within(safetySection).getByText("hERG, QT, or cardiovascular concern")).toBeVisible();
    expect(within(safetySection).getByText("Source-backed safety evidence")).toHaveAttribute(
      "data-value",
      "triggered"
    );
    expect(within(safetySection).getByText("No source-backed flag in snapshot")).toHaveAttribute(
      "data-value",
      "checked_not_triggered"
    );
    expect(within(safetySection).queryByText("triggered")).not.toBeInTheDocument();
    expect(within(safetySection).queryByText("checked_not_triggered")).not.toBeInTheDocument();

    expect(screen.getByText("labile blood pressure")).toBeVisible();
    expect(screen.getByText("Human drug label")).toHaveAttribute("data-value", "label_human");
    expect(screen.getByText("Acute")).toBeVisible();
    expect(screen.getByText("Warned")).toBeVisible();
    expect(screen.getAllByText("hERG, QT, or cardiovascular concern")).not.toHaveLength(0);
    expect(screen.getByRole("link", { name: "DailyMed ed3039d8-3d27-4b71-a4b0-812943c9457f" })).toBeVisible();
    expect(screen.getAllByText("DailyMed/NLM terms")).not.toHaveLength(0);
    expect(
      screen.getByText("Cardiovascular entries are source-triage records, not risk estimates.")
    ).toBeVisible();
    expect(screen.getByText("Arrhythmia / conduction")).toBeVisible();
    expect(screen.getByText("Not curated yet")).toHaveAttribute("data-value", "not_yet_curated");
    expect(
      screen.getByText("No curated rows in snapshot")
    ).toBeVisible();

    expect(screen.getByRole("heading", { name: "Source-Backed Evidence" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Compound-Linked Evidence" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Target-Level Context" })).toBeVisible();
    const compoundEvidenceTable = screen.getByRole("table", { name: "Compound-Linked Evidence" });
    expect(
      within(compoundEvidenceTable).getByText(
        "Cardiovascular monitoring is indicated as a safety consideration."
      )
    ).toBeVisible();
    expect(
      within(compoundEvidenceTable).queryByText(
        "Adverse-effect evidence record: labile blood pressure; source language: warned."
      )
    ).not.toBeInTheDocument();
    expect(
      within(compoundEvidenceTable).queryByText(
        "Open Targets disease association metadata for a target."
      )
    ).not.toBeInTheDocument();
    const targetContextTable = screen.getByRole("table", { name: "Target-Level Context" });
    expect(
      within(targetContextTable).getByText("Open Targets disease association metadata for a target.")
    ).toBeVisible();
    expect(within(targetContextTable).getByText("target:htr2a")).toBeVisible();
    expect(screen.getAllByRole("link", { name: /PubMed 36334766/i })).not.toHaveLength(0);
    expect(screen.getByRole("link", { name: /DOI 10.1016\/j.neuropharm.2022.109307/i })).toHaveAttribute(
      "href",
      "https://doi.org/10.1016/j.neuropharm.2022.109307"
    );
    expect(screen.getByText("Snapshot: 2026-05-22T15:30:00Z")).toBeVisible();
  });

  it("renders an error banner when fetchCompound rejects", async () => {
    vi.mocked(fetchCompound).mockRejectedValue(new Error("compound not found"));

    render(
      <MemoryRouter initialEntries={["/compounds/missing"]}>
        <Routes>
          <Route path="/compounds/:compoundId" element={<CompoundCard />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText("compound not found")).toBeVisible();
  });

  it("renders empty states for missing source sections", async () => {
    vi.mocked(fetchCompound).mockResolvedValue({
      ...trazodoneDetail,
      clinical_programs: [],
      assay_activities: [],
      trials: [],
      publications: [],
      disease_associations: [],
      adverse_effects: [],
      evidence_items: []
    });

    render(
      <MemoryRouter initialEntries={["/compounds/trazodone"]}>
        <Routes>
          <Route path="/compounds/:compoundId" element={<CompoundCard />} />
        </Routes>
      </MemoryRouter>
    );

    expect(
      await screen.findByText("No clinical program rows are present in this bundled snapshot.")
    ).toBeVisible();
    expect(screen.getByText("No ChEMBL activity records are present in this bundled snapshot.")).toBeVisible();
    expect(
      screen.getByText("No curated adverse-effect rows in this snapshot. This does not mean adverse effects are absent.")
    ).toBeVisible();
    expect(
      screen.getByText("No compound-linked source-backed evidence rows are linked to this compound.")
    ).toBeVisible();
    expect(screen.queryByRole("table", { name: "ChEMBL Activity" })).not.toBeInTheDocument();
  });

  it("does not render unsafe provenance URLs as clickable links", async () => {
    vi.mocked(fetchCompound).mockResolvedValue({
      ...trazodoneDetail,
      evidence_items: [
        {
          ...trazodoneDetail.evidence_items[0],
          source_url: "javascript:alert(1)"
        }
      ]
    });

    render(
      <MemoryRouter initialEntries={["/compounds/trazodone"]}>
        <Routes>
          <Route path="/compounds/:compoundId" element={<CompoundCard />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByRole("heading", { name: "Trazodone" })).toBeVisible();
    const evidenceTable = screen.getByRole("table", { name: "Compound-Linked Evidence" });
    expect(within(evidenceTable).getByRole("link", { name: /PubMed 36334766/i })).toHaveAttribute(
      "href",
      "https://pubmed.ncbi.nlm.nih.gov/36334766/"
    );
    expect(screen.getByRole("link", { name: /DOI 10.1016\/j.neuropharm.2022.109307/i })).toHaveAttribute(
      "href",
      "https://doi.org/10.1016/j.neuropharm.2022.109307"
    );
    expect(screen.getAllByRole("link").map((link) => link.getAttribute("href"))).not.toContain(
      "javascript:alert(1)"
    );
  });
});

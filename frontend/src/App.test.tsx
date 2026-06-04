import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import { fetchCompound, fetchCompounds } from "./api";
import type { CompoundDetail, CompoundSummary } from "./types";

vi.mock("./api", () => ({
  fetchCompound: vi.fn(),
  fetchCompounds: vi.fn()
}));

vi.mock("./markdown", () => ({
  methodologyMd: "# Mock Methodology\n\nEvidence taxonomy text.",
  safetyMd:
    "# Mock Safety Boundaries\n\nThis repository is an educational and portfolio project for public biomedical data integration.",
  sourcesMd: "# Mock Data Sources\n\nChEMBL source text."
}));

const compoundRows: CompoundSummary[] = [
  {
    id: "mirtazapine",
    name: "Mirtazapine",
    aliases: ["Remeron"],
    compound_class: "noradrenergic and specific serotonergic antidepressant",
    public_status: "approved drug",
    plasticity_relevance: "Enhances neurotrophin signaling linked to synaptic plasticity.",
    known_liability_tags: [],
    primary_targets: ["5-hydroxytryptamine receptor 2A"],
    clinical_programs: ["Generic mirtazapine"],
    clinical_status_badges: ["approved_use"],
    safety_summary: "triggered",
    latest_snapshot_timestamp: "2026-05-22T15:30:00Z"
  }
];

const mirtazapineDetail: CompoundDetail = {
  id: "mirtazapine",
  name: "Mirtazapine",
  aliases: ["Remeron"],
  compound_class: "noradrenergic and specific serotonergic antidepressant",
  public_status: "approved drug",
  plasticity_relevance: "Enhances neurotrophin signaling linked to synaptic plasticity.",
  known_liability_tags: [],
  target_links: [{ id: "htr2a", name: "5-hydroxytryptamine receptor 2A", aliases: [] }],
  clinical_programs: [
    {
      id: "generic-mirtazapine",
      name: "Generic mirtazapine",
      program_class: "approved medicine",
      public_status: "approved_use",
      notes: "Registry-backed program."
    }
  ],
  curated_claims: [
    {
      id: "mirtazapine-mechanism",
      claim_type: "mechanism",
      claim_text: "HTR2A antagonism is linked to downstream plasticity signaling.",
      evidence_source: "peer_reviewed_primary",
      study_type: "animal",
      support_direction: "supports",
      source_db: "pubmed",
      source_record_id: "36334766",
      source_url: "https://pubmed.ncbi.nlm.nih.gov/36334766/",
      pmid: "36334766",
      license_or_terms: "pubmed_nlm_terms",
      snapshot_run_id: "2026-05-22T153000Z",
      subjects: ["compound:mirtazapine"]
    }
  ],
  assay_activities: [],
  trials: [],
  publications: [],
  disease_associations: [],
  safety_states: [],
  adverse_effects: [],
  cardiovascular_summary: {
    categories: [],
    caveats_by_category: {},
    general_caveat: "No cardiovascular rows in this fixture."
  },
  evidence_items: [],
  snapshot_timestamp: "2026-05-22T15:30:00Z"
};

describe("App routes", () => {
  beforeEach(() => {
    vi.mocked(fetchCompounds).mockResolvedValue(compoundRows);
    vi.mocked(fetchCompound).mockResolvedValue(mirtazapineDetail);
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    window.history.replaceState(null, "", "/");
  });

  it("redirects / to /compounds", async () => {
    window.history.pushState(null, "", "/");

    render(<App />);

    expect(await screen.findByRole("link", { name: "Mirtazapine" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Compounds" })).toBeInTheDocument();
    expect(fetchCompounds).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(window.location.pathname).toBe("/compounds"));
  });

  it("renders the safety boundary on compound routes", async () => {
    window.history.pushState(null, "", "/compounds");

    const { unmount } = render(<App />);

    expect(
      await screen.findByText(/does not provide medical advice, dosing guidance/i)
    ).toBeInTheDocument();
    unmount();

    window.history.pushState(null, "", "/compounds/mirtazapine");
    render(<App />);

    expect(
      await screen.findByText(/does not provide medical advice, dosing guidance/i)
    ).toBeVisible();
    expect(await screen.findByRole("heading", { name: "Mirtazapine" })).toBeVisible();
  });

  it("renders source documentation from the imported markdown", async () => {
    window.history.pushState(null, "", "/sources");

    render(<App />);

    expect(await screen.findByRole("heading", { name: "Mock Data Sources" })).toBeVisible();
    expect(screen.getByText("ChEMBL source text.")).toBeVisible();
  });

  it("renders methodology documentation with safety boundaries", async () => {
    window.history.pushState(null, "", "/methodology");

    render(<App />);

    expect(await screen.findByRole("heading", { name: "Mock Methodology" })).toBeVisible();
    expect(screen.getByText("Evidence taxonomy text.")).toBeVisible();
    expect(screen.getByRole("heading", { name: "Mock Safety Boundaries" })).toBeVisible();
    expect(
      screen.getByText(
        "This repository is an educational and portfolio project for public biomedical data integration."
      )
    ).toBeVisible();
  });
});

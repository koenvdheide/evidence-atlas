import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fetchCompounds } from "../api";
import CompoundIndex from "./CompoundIndex";

vi.mock("../api", () => ({
  fetchCompounds: vi.fn()
}));

const rows = [
  {
    id: "mirtazapine",
    name: "Mirtazapine",
    aliases: ["Remeron"],
    compound_class: "noradrenergic and specific serotonergic antidepressant",
    public_status: "approved antidepressant",
    plasticity_relevance: "Peer-reviewed studies report mirtazapine-linked modulation.",
    known_liability_tags: [],
    primary_targets: ["5-hydroxytryptamine receptor 2A"],
    clinical_programs: [],
    clinical_status_badges: [],
    safety_summary: "unknown_or_not_ingested",
    latest_snapshot_timestamp: "2026-05-22T15:29:00Z",
    rank: 2,
    evidence_score: 42,
    safety_score: 7
  },
  {
    id: "trazodone",
    name: "Trazodone",
    aliases: ["Desyrel"],
    compound_class: "serotonin antagonist and reuptake inhibitor",
    public_status: "approved antidepressant",
    plasticity_relevance: "Public literature reports trazodone-associated changes.",
    known_liability_tags: ["hERG_QT_or_cardiovascular"],
    primary_targets: ["5-hydroxytryptamine receptor 2A"],
    clinical_programs: ["Generic trazodone"],
    clinical_status_badges: ["approved_use"],
    safety_summary: "triggered",
    latest_snapshot_timestamp: "2026-05-22T15:30:00Z",
    rank: 1,
    evidence_score: 99,
    safety_score: 12
  }
];

describe("CompoundIndex", () => {
  beforeEach(() => {
    vi.mocked(fetchCompounds).mockResolvedValue(rows);
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("calls fetchCompounds and renders alphabetical rows without ranking columns", async () => {
    render(
      <MemoryRouter>
        <CompoundIndex />
      </MemoryRouter>
    );

    expect(fetchCompounds).toHaveBeenCalledTimes(1);

    const bodyRows = await screen.findAllByRole("row");
    const dataRows = bodyRows.slice(1);

    expect(within(dataRows[0]).getByRole("link", { name: "Mirtazapine" })).toBeVisible();
    expect(within(dataRows[1]).getByRole("link", { name: "Trazodone" })).toBeVisible();
    expect(screen.queryByRole("columnheader", { name: /rank/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: /evidence score/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: /safety score/i })).not.toBeInTheDocument();
    expect(screen.queryByText("99")).not.toBeInTheDocument();
    expect(screen.queryByText("42")).not.toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Compounds" })).toBeVisible();
    expect(within(dataRows[0]).getByText("Not assessed in this snapshot")).toHaveAttribute(
      "data-value",
      "unknown_or_not_ingested"
    );
    expect(within(dataRows[1]).getByText("Source-backed safety evidence")).toHaveAttribute(
      "data-value",
      "triggered"
    );
  });

  it("renders an error banner when fetchCompounds rejects", async () => {
    vi.mocked(fetchCompounds).mockRejectedValue(new Error("API offline"));

    render(
      <MemoryRouter>
        <CompoundIndex />
      </MemoryRouter>
    );

    expect(await screen.findByText("API offline")).toBeVisible();
  });

  it("renders an empty state when the API returns no compounds", async () => {
    vi.mocked(fetchCompounds).mockResolvedValue([]);

    render(
      <MemoryRouter>
        <CompoundIndex />
      </MemoryRouter>
    );

    expect(await screen.findByText("No compound rows are available from the live API.")).toBeVisible();
    expect(screen.queryByRole("table", { name: "Compounds" })).not.toBeInTheDocument();
  });
});

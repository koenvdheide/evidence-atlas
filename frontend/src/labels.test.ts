import { describe, expect, it } from "vitest";

import {
  cardiovascularCategoryLabel,
  cardiovascularCoverageLabel,
  evidenceTierLabel,
  licenseOrTermsLabel,
  safetyFlagIdLabel,
  safetyStateLabel,
  statusLabel
} from "./labels";

describe("UI label mappings", () => {
  it("labels safety states as snapshot review states instead of safety verdicts", () => {
    expect(safetyStateLabel("triggered")).toBe("Source-backed safety evidence");
    expect(safetyStateLabel("checked_not_triggered")).toBe("No source-backed flag in snapshot");
    expect(safetyStateLabel("unknown_or_not_ingested")).toBe("Not assessed in this snapshot");
    expect(safetyStateLabel("new_server_state")).toBe("Unmapped safety state in snapshot");
  });

  it("labels adverse-effect evidence tiers without exposing raw enum values", () => {
    expect(evidenceTierLabel("label_human")).toBe("Human drug label");
    expect(evidenceTierLabel("preclinical_in_vivo")).toBe("Preclinical (animal)");
    expect(evidenceTierLabel("preclinical_in_vitro")).toBe("Preclinical (in vitro)");
    expect(evidenceTierLabel("review_only")).toBe("Review article");
  });

  it("labels cardiovascular coverage and category enums for readers", () => {
    expect(cardiovascularCoverageLabel("curated_records_present")).toBe("Curated rows present");
    expect(cardiovascularCoverageLabel("not_yet_curated")).toBe("Not curated yet");
    expect(cardiovascularCategoryLabel("5HT2B_valvulopathy")).toBe("5-HT2B / valvulopathy");
    expect(cardiovascularCategoryLabel("hERG_QT")).toBe("hERG / QT");
    expect(cardiovascularCategoryLabel("blood_pressure_heart_rate")).toBe(
      "Blood pressure / heart rate"
    );
  });

  it("labels source license terms without leaking storage keys", () => {
    expect(licenseOrTermsLabel("dailymed_nlm_terms")).toBe("DailyMed/NLM terms");
    expect(licenseOrTermsLabel("pubmed_nlm_terms")).toBe("PubMed/NLM terms");
  });

  it("labels trial and program statuses without relying on fallback casing", () => {
    expect(statusLabel("approved_use")).toBe("Approved use");
    expect(statusLabel("ACTIVE_NOT_RECRUITING")).toBe("Active, not recruiting");
    expect(statusLabel("RECRUITING")).toBe("Recruiting");
  });

  it("labels known safety flag ids when a denormalized flag label is absent", () => {
    expect(safetyFlagIdLabel("hERG_QT_or_cardiovascular")).toBe(
      "hERG, QT, or cardiovascular concern"
    );
    expect(safetyFlagIdLabel("5HT2B_cardiac_liability")).toBe("5-HT2B cardiac liability");
  });

  it("returns null labels for absent values", () => {
    expect(safetyStateLabel(null)).toBeNull();
    expect(evidenceTierLabel(undefined)).toBeNull();
    expect(licenseOrTermsLabel("")).toBeNull();
  });
});

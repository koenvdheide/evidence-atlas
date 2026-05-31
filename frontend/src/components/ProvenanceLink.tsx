import type { ProvenanceRecord } from "../types";
import { licenseOrTermsLabel } from "../labels";

type ProvenanceLinkProps = {
  item: ProvenanceRecord;
};

const sourceLabels: Record<string, string> = {
  chembl: "ChEMBL",
  clinicaltrials: "ClinicalTrials.gov",
  dailymed: "DailyMed",
  opentargets: "Open Targets",
  pubmed: "PubMed",
  unavailable_source: "Unavailable source"
};

function sourceLabel(sourceDb: string | null | undefined): string {
  if (!sourceDb) {
    return "Source";
  }
  return sourceLabels[sourceDb] ?? sourceDb;
}

function safeHttpUrl(value: string | null | undefined): string | null {
  if (!value) {
    return null;
  }

  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

export default function ProvenanceLink({ item }: ProvenanceLinkProps) {
  const links: Array<{ href: string; label: string }> = [];
  const sourceUrl = safeHttpUrl(item.source_url);

  if (item.pmid) {
    links.push({
      href: sourceUrl ?? `https://pubmed.ncbi.nlm.nih.gov/${item.pmid}/`,
      label: `PubMed ${item.pmid}`
    });
  }

  if (item.doi) {
    links.push({
      href: `https://doi.org/${item.doi}`,
      label: `DOI ${item.doi}`
    });
  }

  if (sourceUrl && !item.pmid) {
    const label = item.source_record_id
      ? `${sourceLabel(item.source_db)} ${item.source_record_id}`
      : sourceLabel(item.source_db);
    links.push({ href: sourceUrl, label });
  }

  if (links.length === 0 && item.source_record_id) {
    return (
      <span className="provenance">
        <span>{sourceLabel(item.source_db)}</span>
        <span>{item.source_record_id}</span>
        {item.license_or_terms ? <span>{licenseOrTermsLabel(item.license_or_terms)}</span> : null}
      </span>
    );
  }

  if (links.length === 0) {
    return <span className="muted">No source link</span>;
  }

  return (
    <span className="provenance">
      {links.map((link) => (
        <a key={`${link.href}-${link.label}`} href={link.href} rel="noreferrer" target="_blank">
          {link.label}
        </a>
      ))}
      {item.license_or_terms ? <span>{licenseOrTermsLabel(item.license_or_terms)}</span> : null}
    </span>
  );
}

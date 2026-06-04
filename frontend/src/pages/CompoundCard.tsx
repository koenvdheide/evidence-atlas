import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { fetchCompound } from "../api";
import Badge from "../components/Badge";
import ProvenanceLink from "../components/ProvenanceLink";
import {
  adverseEffectBodySystemLabel,
  adverseEffectCausalityLabel,
  adverseEffectTimeframeLabel,
  cardiovascularCategoryLabel,
  cardiovascularCoverageLabel,
  claimTypeLabel,
  evidenceTierLabel,
  safetyFlagIdLabel,
  safetyStateLabel,
  statusLabel,
  studyTypeLabel,
  supportDirectionLabel
} from "../labels";
import type {
  AdverseEffectRecord,
  AdverseEffectBodySystem,
  AssayActivity,
  CardiovascularSummary,
  CompoundDetail,
  CuratedClaim,
  DiseaseAssociation,
  EvidenceItem,
  EvidenceSubject,
  PublicationRecord,
  SafetyStateRecord,
  TargetLink,
  TrialRecord
} from "../types";

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; compound: CompoundDetail };

function joinList(values: string[] | undefined, emptyLabel = "Not present in bundled snapshot") {
  return values && values.length > 0 ? values.join(", ") : emptyLabel;
}

function targetName(target: TargetLink) {
  return target.name;
}

function targetId(target: TargetLink) {
  return target.id;
}

function valueWithUnit(value: string | number | null | undefined, unit: string | null | undefined) {
  if (value === null || value === undefined || value === "") {
    return "Not reported";
  }
  return unit ? `${value} ${unit}` : String(value);
}

function sourceRecordId(record: { source_record_id?: string | null }, fallback: string) {
  return record.source_record_id ?? fallback;
}

function subjectLabel(subject: EvidenceSubject) {
  if (typeof subject === "string") {
    return subject;
  }
  return `${subject.subject_type}:${subject.subject_id}`;
}

function subjectParts(subject: EvidenceSubject) {
  if (typeof subject !== "string") {
    return subject;
  }

  const separatorIndex = subject.indexOf(":");
  if (separatorIndex < 0) {
    return null;
  }

  return {
    subject_type: subject.slice(0, separatorIndex),
    subject_id: subject.slice(separatorIndex + 1)
  };
}

function hasSubject(item: EvidenceItem, subjectType: string, subjectId?: string) {
  return (
    item.subjects?.some((subject) => {
      const parts = subjectParts(subject);
      if (!parts || parts.subject_type !== subjectType) {
        return false;
      }
      return subjectId === undefined || parts.subject_id === subjectId;
    }) ?? false
  );
}

function isTargetLevelContext(item: EvidenceItem, compoundId: string) {
  return hasSubject(item, "target") && !hasSubject(item, "compound", compoundId);
}

const emptyCardiovascularSummary: CardiovascularSummary = {
  categories: [],
  caveats_by_category: {},
  general_caveat: "No cardiovascular coverage summary is present in this bundled snapshot."
};
const safetyCoverageNote =
  "Safety flags summarize source coverage in the bundled snapshot. Missing rows and reviewed-but-empty rows are not evidence of absence.";
const adverseEffectEmptyLabel =
  "No curated adverse-effect rows in this snapshot. This does not mean adverse effects are absent.";
const noCuratedRowsLabel = "No curated rows in snapshot";

function sectionId(prefix: string, label: string) {
  const safeLabel = label.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");
  return `${prefix}-${safeLabel || "group"}`;
}

function groupedAdverseEffects(adverseEffects: AdverseEffectRecord[]) {
  const groups = new Map<AdverseEffectBodySystem, AdverseEffectRecord[]>();

  adverseEffects.forEach((effect) => {
    const bodySystem = effect.body_system;
    const group = groups.get(bodySystem) ?? [];
    group.push(effect);
    groups.set(bodySystem, group);
  });

  return Array.from(groups.entries())
    .sort(([first], [second]) => first.localeCompare(second))
    .map(([bodySystem, records]) => ({ bodySystem, records }));
}

function EmptyState({ label }: { label: string }) {
  return <p className="empty-state">{label}</p>;
}

function ClaimTable({ claims }: { claims: CuratedClaim[] }) {
  return (
    <section className="data-panel" aria-labelledby="curated-claims-title">
      <h2 id="curated-claims-title">Curated Claims</h2>
      {claims.length === 0 ? (
        <EmptyState label="No curated mechanism, plasticity, subjective-effects, or behavioral-assay claims are present in this snapshot." />
      ) : (
        <div className="table-frame">
          <table>
            <caption className="sr-only">Curated Claims</caption>
            <thead>
              <tr>
                <th scope="col">Type</th>
                <th scope="col">Study</th>
                <th scope="col">Direction</th>
                <th scope="col">Claim</th>
                <th scope="col">Provenance</th>
              </tr>
            </thead>
            <tbody>
              {claims.map((claim) => (
                <tr key={claim.id}>
                  <td>
                    <Badge tone="source" rawValue={claim.claim_type}>
                      {claimTypeLabel(claim.claim_type)}
                    </Badge>
                  </td>
                  <td>
                    <Badge tone="study" rawValue={claim.study_type}>
                      {studyTypeLabel(claim.study_type)}
                    </Badge>
                  </td>
                  <td>
                    <Badge tone="support" rawValue={claim.support_direction}>
                      {supportDirectionLabel(claim.support_direction)}
                    </Badge>
                  </td>
                  <td>{claim.claim_text}</td>
                  <td>
                    <ProvenanceLink item={claim} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function ActivityTable({ activities }: { activities: AssayActivity[] }) {
  return (
    <section className="data-panel" aria-labelledby="chembl-title">
      <h2 id="chembl-title">ChEMBL Activity</h2>
      {activities.length === 0 ? (
        <EmptyState label="No ChEMBL activity records are present in this bundled snapshot." />
      ) : (
        <div className="table-frame">
          <table>
            <caption className="sr-only">ChEMBL Activity</caption>
            <thead>
              <tr>
                <th scope="col">Record</th>
                <th scope="col">Target</th>
                <th scope="col">Activity</th>
                <th scope="col">Assay</th>
                <th scope="col">Organism</th>
                <th scope="col">Document</th>
                <th scope="col">Provenance</th>
              </tr>
            </thead>
            <tbody>
              {activities.map((activity) => (
                <tr key={sourceRecordId(activity, activity.document_chembl_id ?? "chembl-record")}>
                  <td>{sourceRecordId(activity, "ChEMBL record")}</td>
                  <td>
                    <div>{activity.target_name ?? activity.target_chembl_id ?? "Unknown target"}</div>
                    <span className="muted">{activity.target_chembl_id}</span>
                  </td>
                  <td>
                    <div>{activity.standard_type ?? "Activity"}</div>
                    <span>{valueWithUnit(activity.standard_value, activity.standard_units)}</span>
                  </td>
                  <td>{activity.assay_type ?? "Not reported"}</td>
                  <td>{activity.organism ?? "Not reported"}</td>
                  <td>{activity.document_chembl_id ?? "Not reported"}</td>
                  <td>
                    <ProvenanceLink item={{ ...activity, source_db: activity.source_db ?? "chembl" }} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function TrialTable({ trials }: { trials: TrialRecord[] }) {
  return (
    <section className="data-panel" aria-labelledby="trials-title">
      <h2 id="trials-title">ClinicalTrials.gov Records</h2>
      {trials.length === 0 ? (
        <EmptyState label="No ClinicalTrials.gov records are present in this bundled snapshot." />
      ) : (
        <div className="table-frame">
          <table>
            <caption className="sr-only">ClinicalTrials.gov Records</caption>
            <thead>
              <tr>
                <th scope="col">NCT ID</th>
                <th scope="col">Phase</th>
                <th scope="col">Status</th>
                <th scope="col">Sponsor</th>
                <th scope="col">Conditions</th>
                <th scope="col">Interventions</th>
                <th scope="col">Provenance</th>
              </tr>
            </thead>
            <tbody>
              {trials.map((trial) => (
                <tr key={`${trial.compound_id ?? "compound"}-${trial.nct_id}`}>
                  <td>{trial.nct_id}</td>
                  <td>{trial.phase ?? "Not reported"}</td>
                  <td>
                    <Badge tone="status" rawValue={trial.overall_status}>
                      {statusLabel(trial.overall_status)}
                    </Badge>
                  </td>
                  <td>{trial.sponsor ?? "Not reported"}</td>
                  <td>{joinList(trial.conditions)}</td>
                  <td>{joinList(trial.interventions)}</td>
                  <td>
                    <ProvenanceLink item={{ ...trial, source_db: trial.source_db ?? "clinicaltrials" }} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function PublicationTable({ publications }: { publications: PublicationRecord[] }) {
  return (
    <section className="data-panel" aria-labelledby="pubmed-title">
      <h2 id="pubmed-title">PubMed Records</h2>
      {publications.length === 0 ? (
        <EmptyState label="No PubMed records are present in this bundled snapshot." />
      ) : (
        <div className="table-frame">
          <table>
            <caption className="sr-only">PubMed Records</caption>
            <thead>
              <tr>
                <th scope="col">PMID</th>
                <th scope="col">Title</th>
                <th scope="col">Journal</th>
                <th scope="col">Date</th>
                <th scope="col">Types</th>
                <th scope="col">Provenance</th>
              </tr>
            </thead>
            <tbody>
              {publications.map((publication) => (
                <tr key={`${publication.compound_id ?? "compound"}-${publication.pmid}`}>
                  <td>{publication.pmid}</td>
                  <td>{publication.title}</td>
                  <td>{publication.journal ?? "Not reported"}</td>
                  <td>{publication.publication_date ?? publication.publication_year ?? "Not reported"}</td>
                  <td>{joinList(publication.publication_types)}</td>
                  <td>
                    <ProvenanceLink item={{ ...publication, source_db: publication.source_db ?? "pubmed" }} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function DiseaseAssociationTable({ associations }: { associations: DiseaseAssociation[] }) {
  return (
    <section className="data-panel" aria-labelledby="opentargets-title">
      <h2 id="opentargets-title">Open Targets Target-Disease Associations</h2>
      {associations.length === 0 ? (
        <EmptyState label="No Open Targets disease association records are present in this bundled snapshot." />
      ) : (
        <div className="table-frame">
          <table>
            <caption className="sr-only">Open Targets Target-Disease Associations</caption>
            <thead>
              <tr>
                <th scope="col">Target</th>
                <th scope="col">Disease</th>
                <th scope="col">Source score</th>
                <th scope="col">Provenance</th>
              </tr>
            </thead>
            <tbody>
              {associations.map((association) => (
                <tr key={`${association.atlas_target_id ?? association.target_id}-${association.disease_id}`}>
                  <td>
                    <div>{association.atlas_target_id ?? association.target_id}</div>
                    <span className="muted">{association.target_id}</span>
                  </td>
                  <td>
                    <div>{association.disease_name}</div>
                    <span className="muted">{association.disease_id}</span>
                  </td>
                  <td>{association.score ?? "Not reported"}</td>
                  <td>
                    <ProvenanceLink
                      item={{ ...association, source_db: association.source_db ?? "opentargets" }}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function SafetyStates({ states }: { states: SafetyStateRecord[] }) {
  return (
    <section aria-labelledby="safety-title">
      <h3 id="safety-title">Safety Flag Review</h3>
      {states.length === 0 ? (
        <EmptyState label="No safety-state rows are present in this bundled snapshot." />
      ) : (
        <ul className="state-list">
          {states.map((state) => (
            <li key={state.flag_id}>
              <span>{state.label}</span>
              <Badge tone="safety" rawValue={state.state}>
                {safetyStateLabel(state.state)}
              </Badge>
              {state.evidence_item_ids.length > 0 ? (
                <span className="muted">{state.evidence_item_ids.join(", ")}</span>
              ) : (
                <span className="muted">No linked source row</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function parentFlagLabel(effect: AdverseEffectRecord) {
  return effect.safety_flag_label || safetyFlagIdLabel(effect.safety_flag_id) || "No linked safety flag";
}

function AdverseEffectsSection({
  safetyStates,
  adverseEffects,
  cardiovascularSummary
}: {
  safetyStates: SafetyStateRecord[];
  adverseEffects: AdverseEffectRecord[];
  cardiovascularSummary: CardiovascularSummary;
}) {
  const adverseEffectGroups = groupedAdverseEffects(adverseEffects);

  return (
    <section className="data-panel" aria-labelledby="adverse-effects-title">
      <h2 id="adverse-effects-title">Adverse Effects & Safety Evidence</h2>
      <p>{safetyCoverageNote}</p>
      <SafetyStates states={safetyStates} />

      {adverseEffects.length === 0 ? (
        <EmptyState label={adverseEffectEmptyLabel} />
      ) : (
        adverseEffectGroups.map((group) => {
          const headingId = sectionId("adverse-effects", group.bodySystem);
          const bodySystemLabel = adverseEffectBodySystemLabel(group.bodySystem);

          return (
            <section key={group.bodySystem} aria-labelledby={headingId}>
              <h3 id={headingId}>{bodySystemLabel}</h3>
              <div className="table-frame">
                <table>
                  <caption className="sr-only">Adverse effects: {bodySystemLabel}</caption>
                  <thead>
                    <tr>
                      <th scope="col">Effect</th>
                      <th scope="col">Timeframe</th>
                      <th scope="col">Evidence tier</th>
                      <th scope="col">Source framing</th>
                      <th scope="col">Linked safety flag</th>
                      <th scope="col">Provenance</th>
                    </tr>
                  </thead>
                  <tbody>
                    {group.records.map((effect) => (
                      <tr key={effect.evidence_item_id}>
                        <td>{effect.effect_term}</td>
                        <td>{adverseEffectTimeframeLabel(effect.timeframe)}</td>
                        <td>
                          <Badge tone="study" rawValue={effect.evidence_tier}>
                            {evidenceTierLabel(effect.evidence_tier)}
                          </Badge>
                        </td>
                        <td>{adverseEffectCausalityLabel(effect.causality_language)}</td>
                        <td>{parentFlagLabel(effect)}</td>
                        <td>
                          <ProvenanceLink item={effect} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          );
        })
      )}

      <section aria-labelledby="cardiovascular-coverage-title">
        <h3 id="cardiovascular-coverage-title">Cardiovascular Coverage</h3>
        <p>{cardiovascularSummary.general_caveat}</p>
        {cardiovascularSummary.categories.length === 0 ? (
          <EmptyState label="No cardiovascular coverage rows are present in this bundled snapshot." />
        ) : (
          <div className="table-frame">
            <table>
              <caption className="sr-only">Cardiovascular Coverage</caption>
              <thead>
                <tr>
                  <th scope="col">Category</th>
                  <th scope="col">Coverage</th>
                  <th scope="col">Records</th>
                  <th scope="col">Caveat</th>
                </tr>
              </thead>
              <tbody>
                {cardiovascularSummary.categories.map((category) => (
                  <tr key={category.category}>
                    <td>{cardiovascularCategoryLabel(category.category)}</td>
                    <td>
                      <Badge tone="neutral" rawValue={category.coverage}>
                        {cardiovascularCoverageLabel(category.coverage)}
                      </Badge>
                    </td>
                    <td>
                      {category.record_ids.length > 0
                        ? category.record_ids.join(", ")
                        : noCuratedRowsLabel}
                    </td>
                    <td>{cardiovascularSummary.caveats_by_category[category.category] ?? "No caveat"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </section>
  );
}

function EvidenceRowsTable({
  caption,
  items
}: {
  caption: string;
  items: EvidenceItem[];
}) {
  return (
    <div className="table-frame">
      <table>
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Type</th>
            <th scope="col">Study</th>
            <th scope="col">Direction</th>
            <th scope="col">Claim</th>
            <th scope="col">Subjects</th>
            <th scope="col">Snapshot</th>
            <th scope="col">Provenance</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              <td>
                <Badge tone="source" rawValue={item.claim_type}>
                  {claimTypeLabel(item.claim_type)}
                </Badge>
              </td>
              <td>
                <Badge tone="study" rawValue={item.study_type}>
                  {studyTypeLabel(item.study_type)}
                </Badge>
              </td>
              <td>
                <Badge tone="support" rawValue={item.support_direction}>
                  {supportDirectionLabel(item.support_direction)}
                </Badge>
              </td>
              <td>
                <div>{item.claim_text}</div>
                {item.claim_value ? (
                  <span className="muted">
                    Value: {valueWithUnit(item.claim_value, item.claim_unit)}
                  </span>
                ) : null}
              </td>
              <td>{item.subjects?.map(subjectLabel).join(", ") || "No subjects"}</td>
              <td>{item.snapshot_run_id ?? "Curated"}</td>
              <td>
                <ProvenanceLink item={item} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function EvidenceItemsTable({
  items,
  compoundId
}: {
  items: EvidenceItem[];
  compoundId: string;
}) {
  const nonAdverseItems = items.filter((item) => item.claim_type !== "adverse_effect");
  const targetContextItems = nonAdverseItems.filter((item) => isTargetLevelContext(item, compoundId));
  const compoundLinkedItems = nonAdverseItems.filter(
    (item) => !isTargetLevelContext(item, compoundId)
  );

  return (
    <section className="data-panel" aria-labelledby="evidence-title">
      <h2 id="evidence-title">Source-Backed Evidence</h2>

      <section aria-labelledby="compound-evidence-title">
        <h3 id="compound-evidence-title">Compound-Linked Evidence</h3>
        {compoundLinkedItems.length === 0 ? (
          <EmptyState label="No compound-linked source-backed evidence rows are linked to this compound." />
        ) : (
          <EvidenceRowsTable caption="Compound-Linked Evidence" items={compoundLinkedItems} />
        )}
      </section>

      <section aria-labelledby="target-context-title">
        <h3 id="target-context-title">Target-Level Context</h3>
        {targetContextItems.length === 0 ? (
          <EmptyState label="No target-level context rows are linked through this compound's target records." />
        ) : (
          <EvidenceRowsTable caption="Target-Level Context" items={targetContextItems} />
        )}
      </section>
    </section>
  );
}

export default function CompoundCard() {
  const { compoundId } = useParams();
  const [state, setState] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    let isCurrent = true;

    if (!compoundId) {
      setState({ status: "error", message: "Missing compound id" });
      return () => {
        isCurrent = false;
      };
    }

    setState({ status: "loading" });
    fetchCompound(compoundId)
      .then((compound) => {
        if (isCurrent) {
          setState({ status: "ready", compound });
        }
      })
      .catch((error: unknown) => {
        if (isCurrent) {
          setState({
            status: "error",
            message: error instanceof Error ? error.message : "Failed to fetch compound"
          });
        }
      });

    return () => {
      isCurrent = false;
    };
  }, [compoundId]);

  if (state.status === "loading") {
    return (
      <section className="content-wrap page-section">
        <Link className="back-link" to="/compounds">
          Back to compounds
        </Link>
        <p className="muted">Loading compound card...</p>
      </section>
    );
  }

  if (state.status === "error") {
    return (
      <section className="content-wrap page-section">
        <Link className="back-link" to="/compounds">
          Back to compounds
        </Link>
        <p className="error-text">{state.message}</p>
      </section>
    );
  }

  const compound = state.compound;
  const adverseEffects = compound.adverse_effects ?? [];
  const cardiovascularSummary = compound.cardiovascular_summary ?? emptyCardiovascularSummary;

  return (
    <div className="content-wrap page-section compound-card">
      <Link className="back-link" to="/compounds">
        Back to compounds
      </Link>

      <header className="compound-header">
        <div>
          <h1>{compound.name}</h1>
          <p className="lede">{compound.plasticity_relevance}</p>
        </div>
        <div className="snapshot-pill">Snapshot: {compound.snapshot_timestamp ?? "No snapshot"}</div>
      </header>

      <section className="identity-grid" aria-label="Compound identity">
        <div>
          <span className="field-label">Aliases</span>
          <div className="badge-list">
            {compound.aliases.length > 0 ? (
              compound.aliases.map((alias) => (
                <Badge key={alias} tone="neutral">
                  {alias}
                </Badge>
              ))
            ) : (
              <span className="muted">No aliases</span>
            )}
          </div>
        </div>
        <div>
          <span className="field-label">Compound class</span>
          <p>{compound.compound_class}</p>
        </div>
        <div>
          <span className="field-label">Public status</span>
          <p>{compound.public_status}</p>
        </div>
        <div>
          <span className="field-label">Curated liability tags</span>
          <div className="badge-list">
            {compound.known_liability_tags.length > 0 ? (
              compound.known_liability_tags.map((tag) => (
                <Badge key={tag} tone="safety" rawValue={tag}>
                  {safetyFlagIdLabel(tag)}
                </Badge>
              ))
            ) : (
              <span className="muted">No curated liability tags</span>
            )}
          </div>
        </div>
        <div>
          <span className="field-label">Target links</span>
          {compound.target_links.length > 0 ? (
            <ul className="compact-list">
              {compound.target_links.map((target) => (
                <li key={targetId(target)}>{targetName(target)}</li>
              ))}
            </ul>
          ) : (
            <p className="muted">No target records</p>
          )}
        </div>
      </section>

      <section className="data-panel" aria-labelledby="programs-title">
        <h2 id="programs-title">Clinical Programs</h2>
        {compound.clinical_programs.length === 0 ? (
          <EmptyState label="No clinical program rows are present in this bundled snapshot." />
        ) : (
          <div className="table-frame">
            <table>
              <caption className="sr-only">Clinical Programs</caption>
              <thead>
                <tr>
                  <th scope="col">Program</th>
                  <th scope="col">Class</th>
                  <th scope="col">Status</th>
                  <th scope="col">Notes</th>
                </tr>
              </thead>
              <tbody>
                {compound.clinical_programs.map((program) => (
                  <tr key={program.id}>
                    <td>{program.name}</td>
                    <td>{program.program_class ?? "Not reported"}</td>
                    <td>
                      <Badge tone="status" rawValue={program.public_status}>
                        {statusLabel(program.public_status)}
                      </Badge>
                    </td>
                    <td>{program.notes ?? "Not reported"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <ClaimTable claims={compound.curated_claims} />
      <ActivityTable activities={compound.assay_activities} />
      <TrialTable trials={compound.trials} />
      <PublicationTable publications={compound.publications} />
      <DiseaseAssociationTable associations={compound.disease_associations} />
      <AdverseEffectsSection
        safetyStates={compound.safety_states}
        adverseEffects={adverseEffects}
        cardiovascularSummary={cardiovascularSummary}
      />
      <EvidenceItemsTable items={compound.evidence_items} compoundId={compound.id} />
    </div>
  );
}

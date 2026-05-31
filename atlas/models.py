from sqlalchemy import Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Compound(Base):
    __tablename__ = "compound"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    aliases_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    compound_class: Mapped[str] = mapped_column(String, nullable=False)
    public_status: Mapped[str] = mapped_column(Text, nullable=False)
    plasticity_relevance: Mapped[str] = mapped_column(Text, nullable=False)
    known_liability_tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    profile_depth: Mapped[str] = mapped_column(String, nullable=False)
    identifier_unavailable_reason: Mapped[str | None] = mapped_column(String)
    source_urls_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")


class CompoundAlias(Base):
    __tablename__ = "compound_alias"

    compound_id: Mapped[str] = mapped_column(ForeignKey("compound.id"), primary_key=True)
    alias: Mapped[str] = mapped_column(String, primary_key=True)


class Target(Base):
    __tablename__ = "target"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    aliases_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    organism: Mapped[str] = mapped_column(String, nullable=False)
    target_class: Mapped[str | None] = mapped_column(String)
    notes: Mapped[str | None] = mapped_column(Text)
    source_urls_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")


class CompoundTargetLink(Base):
    __tablename__ = "compound_target_link"

    compound_id: Mapped[str] = mapped_column(ForeignKey("compound.id"), primary_key=True)
    target_id: Mapped[str] = mapped_column(ForeignKey("target.id"), primary_key=True)
    source: Mapped[str] = mapped_column(String, primary_key=True)
    snapshot_run_id: Mapped[str | None] = mapped_column(ForeignKey("snapshot_run.id"))


class ClinicalProgram(Base):
    __tablename__ = "clinical_program"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    compound_id: Mapped[str] = mapped_column(ForeignKey("compound.id"), nullable=False)
    program_class: Mapped[str] = mapped_column(String, nullable=False)
    public_status: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    source_urls_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")


class CompoundClinicalProgram(Base):
    __tablename__ = "compound_clinical_program"

    compound_id: Mapped[str] = mapped_column(ForeignKey("compound.id"), primary_key=True)
    clinical_program_id: Mapped[str] = mapped_column(
        ForeignKey("clinical_program.id"), primary_key=True
    )


class SafetyFlag(Base):
    __tablename__ = "safety_flag"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    label: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    safety_state_when_missing: Mapped[str] = mapped_column(String, nullable=False)
    source_urls_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")


class CompoundSafetyFlagCheck(Base):
    __tablename__ = "compound_safety_flag_check"

    compound_id: Mapped[str] = mapped_column(ForeignKey("compound.id"), primary_key=True)
    safety_flag_id: Mapped[str] = mapped_column(ForeignKey("safety_flag.id"), primary_key=True)
    state: Mapped[str] = mapped_column(String, nullable=False)
    evidence_item_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    notes: Mapped[str | None] = mapped_column(Text)


class SafetyState(Base):
    __tablename__ = "safety_state"

    compound_id: Mapped[str] = mapped_column(ForeignKey("compound.id"), primary_key=True)
    safety_flag_id: Mapped[str] = mapped_column(ForeignKey("safety_flag.id"), primary_key=True)
    state: Mapped[str] = mapped_column(String, nullable=False)
    evidence_item_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")


class SafetyCheckResult(Base):
    __tablename__ = "safety_check_result"

    compound_id: Mapped[str] = mapped_column(ForeignKey("compound.id"), primary_key=True)
    safety_flag_id: Mapped[str] = mapped_column(ForeignKey("safety_flag.id"), primary_key=True)
    state: Mapped[str] = mapped_column(String, nullable=False)
    evidence_item_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    notes: Mapped[str | None] = mapped_column(Text)


class AssayActivity(Base):
    __tablename__ = "assay_activity"

    source_record_id: Mapped[str] = mapped_column(String, primary_key=True)
    compound_id: Mapped[str] = mapped_column(ForeignKey("compound.id"), nullable=False)
    compound_name: Mapped[str | None] = mapped_column(String)
    chembl_molecule_id: Mapped[str | None] = mapped_column(String)
    target_id: Mapped[str | None] = mapped_column(ForeignKey("target.id"))
    target_chembl_id: Mapped[str] = mapped_column(String, nullable=False)
    target_name: Mapped[str | None] = mapped_column(String)
    standard_type: Mapped[str] = mapped_column(String, nullable=False)
    standard_value: Mapped[float] = mapped_column(Float, nullable=False)
    standard_units: Mapped[str | None] = mapped_column(String)
    assay_type: Mapped[str | None] = mapped_column(String)
    organism: Mapped[str | None] = mapped_column(String)
    confidence_score: Mapped[int | None] = mapped_column()
    document_chembl_id: Mapped[str | None] = mapped_column(String)
    snapshot_run_id: Mapped[str] = mapped_column(ForeignKey("snapshot_run.id"), nullable=False)


class Publication(Base):
    __tablename__ = "publication"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    source_db: Mapped[str] = mapped_column(String, nullable=False)
    source_record_id: Mapped[str] = mapped_column(String, nullable=False)
    snapshot_run_id: Mapped[str] = mapped_column(ForeignKey("snapshot_run.id"), nullable=False)
    pmid: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    journal: Mapped[str] = mapped_column(Text, nullable=False)
    publication_date: Mapped[str] = mapped_column(String, nullable=False)
    publication_year: Mapped[int] = mapped_column(nullable=False)
    publication_types_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    doi: Mapped[str | None] = mapped_column(String)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (UniqueConstraint("source_db", "source_record_id"),)


class PublicationCompound(Base):
    __tablename__ = "publication_compound"

    publication_id: Mapped[str] = mapped_column(ForeignKey("publication.id"), primary_key=True)
    compound_id: Mapped[str] = mapped_column(ForeignKey("compound.id"), primary_key=True)


class Trial(Base):
    __tablename__ = "trial"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    source_db: Mapped[str] = mapped_column(String, nullable=False)
    source_record_id: Mapped[str] = mapped_column(String, nullable=False)
    snapshot_run_id: Mapped[str] = mapped_column(ForeignKey("snapshot_run.id"), nullable=False)
    nct_id: Mapped[str] = mapped_column(String, nullable=False)
    phase: Mapped[str | None] = mapped_column(String)
    sponsor: Mapped[str | None] = mapped_column(Text)
    conditions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    interventions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    overall_status: Mapped[str | None] = mapped_column(String)
    last_update_date: Mapped[str | None] = mapped_column(String)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (UniqueConstraint("source_db", "source_record_id"),)


class TrialCompound(Base):
    __tablename__ = "trial_compound"

    trial_id: Mapped[str] = mapped_column(ForeignKey("trial.id"), primary_key=True)
    compound_id: Mapped[str] = mapped_column(ForeignKey("compound.id"), primary_key=True)


class DiseaseAssociation(Base):
    __tablename__ = "disease_association"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    source_db: Mapped[str] = mapped_column(String, nullable=False)
    source_record_id: Mapped[str] = mapped_column(String, nullable=False)
    snapshot_run_id: Mapped[str] = mapped_column(ForeignKey("snapshot_run.id"), nullable=False)
    target_id: Mapped[str] = mapped_column(String, nullable=False)
    disease_id: Mapped[str] = mapped_column(String, nullable=False)
    disease_name: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (UniqueConstraint("source_db", "source_record_id"),)


class DiseaseAssociationTarget(Base):
    __tablename__ = "disease_association_target"

    disease_association_id: Mapped[str] = mapped_column(
        ForeignKey("disease_association.id"), primary_key=True
    )
    atlas_target_id: Mapped[str] = mapped_column(ForeignKey("target.id"), primary_key=True)


class SnapshotRun(Base):
    __tablename__ = "snapshot_run"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    started_at: Mapped[str] = mapped_column(String, nullable=False)
    finished_at: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    tool_version: Mapped[str] = mapped_column(String, nullable=False)


class SnapshotManifest(Base):
    __tablename__ = "snapshot_manifest"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    snapshot_run_id: Mapped[str] = mapped_column(ForeignKey("snapshot_run.id"), nullable=False)
    source: Mapped[str] = mapped_column(String, nullable=False)
    manifest_path: Mapped[str] = mapped_column(Text, nullable=False)
    query_parameters_json: Mapped[str] = mapped_column(Text, nullable=False)
    retrieval_timestamp: Mapped[str] = mapped_column(String, nullable=False)
    source_version: Mapped[str] = mapped_column(String, nullable=False)
    record_count: Mapped[int] = mapped_column(nullable=False)

    __table_args__ = (UniqueConstraint("snapshot_run_id", "source"),)


class EvidenceItem(Base):
    __tablename__ = "evidence_item"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    claim_type: Mapped[str] = mapped_column(String, nullable=False)
    evidence_source: Mapped[str] = mapped_column(String, nullable=False)
    study_type: Mapped[str | None] = mapped_column(String)
    support_direction: Mapped[str | None] = mapped_column(String)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    claim_value: Mapped[str | None] = mapped_column(Text)
    claim_unit: Mapped[str | None] = mapped_column(String)
    curated_at: Mapped[str | None] = mapped_column(String)
    manual_curation_note: Mapped[str | None] = mapped_column(Text)
    source_db: Mapped[str] = mapped_column(String, nullable=False)
    source_record_id: Mapped[str | None] = mapped_column(String)
    retrieved_at: Mapped[str | None] = mapped_column(String)
    snapshot_run_id: Mapped[str | None] = mapped_column(ForeignKey("snapshot_run.id"))
    license_or_terms: Mapped[str | None] = mapped_column(String)
    source_unavailable_reason: Mapped[str | None] = mapped_column(String)
    source_url: Mapped[str | None] = mapped_column(Text)
    pmid: Mapped[str | None] = mapped_column(String)
    doi: Mapped[str | None] = mapped_column(String)
    claim_qualifiers_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class EvidenceSubject(Base):
    __tablename__ = "evidence_subject"

    evidence_item_id: Mapped[str] = mapped_column(ForeignKey("evidence_item.id"), primary_key=True)
    subject_type: Mapped[str] = mapped_column(String, primary_key=True)
    subject_id: Mapped[str] = mapped_column(String, primary_key=True)

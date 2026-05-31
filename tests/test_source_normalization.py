import json
from pathlib import Path

from atlas.ingest.clinicaltrials import parse_clinicaltrials_records
from atlas.ingest.opentargets import parse_opentargets_records
from atlas.ingest.pubmed import parse_pubmed_records


def test_parse_clinicaltrials_records_normalizes_expected_fixture_row() -> None:
    payload = json.loads(
        Path("tests/fixtures/clinicaltrials/vortioxetine.json").read_text(encoding="utf-8")
    )

    records = parse_clinicaltrials_records(payload, compound_id="vortioxetine")

    assert records[0].to_json_dict() == {
        "nct_id": "NCT02709655",
        "compound_id": "vortioxetine",
        "phase": "Phase 3",
        "sponsor": "H. Lundbeck A/S",
        "conditions": ["Depressive Disorder, Major"],
        "interventions": ["Vortioxetine 10 mg/day", "Vortioxetine 20 mg/day", "Fluoxetine 20mg/day", "Placebo"],
        "overall_status": "Completed",
        "last_update_date": "2022-09-22",
        "source_url": "https://clinicaltrials.gov/study/NCT02709655",
    }


def test_parse_clinicaltrials_records_filters_orders_and_caps_records() -> None:
    studies = [
        {
            "nct_id": f"NCT{index:08d}",
            "phase": "Phase 2",
            "sponsor": f"Sponsor {index}",
            "conditions": ["Condition"],
            "interventions": ["Vortioxetine"],
            "status": "Recruiting",
            "last_update": "2025-10-15",
            "url": f"https://clinicaltrials.gov/study/NCT{index:08d}",
        }
        for index in range(60, 0, -1)
    ]
    studies.extend(
        [
            {
                "phase": "Phase 2",
                "sponsor": "Missing ID",
                "conditions": ["Condition"],
                "interventions": ["Vortioxetine"],
                "status": "Recruiting",
                "last_update": "2025-10-15",
                "url": "https://clinicaltrials.gov/study/missing",
            },
            {"nct_id": "NCT99999999", "conditions": "not-a-list"},
        ]
    )

    records = parse_clinicaltrials_records({"studies": studies}, compound_id="vortioxetine")

    assert len(records) == 50
    assert [record.nct_id for record in records] == sorted(record.nct_id for record in records)
    assert "NCT99999999" not in {record.nct_id for record in records}


def test_parse_pubmed_records_normalizes_expected_fixture_row() -> None:
    payload = Path("tests/fixtures/pubmed/fluoxetine.xml").read_text(encoding="utf-8")

    records = parse_pubmed_records(payload, compound_id="fluoxetine")

    assert records[0].to_json_dict() == {
        "pmid": "18420937",
        "compound_id": "fluoxetine",
        "title": "The antidepressant fluoxetine restores plasticity in the adult visual cortex.",
        "journal": "Science (New York, N.Y.)",
        "publication_date": "2008",
        "publication_year": 2008,
        "publication_types": ["Journal Article", "Research Support, Non-U.S. Gov't"],
        "doi": "10.1126/science.1150516",
        "source_url": "https://pubmed.ncbi.nlm.nih.gov/18420937/",
    }


def test_parse_pubmed_records_filters_orders_and_caps_records() -> None:
    articles = "\n".join(
        f"""
        <PubmedArticle>
          <MedlineCitation>
            <PMID>{index}</PMID>
            <Article>
              <ArticleTitle>Title {index}</ArticleTitle>
              <Journal>
                <Title>Journal {index}</Title>
                <JournalIssue><PubDate><Year>{2024 - index % 3}</Year></PubDate></JournalIssue>
              </Journal>
              <PublicationTypeList><PublicationType>Journal Article</PublicationType></PublicationTypeList>
            </Article>
          </MedlineCitation>
          <PubmedData>
            <ArticleIdList>
              <ArticleId IdType="pubmed">{index}</ArticleId>
            </ArticleIdList>
          </PubmedData>
        </PubmedArticle>
        """
        for index in range(60, 0, -1)
    )
    payload = f"<PubmedArticleSet>{articles}<PubmedArticle /></PubmedArticleSet>"

    records = parse_pubmed_records(payload, compound_id="fluoxetine")

    sort_keys = [(record.publication_date, record.pmid) for record in records]
    assert len(records) == 50
    assert sort_keys == sorted(sort_keys)


def test_parse_opentargets_records_normalizes_expected_fixture_row() -> None:
    payload = json.loads(
        Path("tests/fixtures/opentargets/htr2a.json").read_text(encoding="utf-8")
    )

    records = parse_opentargets_records(payload)

    assert records[0].to_json_dict() == {
        "target_id": "ENSG00000102468",
        "disease_id": "MONDO_0002009",
        "disease_name": "major depressive disorder",
        "score": 0.7034,
        "source_url": "https://platform.opentargets.org/target/ENSG00000102468",
    }


def test_parse_opentargets_records_filters_orders_and_caps_records_without_score_sorting() -> None:
    associations = [
        {
            "target_id": f"ENSG{index % 5:011d}",
            "disease_id": f"EFO_{index:07d}",
            "disease_name": f"Disease {index}",
            "score": 1 / index,
            "source_url": f"https://platform.opentargets.org/evidence/{index}",
        }
        for index in range(30, 0, -1)
    ]
    associations.extend(
        [
            {
                "target_id": "ENSG_MISSING_SCORE",
                "disease_id": "EFO_MISSING_SCORE",
                "disease_name": "Missing score",
                "source_url": "https://platform.opentargets.org/evidence/missing-score",
            },
            {"target_id": "ENSG_BAD_SCORE", "disease_id": "EFO_BAD_SCORE", "score": "bad"},
        ]
    )

    records = parse_opentargets_records({"associations": associations})

    sort_keys = [(record.target_id, record.disease_id) for record in records]
    assert len(records) == 25
    assert sort_keys == sorted(sort_keys)
    assert [record.score for record in records] != sorted(
        (record.score for record in records), reverse=True
    )
    assert "ENSG_MISSING_SCORE" not in {record.target_id for record in records}


def test_parse_opentargets_records_skips_non_finite_scores() -> None:
    associations = [
        {
            "target_id": "ENSG_FINITE",
            "disease_id": "EFO_FINITE",
            "disease_name": "Finite score",
            "score": 0.5,
            "source_url": "https://platform.opentargets.org/evidence/finite",
        },
        {
            "target_id": "ENSG_NAN",
            "disease_id": "EFO_NAN",
            "disease_name": "NaN score",
            "score": "nan",
            "source_url": "https://platform.opentargets.org/evidence/nan",
        },
        {
            "target_id": "ENSG_INF",
            "disease_id": "EFO_INF",
            "disease_name": "Infinite score",
            "score": "inf",
            "source_url": "https://platform.opentargets.org/evidence/inf",
        },
    ]

    records = parse_opentargets_records({"associations": associations})

    assert [record.target_id for record in records] == ["ENSG_FINITE"]

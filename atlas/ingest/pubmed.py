from dataclasses import asdict, dataclass
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class PubMedRecord:
    pmid: str
    compound_id: str
    title: str
    journal: str
    publication_date: str
    publication_year: int
    publication_types: list[str]
    doi: str | None
    source_url: str

    def to_json_dict(self) -> dict[str, object]:
        return asdict(self)


def parse_pubmed_records(payload: str, compound_id: str) -> list[PubMedRecord]:
    root = ET.fromstring(payload)
    records: list[PubMedRecord] = []

    for article in root.findall(".//PubmedArticle"):
        pmid = _text_or_none(article.find("./MedlineCitation/PMID"))
        title = _text_or_none(article.find("./MedlineCitation/Article/ArticleTitle"))
        journal = _text_or_none(article.find("./MedlineCitation/Article/Journal/Title"))
        publication_date, publication_year = _publication_date(article)
        if (
            pmid is None
            or title is None
            or journal is None
            or publication_date is None
            or publication_year is None
        ):
            continue

        ids = _article_ids(article)
        source_url = ids.get("url") or f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
        records.append(
            PubMedRecord(
                pmid=pmid,
                compound_id=compound_id,
                title=title,
                journal=journal,
                publication_date=publication_date,
                publication_year=publication_year,
                publication_types=[
                    publication_type
                    for publication_type in (
                        _text_or_none(node)
                        for node in article.findall(
                            "./MedlineCitation/Article/PublicationTypeList/PublicationType"
                        )
                    )
                    if publication_type is not None
                ],
                doi=ids.get("doi"),
                source_url=source_url,
            )
        )

    return sorted(records, key=lambda record: (record.publication_date, record.pmid))[:50]


def _text_or_none(element: ET.Element | None) -> str | None:
    if element is None or element.text is None:
        return None
    text = element.text.strip()
    return text or None


def _publication_date(article: ET.Element) -> tuple[str | None, int | None]:
    pub_date = article.find("./MedlineCitation/Article/Journal/JournalIssue/PubDate")
    if pub_date is None:
        return None, None
    year = _text_or_none(pub_date.find("Year"))
    if year is None:
        return None, None
    try:
        publication_year = int(year)
    except ValueError:
        return None, None

    month = _text_or_none(pub_date.find("Month"))
    day = _text_or_none(pub_date.find("Day"))
    publication_date = year
    if month is not None:
        publication_date = f"{publication_date}-{month}"
    if day is not None:
        publication_date = f"{publication_date}-{day}"
    return publication_date, publication_year


def _article_ids(article: ET.Element) -> dict[str, str]:
    ids: dict[str, str] = {}
    for article_id in article.findall("./PubmedData/ArticleIdList/ArticleId"):
        id_type = article_id.attrib.get("IdType")
        text = _text_or_none(article_id)
        if id_type is not None and text is not None:
            ids[id_type] = text
    return ids

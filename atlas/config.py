from pathlib import Path
from typing import Final

ROOT = Path(__file__).resolve().parents[1]
CURATION_DIR = ROOT / "curation"
DATA_DIR = ROOT / "data"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
CANDIDATE_DIR = DATA_DIR / "candidates" / "adverse-effects"
DISCOVERY_DIR = DATA_DIR / "candidates" / "discovery"
FIXTURE_DIR = ROOT / "tests" / "fixtures"
SQLITE_PATH = DATA_DIR / "atlas.sqlite"
SQLITE_URL = f"sqlite:///{SQLITE_PATH}"
SNAPSHOT_RUN_ID: Final[str] = "2026-05-22T153000Z"

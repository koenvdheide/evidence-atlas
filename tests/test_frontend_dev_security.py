import json
import re
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_local_frontend_dev_binds_loopback_only() -> None:
    package = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))

    assert package["scripts"]["dev"] == "vite --host 127.0.0.1"


def test_vite_fs_allow_is_limited_to_docs() -> None:
    config = (ROOT / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
    normalized = re.sub(r"\s+", "", config)

    assert 'allow:[".."]' not in normalized
    assert 'allow:[".","../docs"]' in normalized


def test_docker_compose_overrides_frontend_dev_host() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))

    command = compose["services"]["frontend"]["command"]
    assert "npm ci" in command
    assert "vite --host 0.0.0.0" in command
    assert "npm run dev" not in command

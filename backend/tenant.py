"""Per-rescue settings.

Everything that names a rescue or its ambassador lives in tenants/<name>/:
  tenant.json  — names, wording, colors (shared with the frontend)
  persona.md   — who the ambassador is, for the system prompt
  images/      — logo.png and avatar.png (frontend only)

TENANT picks the folder (default "serc"). TENANTS_DIR overrides where the
folders live; by default it is the repo's top-level tenants/ directory.
"""

import json
import os
import re
from pathlib import Path

from prompt_template import SYSTEM_PROMPT_TEMPLATE

_DEFAULT_DIR = Path(__file__).resolve().parent.parent / "tenants"


def tenants_dir() -> Path:
    return Path(os.environ.get("TENANTS_DIR") or _DEFAULT_DIR)


def load_tenant(name: str | None = None) -> dict:
    name = name or os.environ.get("TENANT") or "serc"
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        raise ValueError(f"Invalid tenant name: {name!r}")
    folder = tenants_dir() / name
    config = json.loads((folder / "tenant.json").read_text(encoding="utf-8"))
    config["persona"] = (folder / "persona.md").read_text(encoding="utf-8").strip()
    return config


def build_system_prompt(config: dict) -> str:
    """Fill the shared template. A missing setting raises KeyError at startup."""
    return SYSTEM_PROMPT_TEMPLATE.format_map({
        "persona": config["persona"],
        "org_short": config["organization"]["short_name"],
        "region": config["organization"]["region"],
        **{k: config["assistant"][k] for k in (
            "animals", "mixed_question_example", "no_answer_reply", "off_topic_reply",
            "audience_rule", "species_id_example", "multi_topic_example", "follow_up_example",
        )},
    })

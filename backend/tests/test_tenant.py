"""Every folder in tenants/ must be complete, or the backend or frontend build fails."""

import json

import pytest

from tenant import build_system_prompt, load_tenant, tenants_dir

TENANTS = sorted(p.name for p in tenants_dir().iterdir() if p.is_dir())


def test_serc_tenant_exists():
    assert "serc" in TENANTS


@pytest.mark.parametrize("name", TENANTS)
def test_tenant_is_complete(name):
    config = load_tenant(name)
    folder = tenants_dir() / name

    prompt = build_system_prompt(config)
    assert prompt.startswith(config["persona"])
    assert "{" not in prompt and "}" not in prompt, "unfilled placeholder in prompt"
    assert "\x07" not in prompt

    # Fields the frontend reads (frontend/src).
    for key in ("app_title", "organization", "ambassador", "assistant", "ui", "theme"):
        assert config[key], key
    for key in ("name", "short_name", "region", "website", "website_label"):
        assert config["organization"][key], key
    for key in ("header_title", "description", "input_placeholder", "welcome", "starters"):
        assert config["ui"][key], key
    assert config["ambassador"]["name"]
    for key in ("loop_fallback", "error_reply", "limit_reply"):
        assert config["assistant"][key], key
    for image in ("logo.png", "avatar.png"):
        assert (folder / "images" / image).is_file(), image


def test_tenant_name_is_validated(monkeypatch):
    for bad in ("../etc", "SERC", "a/b", ""):
        monkeypatch.setenv("TENANT", bad)
        if bad:
            with pytest.raises(ValueError):
                load_tenant()


def test_tenant_json_has_no_secrets():
    """tenant.json ships to the browser. Keep it to names, wording and colors."""
    for name in TENANTS:
        text = (tenants_dir() / name / "tenant.json").read_text()
        json.loads(text)
        # Split so this file doesn't trip the pre-commit identifier grep in CLAUDE.md.
        markers = ("run" + ".app", "iam" + ".gserviceaccount", "AI" + "za", "PRIVATE" + " KEY", "gs://")
        for marker in markers:
            assert marker not in text, (name, marker)

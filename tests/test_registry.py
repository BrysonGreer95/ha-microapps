"""Finding and validating micro apps on disk."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.microapps.registry import ManifestError, parse_manifest, resolve_file, scan


def make_app(folder: Path, **overrides) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text("<p>hi</p>")
    (folder / "icon.svg").write_text("<svg/>")
    manifest = {
        "manifest_version": 1,
        "id": "demo",
        "name": "Demo",
        "version": "1.0.0",
        "icon": "icon.svg",
        "permissions": {"entities": ["light.*"]},
    }
    manifest.update(overrides)
    (folder / "manifest.json").write_text(json.dumps(manifest))
    return folder


def test_finds_folder_and_bundled_apps(tmp_path: Path) -> None:
    make_app(tmp_path / "microapps" / "demo")
    make_app(
        tmp_path / "custom_components" / "aidot_plus" / "microapp",
        id="eave-lights",
        name="Eave Lights",
    )
    apps = scan(tmp_path)
    assert set(apps) == {"demo", "eave-lights"}
    assert apps["demo"].source == "folder"
    assert apps["eave-lights"].source == "integration:aidot_plus"
    assert apps["eave-lights"].as_dict(frozenset())["url"] == "/microapps/eave-lights/index.html"


def test_folder_app_replaces_bundled_one(tmp_path: Path) -> None:
    make_app(tmp_path / "custom_components" / "x" / "microapp", version="1.0.0")
    make_app(tmp_path / "microapps" / "mine", version="2.0.0")
    assert scan(tmp_path)["demo"].version == "2.0.0"


def test_bad_manifests_are_skipped(tmp_path: Path) -> None:
    make_app(tmp_path / "microapps" / "good")
    make_app(tmp_path / "microapps" / "bad-id", id="Bad_ID")
    make_app(tmp_path / "microapps" / "bad-entry", id="bad-entry", entry="../secrets.yaml")
    make_app(tmp_path / "microapps" / "bad-perm", id="bad-perm", permissions={"admin": ["*"]})
    (tmp_path / "microapps" / "not-json").mkdir()
    (tmp_path / "microapps" / "not-json" / "manifest.json").write_text("{")
    assert set(scan(tmp_path)) == {"demo"}


def test_missing_integrations_mark_unavailable(tmp_path: Path) -> None:
    make_app(tmp_path / "microapps" / "demo", requires={"integrations": ["aidot_plus", "light"]})
    item = scan(tmp_path)["demo"].as_dict(frozenset({"light"}))
    assert (item["available"], item["missing"]) == (False, ["aidot_plus"])
    assert item["permissions"] == {"entities": ["light.*"], "services": [], "websocket": []}


@pytest.mark.parametrize(
    "overrides",
    [
        {"manifest_version": 2},
        {"name": ""},
        {"name": "x" * 41},
        {"entry": "missing.html"},
        {"entry": "/etc/passwd"},
        {"icon": "nope.svg"},
        {"permissions": {"services": "light.turn_on"}},
        {"requires": {"integrations": [1]}},
    ],
)
def test_parse_rejects(tmp_path: Path, overrides: dict) -> None:
    folder = make_app(tmp_path / "a", **overrides)
    with pytest.raises(ManifestError):
        parse_manifest(folder, json.loads((folder / "manifest.json").read_text()), "folder")


def test_resolve_file_stays_inside_the_app(tmp_path: Path) -> None:
    make_app(tmp_path / "microapps" / "demo")
    (tmp_path / "secrets.yaml").write_text("token: x")
    (tmp_path / "microapps" / "demo" / ".hidden").write_text("x")
    app = scan(tmp_path)["demo"]
    assert resolve_file(app, "index.html") == app.path / "index.html"
    assert resolve_file(app, "") == app.path / "index.html"
    for bad in ("../../secrets.yaml", "/etc/passwd", ".hidden", "sub/../../x", "missing.js"):
        assert resolve_file(app, bad) is None


def test_symlink_out_of_the_app_is_refused(tmp_path: Path) -> None:
    make_app(tmp_path / "microapps" / "demo")
    (tmp_path / "secrets.yaml").write_text("token: x")
    (tmp_path / "microapps" / "demo" / "link.txt").symlink_to(tmp_path / "secrets.yaml")
    assert resolve_file(scan(tmp_path)["demo"], "link.txt") is None

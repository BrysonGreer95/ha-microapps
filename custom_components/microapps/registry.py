"""Find micro apps on disk and read their manifests.

No Home Assistant imports, so it's quick to test and safe to run in an executor.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
from pathlib import Path, PurePosixPath
import re
from typing import Any

_LOGGER = logging.getLogger(__name__)

MANIFEST = "manifest.json"
APPS_FOLDER = "microapps"
BUNDLED_FOLDER = "microapp"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")
PERMISSION_KEYS = ("entities", "services", "websocket")
MAX_PATTERNS = 100


class ManifestError(ValueError):
    """A manifest that doesn't follow the spec."""


@dataclass(frozen=True)
class MicroApp:
    """One installed micro app."""

    id: str
    name: str
    version: str
    path: Path
    source: str
    entry: str = "index.html"
    description: str = ""
    icon: str | None = None
    requires: tuple[str, ...] = ()
    permissions: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def as_dict(self, loaded: set[str] | frozenset[str]) -> dict[str, Any]:
        """The shape microapps/list returns."""
        missing = [domain for domain in self.requires if domain not in loaded]
        return {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "url": f"/microapps/{self.id}/{self.entry}",
            "icon_url": f"/microapps/{self.id}/{self.icon}" if self.icon else None,
            "permissions": {key: list(self.permissions.get(key, ())) for key in PERMISSION_KEYS},
            "available": not missing,
            "missing": missing,
            "source": self.source,
        }


def _text(data: dict[str, Any], key: str, limit: int, required: bool = True) -> str:
    value = data.get(key)
    if value is None and not required:
        return ""
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"'{key}' must be a non-empty string")
    if len(value) > limit:
        raise ManifestError(f"'{key}' is longer than {limit} characters")
    return value.strip()


def _relative_file(folder: Path, value: Any, key: str) -> str:
    if not isinstance(value, str) or not value:
        raise ManifestError(f"'{key}' must be a file path")
    rel = PurePosixPath(value)
    if rel.is_absolute() or ".." in rel.parts or "\\" in value:
        raise ManifestError(f"'{key}' must stay inside the app folder")
    if not (folder / rel).is_file():
        raise ManifestError(f"'{key}' file {value} doesn't exist")
    return str(rel)


def _patterns(value: Any, key: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or len(value) > MAX_PATTERNS:
        raise ManifestError(f"'permissions.{key}' must be a list of up to {MAX_PATTERNS}")
    out = []
    for item in value:
        if not isinstance(item, str) or not item or len(item) > 200:
            raise ManifestError(f"'permissions.{key}' has a bad entry: {item!r}")
        out.append(item)
    return tuple(out)


def parse_manifest(folder: Path, data: Any, source: str) -> MicroApp:
    """Validate a manifest dict and build the MicroApp."""
    if not isinstance(data, dict):
        raise ManifestError("manifest must be a JSON object")
    if data.get("manifest_version") != 1:
        raise ManifestError("'manifest_version' must be 1")
    app_id = data.get("id")
    if not isinstance(app_id, str) or not ID_RE.match(app_id):
        raise ManifestError("'id' must be 2-40 lowercase letters, digits or dashes")

    requires = data.get("requires") or {}
    if not isinstance(requires, dict):
        raise ManifestError("'requires' must be an object")
    integrations = requires.get("integrations") or []
    if not isinstance(integrations, list) or not all(
        isinstance(item, str) and item for item in integrations
    ):
        raise ManifestError("'requires.integrations' must be a list of domains")

    permissions = data.get("permissions") or {}
    if not isinstance(permissions, dict):
        raise ManifestError("'permissions' must be an object")
    unknown = set(permissions) - set(PERMISSION_KEYS)
    if unknown:
        raise ManifestError(f"unknown permission keys: {', '.join(sorted(unknown))}")

    return MicroApp(
        id=app_id,
        name=_text(data, "name", 40),
        version=_text(data, "version", 20),
        description=_text(data, "description", 120, required=False),
        entry=_relative_file(folder, data.get("entry", "index.html"), "entry"),
        icon=_relative_file(folder, data["icon"], "icon") if data.get("icon") else None,
        requires=tuple(integrations),
        permissions={key: _patterns(permissions.get(key), key) for key in PERMISSION_KEYS},
        path=folder.resolve(),
        source=source,
    )


def load_folder(folder: Path, source: str) -> MicroApp | None:
    """Read one app folder; log and skip it if the manifest is bad."""
    manifest = folder / MANIFEST
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        return parse_manifest(folder, data, source)
    except (OSError, ValueError) as err:
        _LOGGER.warning("Skipping micro app in %s: %s", folder, err)
        return None


def scan(config_dir: Path) -> dict[str, MicroApp]:
    """Every micro app under /config/microapps and custom_components/*/microapp."""
    found: dict[str, MicroApp] = {}

    bundled_root = config_dir / "custom_components"
    if bundled_root.is_dir():
        for integration in sorted(bundled_root.iterdir()):
            folder = integration / BUNDLED_FOLDER
            if (folder / MANIFEST).is_file() and (
                app := load_folder(folder, f"integration:{integration.name}")
            ):
                if app.id in found:
                    _LOGGER.warning(
                        "Micro app id %s is used twice; keeping %s", app.id, found[app.id].path
                    )
                    continue
                found[app.id] = app

    apps_root = config_dir / APPS_FOLDER
    if apps_root.is_dir():
        for folder in sorted(apps_root.iterdir()):
            if folder.name.startswith(".") or not (folder / MANIFEST).is_file():
                continue
            if app := load_folder(folder, "folder"):
                if app.id in found and found[app.id].source == "folder":
                    _LOGGER.warning(
                        "Micro app id %s is used twice; keeping %s", app.id, found[app.id].path
                    )
                    continue
                found[app.id] = app  # a folder app replaces a bundled one

    return found


def resolve_file(app: MicroApp, request_path: str) -> Path | None:
    """The file to serve for a request path, or None if it isn't inside the app."""
    rel = PurePosixPath(request_path or app.entry)
    if rel.is_absolute() or any(part in ("..", "") or part.startswith(".") for part in rel.parts):
        return None
    target = (app.path / rel).resolve()
    try:
        target.relative_to(app.path)
    except ValueError:
        return None
    return target if target.is_file() else None

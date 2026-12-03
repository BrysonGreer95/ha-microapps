"""Micro Apps: small web apps that run inside a host app and use Home Assistant through it.

This integration finds installed micro apps, serves their files and lists them.
Spec: https://github.com/BrysonGreer95/ha-microapps/blob/main/docs/spec.md
"""

from __future__ import annotations

from pathlib import Path
import time
from typing import Any

from aiohttp import web
from homeassistant.components import websocket_api
from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
import voluptuous as vol

from .registry import MicroApp, resolve_file, scan

DOMAIN = "microapps"
SDK_ID = "_sdk"
SDK_DIR = Path(__file__).parent / "sdk"

# Opening an app requests several files at once; one scan covers them.
SCAN_TTL = 5.0

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# Sandboxed frames have an opaque origin and load module scripts in CORS mode, so files need
# Access-Control-Allow-Origin. They are public anyway (see the spec's Serving section).
FILE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Content-Type-Options": "nosniff",
    "Access-Control-Allow-Origin": "*",
}


class MicroAppsRegistry:
    """Cached view of the installed micro apps."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start with nothing scanned."""
        self.hass = hass
        self._apps: dict[str, MicroApp] = {}
        self._scanned_at: float | None = None

    async def async_apps(self, fresh: bool = False) -> dict[str, MicroApp]:
        """Installed apps, rescanned when stale or asked for."""
        now = time.monotonic()
        if fresh or self._scanned_at is None or now - self._scanned_at > SCAN_TTL:
            self._apps = await self.hass.async_add_executor_job(
                scan, Path(self.hass.config.config_dir)
            )
            self._scanned_at = now
        return self._apps


class MicroAppFileView(HomeAssistantView):
    """Serve micro app files. No auth: iframes and web views can't send a token."""

    url = "/microapps/{app_id}/{path:.*}"
    name = "microapps:file"
    requires_auth = False

    def __init__(self, registry: MicroAppsRegistry) -> None:
        """Serve from this registry."""
        self.registry = registry

    async def get(self, request: web.Request, app_id: str, path: str) -> web.StreamResponse:
        """Return one file, or 404."""
        if app_id == SDK_ID:
            target = await self.registry.hass.async_add_executor_job(_sdk_file, path)
        else:
            app = (await self.registry.async_apps()).get(app_id)
            target = (
                await self.registry.hass.async_add_executor_job(resolve_file, app, path)
                if app
                else None
            )
        if target is None:
            raise web.HTTPNotFound
        return web.FileResponse(target, headers=FILE_HEADERS)


def _sdk_file(path: str) -> Path | None:
    target = (SDK_DIR / path).resolve()
    if target.parent != SDK_DIR.resolve() or not target.is_file():
        return None
    return target


@websocket_api.websocket_command({vol.Required("type"): "microapps/list"})
@websocket_api.async_response
async def ws_list(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """List installed micro apps. Any signed-in user."""
    registry: MicroAppsRegistry = hass.data[DOMAIN]
    apps = await registry.async_apps(fresh=True)
    loaded = frozenset(hass.config.components)
    result = sorted((app.as_dict(loaded) for app in apps.values()), key=lambda a: a["name"].lower())
    connection.send_result(msg["id"], result)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Nothing until the config entry loads."""
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Register the file view and the websocket command once."""
    if DOMAIN not in hass.data:
        registry = hass.data[DOMAIN] = MicroAppsRegistry(hass)
        hass.http.register_view(MicroAppFileView(registry))
        websocket_api.async_register_command(hass, ws_list)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Leave the view in place; Home Assistant can't remove it."""
    return True

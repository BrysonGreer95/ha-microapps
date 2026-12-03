"""The file view and microapps/list."""

from __future__ import annotations

from pathlib import Path

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .test_registry import make_app


async def setup(hass: HomeAssistant, tmp_path: Path) -> None:
    hass.config.config_dir = str(tmp_path)
    entry = MockConfigEntry(domain="microapps")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_serves_files_without_auth_and_no_cache(hass, hass_client_no_auth, tmp_path) -> None:
    make_app(tmp_path / "microapps" / "demo")
    await setup(hass, tmp_path)
    client = await hass_client_no_auth()

    resp = await client.get("/microapps/demo/index.html")
    assert resp.status == 200
    assert await resp.text() == "<p>hi</p>"
    assert resp.headers["Cache-Control"] == "no-cache"
    assert resp.headers["Access-Control-Allow-Origin"] == "*"
    etag = resp.headers["ETag"]

    again = await client.get("/microapps/demo/index.html", headers={"If-None-Match": etag})
    assert again.status == 304


async def test_refuses_paths_outside_the_app(hass, hass_client_no_auth, tmp_path) -> None:
    make_app(tmp_path / "microapps" / "demo")
    (tmp_path / "secrets.yaml").write_text("token: x")
    await setup(hass, tmp_path)
    client = await hass_client_no_auth()
    for path in (
        "/microapps/demo/..%2F..%2Fsecrets.yaml",
        "/microapps/nope/index.html",
        "/microapps/demo/missing.js",
    ):
        # Home Assistant's own filter answers 400 for encoded traversal; we answer 404.
        assert (await client.get(path)).status in (400, 404), path


async def test_serves_the_sdk(hass, hass_client_no_auth, tmp_path) -> None:
    await setup(hass, tmp_path)
    resp = await (await hass_client_no_auth()).get("/microapps/_sdk/microapps-sdk.js")
    assert resp.status == 200
    assert "export async function connect" in await resp.text()
    assert "javascript" in resp.headers["Content-Type"]
    assert (await (await hass_client_no_auth()).get("/microapps/_sdk/../__init__.py")).status == 404


async def test_list_works_for_non_admin_users(
    hass, hass_ws_client, hass_read_only_access_token, tmp_path
) -> None:
    make_app(tmp_path / "microapps" / "zeta", id="zeta", name="Zeta")
    make_app(
        tmp_path / "microapps" / "alpha",
        id="alpha",
        name="Alpha",
        requires={"integrations": ["aidot_plus"]},
    )
    await setup(hass, tmp_path)
    client = await hass_ws_client(hass, access_token=hass_read_only_access_token)

    await client.send_json({"id": 1, "type": "microapps/list"})
    msg = await client.receive_json()

    assert msg["success"]
    assert [a["id"] for a in msg["result"]] == ["alpha", "zeta"]
    assert msg["result"][0]["available"] is False
    assert msg["result"][1]["icon_url"] == "/microapps/zeta/icon.svg"


async def test_new_folders_show_up_without_a_restart(hass, hass_ws_client, tmp_path) -> None:
    await setup(hass, tmp_path)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "microapps/list"})
    assert (await client.receive_json())["result"] == []

    make_app(tmp_path / "microapps" / "demo")
    await client.send_json({"id": 2, "type": "microapps/list"})
    assert [a["id"] for a in (await client.receive_json())["result"]] == ["demo"]

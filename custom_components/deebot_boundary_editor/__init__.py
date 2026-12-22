"""Local boundary editor for the tested DEEBOT 900 XML/MQTT variant."""
import asyncio
from datetime import datetime, UTC
import json
import logging
import xml.etree.ElementTree as ET
from pathlib import Path

import aiohttp
import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .protocol import coordinates, revision, same_shapes, set_xml
from .context import DOMAIN, CARD_URL, resolve

_LOGGER = logging.getLogger(__name__)

class Editor:
    def __init__(self, hass, cfg):
        self.hass = hass
        self.cfg = cfg
        self.lock = asyncio.Lock()
        self.store = Store(hass, 1, DOMAIN + ".backup", private=True, atomic_writes=True)
        self.session = async_get_clientsession(hass)
    def context(self):
        entry, controller, device, image, base = resolve(self.hass, self.cfg["vacuum_entity"])
        if image != self.cfg["image_entity"]:
            raise ValueError("Map entity changed. Reconfigure the editor.")
        return entry, controller, device, base

    def device(self):
        return self.context()[2]

    async def command(self, name, xml):
        _, controller, device, base = self.context()
        info = device.device_info
        # The existing Ecovacs controller is already authenticated against Bumper.
        # Obtain its current portal user ID, not a copied password or access token.
        credentials = await controller._authenticator.authenticate()
        params = dict(mid=info["class"], did=info["did"], td="q", u=credentials.user_id,
                      cv="1.67.3", t="a", av="1.3.1")
        payload = dict(cmdName=name, payload=ET.tostring(xml, encoding="unicode"), payloadType="x",
                       td="q", toId=info["did"], toRes=info["resource"], toType=info["class"])
        url = base + "/api/iot/devmanager.do"
        async with self.session.post(url, params=params, json=payload,
                                     timeout=aiohttp.ClientTimeout(total=15), allow_redirects=False) as response:
            response.raise_for_status()
            raw = await response.json(content_type=None)
        if raw.get("ret") != "ok":
            raise ValueError(f"{name}: Bumper meldet keinen Erfolg.")
        result = ET.fromstring(raw["resp"])
        if result.tag != "ctl" or result.get("ret") != "ok":
            raise ValueError(f"{name}: Roboter meldet keinen Erfolg.")
        return result

    async def read(self):
        info = await self.command("GetMapSet", ET.Element("ctl", {"tp": "vw"}))
        if info.get("tp") != "vw" or not info.get("msid"):
            raise ValueError("Keine eindeutige Sperrflächenliste.")
        map_id = info.attrib["msid"]
        boundaries = {}
        ids = [m.attrib["mid"] for m in info.findall("m")]
        if len(set(ids)) != len(ids) or len(ids) > 100:
            raise ValueError("Ungültige Sperrflächenliste.")
        for bid in ids:
            data = await self.command("PullM", ET.Element("ctl", {
                "mid": bid, "msid": map_id, "tp": "vw", "seq": "0"
            }))
            boundaries[bid] = coordinates(json.loads(data.attrib["m"]))
        return {"map_id": map_id, "boundaries": boundaries}

    async def svg(self):
        svg = await self.hass.async_add_executor_job(self.device().map.get_svg_map)
        if not svg:
            raise ValueError("Noch keine SVG-Karte von Ecovacs verfügbar.")
        return svg

    async def refresh_native(self):
        from deebot_client.commands.xml.map import GetMapSet
        await self.device().execute_command(GetMapSet("vw"))
        # MapSetEvent requests PullM and MapChangedEvent is debounced by 1 second.
        await asyncio.sleep(2)

    async def result(self, data, refresh=True):
        warning = None
        svg = None
        try:
            if refresh:
                await self.refresh_native()
            svg = await self.svg()
        except Exception:
            _LOGGER.debug("Native Kartenaktualisierung fehlgeschlagen", exc_info=True)
            warning = "Sperrflächen gelesen; SVG konnte nicht aktualisiert werden. Ecovacs ggf. neu laden."
        return {**data, "revision": revision(data), "svg": svg, "warning": warning,
                "image_entity": self.cfg["image_entity"], "vacuum_entity": self.cfg["vacuum_entity"]}

    async def get(self):
        async with self.lock:
            self.device()
            return await self.result(await self.read())

    async def save(self, expected, map_id, shapes):
        async with self.lock:
            self.device()
            state = self.hass.states.get(self.cfg["vacuum_entity"])
            if not state or state.state != "docked":
                raise ValueError("Schreiben nur bei angedocktem DEEBOT erlaubt.")
            before = await self.read()
            if before["map_id"] != map_id or revision(before) != expected:
                raise ValueError("Karte oder Sperrflächen wurden zwischenzeitlich geändert. Neu laden.")
            if len(shapes) > 100:
                raise ValueError("Zu viele Sperrflächen.")
            xml = set_xml(map_id, shapes)
            if same_shapes(before["boundaries"].values(), shapes):
                return await self.result(before)
            # Retain up to 20 pre-write backups; do not write if backup fails.
            history = (await self.store.async_load() or {}).get("history", [])
            await self.store.async_save({"history": (history + [{
                "at": datetime.now(UTC).isoformat(), **before
            }])[-20:]})
            state = self.hass.states.get(self.cfg["vacuum_entity"])
            if not state or state.state != "docked":
                raise ValueError("DEEBOT nicht mehr angedockt. Abbruch.")
            write_error = None
            try:
                await self.command("SetM", xml)
            except Exception:
                write_error = "Keine eindeutige Schreibantwort."
            await asyncio.sleep(2)
            try:
                after = await self.read()
            except Exception as err:
                raise ValueError("Schreibstatus unklar. Nicht erneut speichern, zuerst neu laden und prüfen.") from err
            if after["map_id"] != map_id or not same_shapes(after["boundaries"].values(), shapes):
                raise ValueError("Rückleseprüfung abweichend. Neu laden, Roboter nicht starten. Sicherung vorhanden.")
            result = await self.result(after)
            if write_error:
                result["warning"] = write_error + " Rückleseprüfung erfolgreich. " + (result["warning"] or "")
            return result

async def async_setup(hass: HomeAssistant, config):
    hass.data.setdefault(DOMAIN, {})
    await hass.http.async_register_static_paths([
        StaticPathConfig(CARD_URL, str(Path(__file__).parent / "www" / "deebot-boundary-editor-card.js"), False)
    ])
    websocket_api.async_register_command(hass, ws_get)
    websocket_api.async_register_command(hass, ws_map)
    websocket_api.async_register_command(hass, ws_save)
    return True


async def async_setup_entry(hass: HomeAssistant, entry):
    try:
        resolve(hass, entry.data["vacuum_entity"])
    except ValueError as err:
        raise ConfigEntryNotReady(str(err)) from err
    editor = Editor(hass, dict(entry.data))
    entry.runtime_data = editor
    hass.data[DOMAIN]["editor"] = editor
    return True


async def async_unload_entry(hass: HomeAssistant, entry):
    hass.data[DOMAIN].pop("editor", None)
    return True


def active_editor(hass):
    editor = hass.data[DOMAIN].get("editor")
    if editor is None:
        raise ValueError("Set up DEEBOT Boundary Editor in Settings > Devices & services first.")
    return editor


def allowed(connection, msg):
    if not connection.user.is_admin:
        connection.send_error(msg["id"], "unauthorized", "Nur HA-Administratoren dürfen diesen Editor verwenden.")
        return False
    return True

async def respond(connection, msg, func):
    if not allowed(connection, msg):
        return
    try:
        connection.send_result(msg["id"], await func())
    except Exception as exc:
        if isinstance(exc, (aiohttp.ClientError, asyncio.TimeoutError)):
            connection.send_error(msg["id"], "editor_error", "Local Bumper request failed. Check connectivity.")
        else:
            connection.send_error(msg["id"], "editor_error", str(exc))
        _LOGGER.warning("Boundary editor request failed: %s", type(exc).__name__)

@websocket_api.websocket_command({vol.Required("type"): DOMAIN + "/get"})
@websocket_api.async_response
async def ws_get(hass, connection, msg):
    async def get():
        return await active_editor(hass).get()
    await respond(connection, msg, get)

@websocket_api.websocket_command({vol.Required("type"): DOMAIN + "/map"})
@websocket_api.async_response
async def ws_map(hass, connection, msg):
    async def get_svg():
        return {"svg": await active_editor(hass).svg()}
    await respond(connection, msg, get_svg)

@websocket_api.websocket_command({
    vol.Required("type"): DOMAIN + "/save",
    vol.Required("revision"): str,
    vol.Required("map_id"): str,
    vol.Required("shapes"): list,
})
@websocket_api.async_response
async def ws_save(hass, connection, msg):
    async def save():
        return await active_editor(hass).save(msg["revision"], msg["map_id"], msg["shapes"])
    await respond(connection, msg, save)

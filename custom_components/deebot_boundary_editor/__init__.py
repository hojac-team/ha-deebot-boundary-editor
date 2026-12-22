"""Local boundary editor for the tested DEEBOT 900 XML/MQTT variant."""
import asyncio
from datetime import datetime, UTC
import json
import logging
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import aiohttp
import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers import area_registry as ar, entity_registry as er

from .protocol import (coordinates, revision, same_shapes, set_xml, room_polygon, room_segments,
                       clean_xml, clean_matches)
from .context import DOMAIN, CARD_URL, resolve

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.VACUUM]

class Editor:
    def __init__(self, hass, cfg, entry_id):
        self.hass = hass
        self.cfg = cfg
        self.entry_id = entry_id
        self.lock = asyncio.Lock()
        self.last_clean_attempt = None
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

    async def read_rooms(self):
        info = await self.command("GetMapSet", ET.Element("ctl", {"tp": "sa"}))
        if info.get("tp") != "sa" or not info.get("msid"):
            raise ValueError("Keine eindeutige Raumliste.")
        map_id = info.attrib["msid"]
        ids = [m.attrib["mid"] for m in info.findall("m")]
        if len(set(ids)) != len(ids) or len(ids) > 100 or any(
            not i.isascii() or not i.isdecimal() or len(i) > 8 for i in ids
        ):
            raise ValueError("Ungültige Raumliste.")
        rooms = {}
        for rid in ids:
            data = await self.command("PullM", ET.Element("ctl", {
                "mid": rid, "msid": map_id, "tp": "sa", "seq": "0"
            }))
            rooms[rid] = room_polygon(data.attrib["m"])
        return {"map_id": map_id, "rooms": rooms}

    async def get_rooms(self):
        async with self.lock:
            data = await self.read_rooms()
            return {**data, "revision": revision(data), "room_names": self.room_names(data)}

    def segment_entity_id(self):
        return er.async_get(self.hass).async_get_entity_id("vacuum", DOMAIN, self.entry_id)

    def room_names(self, data):
        entity_id = self.segment_entity_id()
        entity = er.async_get(self.hass).async_get(entity_id) if entity_id else None
        if entity is None:
            return {}
        mapping = entity.options.get("vacuum", {}).get("area_mapping", {})
        segments = room_segments(data)
        areas = ar.async_get(self.hass)
        names = {}
        for area_id, segment_ids in mapping.items():
            area = areas.async_get_area(area_id)
            if area:
                for segment_id in segment_ids:
                    if segment_id in segments:
                        names.setdefault(segments[segment_id], []).append(area.name)
        return {rid: " / ".join(sorted(set(labels))) for rid, labels in names.items()}

    def require_docked(self):
        state = self.hass.states.get(self.cfg["vacuum_entity"])
        if not state or state.state != "docked":
            raise ValueError("Reinigung nur bei angedocktem DEEBOT starten.")

    def require_start_ready(self):
        self.require_docked()
        if self.last_clean_attempt is not None and time.monotonic() - self.last_clean_attempt < 20:
            raise ValueError("Start bereits versucht. Bitte Roboterstatus prüfen.")

    async def start_checked(self, xml):
        """Caller holds the lock and has validated the current map and target."""
        self.require_start_ready()
        self.last_clean_attempt = time.monotonic()
        try:
            await self.command("Clean", xml)
        except Exception as err:
            raise ValueError("Startstatus unklar. Nicht erneut starten; Roboterstatus prüfen.") from err
        await asyncio.sleep(3)
        try:
            state = await self.command("GetCleanState", ET.Element("ctl"))
            verified = clean_matches(state, xml)
        except Exception:
            verified = False
        return {"verified": verified, "warning": None if verified else
                "Start angenommen, Zielmodus nicht eindeutig bestätigt. Roboter beobachten, nicht erneut starten."}

    async def clean_segment(self, segment_id):
        """Execute a single native HA segment without trusting an old room number."""
        async with self.lock:
            self.require_start_ready()
            await self.read()
            rooms = await self.read_rooms()
            room_id = room_segments(rooms).get(segment_id)
            if room_id is None:
                raise ValueError("Raumkarte geändert oder Raum nicht verfügbar. HA-Raumzuordnung erneut prüfen.")
            return await self.start_checked(clean_xml(room_id=room_id))

    async def clean(self, expected, map_id, room_id=None, rectangle=None, room_revision=None):
        async with self.lock:
            self.require_start_ready()
            xml = clean_xml(room_id=room_id, rectangle=rectangle)
            before = await self.read()
            if before["map_id"] != map_id or revision(before) != expected:
                raise ValueError("Karte oder Sperrflächen wurden zwischenzeitlich geändert. Neu laden.")
            if room_id is not None:
                rooms = await self.read_rooms()
                if revision(rooms) != room_revision or room_id not in rooms["rooms"]:
                    raise ValueError("Raumkarte geändert. Bitte aktualisieren.")
            return await self.start_checked(xml)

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
                "image_entity": self.cfg["image_entity"], "vacuum_entity": self.cfg["vacuum_entity"],
                "segments_entity": self.segment_entity_id()}

    async def get(self):
        async with self.lock:
            self.device()
            return await self.result(await self.read())

    async def save(self, expected, map_id, shapes):
        async with self.lock:
            self.device()
            if self.last_clean_attempt is not None and time.monotonic() - self.last_clean_attempt < 20:
                raise ValueError("Reinigungsstart gerade versucht. Vor dem Schreiben Roboterstatus prüfen.")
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
    websocket_api.async_register_command(hass, ws_rooms)
    websocket_api.async_register_command(hass, ws_clean)
    return True


async def async_setup_entry(hass: HomeAssistant, entry):
    try:
        resolve(hass, entry.data["vacuum_entity"])
    except ValueError as err:
        raise ConfigEntryNotReady(str(err)) from err
    editor = Editor(hass, dict(entry.data), entry.entry_id)
    entry.runtime_data = editor
    hass.data[DOMAIN]["editor"] = editor
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry):
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop("editor", None)
    return unloaded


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


@websocket_api.websocket_command({vol.Required("type"): DOMAIN + "/rooms"})
@websocket_api.async_response
async def ws_rooms(hass, connection, msg):
    async def get():
        return await active_editor(hass).get_rooms()
    await respond(connection, msg, get)


@websocket_api.websocket_command({
    vol.Required("type"): DOMAIN + "/clean",
    vol.Required("revision"): str,
    vol.Required("map_id"): str,
    vol.Optional("room_id"): str,
    vol.Optional("room_revision"): str,
    vol.Optional("rectangle"): list,
})
@websocket_api.async_response
async def ws_clean(hass, connection, msg):
    async def clean():
        return await active_editor(hass).clean(
            msg["revision"], msg["map_id"], room_id=msg.get("room_id"),
            rectangle=msg.get("rectangle"), room_revision=msg.get("room_revision")
        )
    await respond(connection, msg, clean)

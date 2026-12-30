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
                       clean_xml, clean_matches, quiet_settings, quiet_time_xml, quiet_switch_xml, schedule_records, schedule_view,
                       schedule_revision, schedule_plan, schedules_match)
from .context import DOMAIN, CARD_URL, resolve
from .access import editor_access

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
        self.quiet_store = Store(hass, 1, DOMAIN + ".quiet_backup." + entry_id, private=True, atomic_writes=True)
        self.schedule_store = Store(hass, 1, DOMAIN + ".schedule_backup." + entry_id, private=True, atomic_writes=True)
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

    async def read_quiet(self):
        block = await self.command("GetBlockTime", ET.Element("ctl"))
        switch = await self.command("GetOnOff", ET.Element("ctl", {"t": "b"}))
        return quiet_settings(block, switch)

    async def get_settings(self):
        """Isolate failures: an unsupported timetable must not hide DND."""
        async with self.lock:
            result = {"quiet": None, "quiet_revision": None, "schedules": None,
                      "quiet_error": None, "schedule_error": None, "schedule_revision": None}
            try:
                quiet = await self.read_quiet()
                result.update(quiet=quiet, quiet_revision=revision(quiet))
            except Exception:
                result["quiet_error"] = "Sperrzeit konnte nicht eindeutig gelesen werden."
            try:
                result.update(self.schedule_result(await self.read_schedules()))
            except Exception:
                result["schedule_error"] = "Zeitpläne konnten nicht eindeutig gelesen werden."
            return result

    def require_settings_ready(self):
        state = self.hass.states.get(self.cfg["vacuum_entity"])
        if not state or state.state != "docked":
            raise ValueError("Einstellungen nur bei angedocktem DEEBOT ändern.")
        if self.last_clean_attempt is not None and time.monotonic() - self.last_clean_attempt < 20:
            raise ValueError("Reinigungsstart gerade versucht. Roboterstatus prüfen.")

    async def save_quiet(self, expected, *, start=None, end=None, enabled=None):
        # Exactly one hardware-tested DND command per user action.
        if enabled is None:
            name, xml = "SetBlockTime", quiet_time_xml(start, end)
        elif start is None and end is None:
            name, xml = "SetOnOff", quiet_switch_xml(enabled)
        else:
            raise ValueError("Uhrzeit und Aktivierung getrennt ändern.")
        async with self.lock:
            self.require_settings_ready()
            before = await self.read_quiet()
            if revision(before) != expected:
                raise ValueError("Sperrzeit wurde zwischenzeitlich geändert. Aktualisieren.")
            target = {**before, **({"start": start, "end": end} if enabled is None else {"enabled": enabled})}
            if before == target:
                return {"quiet": before, "quiet_revision": revision(before), "warning": None}
            history = (await self.quiet_store.async_load() or {}).get("history", [])
            await self.quiet_store.async_save({"history": (history + [{"at": datetime.now(UTC).isoformat(), **before}])[-20:]})
            self.require_settings_ready()
            warning = None
            try:
                await self.command(name, xml)
            except Exception:
                warning = "Schreibantwort unklar; Rückleseprüfung erfolgreich."
            await asyncio.sleep(2)
            try:
                after = await self.read_quiet()
            except Exception as err:
                raise ValueError("Sperrzeitstatus unklar. Nicht erneut schreiben; aktualisieren und prüfen.") from err
            if after != target:
                raise ValueError("Rückleseprüfung abweichend. Aktualisieren und prüfen; Sicherung vorhanden.")
            return {"quiet": after, "quiet_revision": revision(after), "warning": warning}

    async def read_schedules(self):
        return schedule_records(await self.command("GetSched", ET.Element("ctl")))

    def schedule_result(self, records):
        return {"schedules": schedule_view(records), "schedule_revision": schedule_revision(records),
                "schedule_error": None}

    async def save_schedule(self, expected, op, *, sid=None, time_value=None, repeat=None, enabled=None):
        """One targeted write, private backup and comparison of the entire native list."""
        async with self.lock:
            self.require_settings_ready()
            before = await self.read_schedules()
            if schedule_revision(before) != expected:
                raise ValueError("Zeitpläne wurden zwischenzeitlich geändert. Aktualisieren.")
            new_id = str(time.time_ns() // 1_000_000) + "0" if op == "create" else None
            name, xml, target, changed_id = schedule_plan(
                before, op, sid=sid, time_value=time_value, repeat=repeat, enabled=enabled, new_id=new_id)
            if name is None:
                return {**self.schedule_result(before), "warning": None}
            history = (await self.schedule_store.async_load() or {}).get("history", [])
            await self.schedule_store.async_save({"history": (history + [{
                "at": datetime.now(UTC).isoformat(),
                "schedules": [ET.tostring(node, encoding="unicode") for node in before.values()],
            }])[-20:]})
            self.require_settings_ready()
            warning = None
            try:
                await self.command(name, xml)
            except Exception:
                warning = "Schreibantwort unklar; Rückleseprüfung erfolgreich."
            await asyncio.sleep(2)
            try:
                after = await self.read_schedules()
            except Exception as err:
                raise ValueError("Zeitplanstatus unklar. Nicht erneut schreiben; aktualisieren und prüfen.") from err
            if not schedules_match(after, target, changed_id):
                raise ValueError("Rückleseprüfung abweichend. Aktualisieren und prüfen; Sicherung vorhanden.")
            return {**self.schedule_result(after), "warning": warning}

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
    websocket_api.async_register_command(hass, ws_settings)
    websocket_api.async_register_command(hass, ws_quiet_save)
    websocket_api.async_register_command(hass, ws_quiet_toggle)
    websocket_api.async_register_command(hass, ws_schedule_write)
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


async def respond(hass, connection, msg, func, required="read"):
    """Authorize every WebSocket call before any Bumper I/O."""
    try:
        editor = active_editor(hass)
        access = editor_access(connection.user, editor)
        if not access[required]:
            message = {
                "read": "Keine Leseberechtigung für DEEBOT und Kartenentität.",
                "control": "Keine Steuerungsberechtigung für diesen DEEBOT.",
                "edit_boundaries": "Nur HA-Administratoren dürfen Sperrflächen ändern.",
                "edit_settings": "Nur HA-Administratoren dürfen Sperrzeiten und Zeitpläne ändern.",
            }[required]
            connection.send_error(msg["id"], "unauthorized", message)
            return
        data = await func(editor)
        # Never disclose the companion entity or its mapped names if the user
        # lacks the corresponding permission. UI flags are advisory only.
        access = editor_access(connection.user, editor)
        if not access["read"]:
            connection.send_error(msg["id"], "unauthorized", "Keine Leseberechtigung für DEEBOT und Kartenentität.")
            return
        if "room_names" in data and not access["room_names"]:
            data["room_names"] = {}
        data["segments_entity"] = access["segments_entity"]
        data["permissions"] = {key: access[key] for key in ("read", "control", "edit_boundaries", "edit_settings")}
        connection.send_result(msg["id"], data)
    except Exception as exc:
        if isinstance(exc, (aiohttp.ClientError, asyncio.TimeoutError)):
            connection.send_error(msg["id"], "editor_error", "Local Bumper request failed. Check connectivity.")
        else:
            connection.send_error(msg["id"], "editor_error", str(exc))
        _LOGGER.warning("Boundary editor request failed: %s", type(exc).__name__)

@websocket_api.websocket_command({vol.Required("type"): DOMAIN + "/get"})
@websocket_api.async_response
async def ws_get(hass, connection, msg):
    await respond(hass, connection, msg, lambda editor: editor.get())

@websocket_api.websocket_command({vol.Required("type"): DOMAIN + "/map"})
@websocket_api.async_response
async def ws_map(hass, connection, msg):
    async def get_svg(editor):
        return {"svg": await editor.svg()}
    await respond(hass, connection, msg, get_svg)

@websocket_api.websocket_command({
    vol.Required("type"): DOMAIN + "/save",
    vol.Required("revision"): str,
    vol.Required("map_id"): str,
    vol.Required("shapes"): list,
})
@websocket_api.async_response
async def ws_save(hass, connection, msg):
    async def save(editor):
        return await editor.save(msg["revision"], msg["map_id"], msg["shapes"])
    await respond(hass, connection, msg, save, required="edit_boundaries")


@websocket_api.websocket_command({vol.Required("type"): DOMAIN + "/rooms"})
@websocket_api.async_response
async def ws_rooms(hass, connection, msg):
    await respond(hass, connection, msg, lambda editor: editor.get_rooms())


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
    async def clean(editor):
        return await editor.clean(
            msg["revision"], msg["map_id"], room_id=msg.get("room_id"),
            rectangle=msg.get("rectangle"), room_revision=msg.get("room_revision")
        )
    await respond(hass, connection, msg, clean, required="control")


@websocket_api.websocket_command({vol.Required("type"): DOMAIN + "/settings"})
@websocket_api.async_response
async def ws_settings(hass, connection, msg):
    await respond(hass, connection, msg, lambda editor: editor.get_settings())


@websocket_api.websocket_command({
    vol.Required("type"): DOMAIN + "/quiet_save",
    vol.Required("revision"): str,
    vol.Required("start"): str,
    vol.Required("end"): str,
})
@websocket_api.async_response
async def ws_quiet_save(hass, connection, msg):
    await respond(hass, connection, msg, lambda editor: editor.save_quiet(
        msg["revision"], start=msg["start"], end=msg["end"]), required="edit_settings")


@websocket_api.websocket_command({
    vol.Required("type"): DOMAIN + "/quiet_toggle",
    vol.Required("revision"): str,
    vol.Required("enabled"): bool,
})
@websocket_api.async_response
async def ws_quiet_toggle(hass, connection, msg):
    await respond(hass, connection, msg, lambda editor: editor.save_quiet(
        msg["revision"], enabled=msg["enabled"]), required="edit_settings")

@websocket_api.websocket_command({
    vol.Required("type"): DOMAIN + "/schedule_write",
    vol.Required("revision"): str,
    vol.Required("op"): vol.In(("create", "update", "toggle", "delete")),
    vol.Optional("schedule_id"): str,
    vol.Optional("time"): str,
    vol.Optional("repeat"): str,
    vol.Optional("enabled"): bool,
})
@websocket_api.async_response
async def ws_schedule_write(hass, connection, msg):
    await respond(hass, connection, msg, lambda editor: editor.save_schedule(
        msg["revision"], msg["op"], sid=msg.get("schedule_id"), time_value=msg.get("time"),
        repeat=msg.get("repeat"), enabled=msg.get("enabled")), required="edit_settings")

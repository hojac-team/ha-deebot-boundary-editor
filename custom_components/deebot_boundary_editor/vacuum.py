"""Companion vacuum exposing legacy DEEBOT rooms via HA's native segment API.

This is a separate entity, not a second connection or a patch of Ecovacs.
"""
import logging
import time

from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components.vacuum import (
    Segment, StateVacuumEntity, VacuumActivity, VacuumEntityFeature,
)
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers.event import async_track_state_change_event

from .protocol import room_segments

_LOGGER = logging.getLogger(__name__)
FORWARDED = (
    VacuumEntityFeature.START | VacuumEntityFeature.PAUSE |
    VacuumEntityFeature.STOP | VacuumEntityFeature.RETURN_HOME |
    VacuumEntityFeature.FAN_SPEED | VacuumEntityFeature.LOCATE
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([LegacyRoomVacuum(entry.runtime_data, entry.entry_id)])


class LegacyRoomVacuum(StateVacuumEntity):
    """Expose the current room set and delegate normal controls to Ecovacs."""

    _attr_name = "DEEBOT Raumreinigung"
    _attr_should_poll = False

    def __init__(self, editor, entry_id):
        self.editor = editor
        self.source_id = editor.cfg["vacuum_entity"]
        self._attr_unique_id = entry_id

    @property
    def source(self):
        return self.hass.states.get(self.source_id)

    @property
    def available(self):
        return self.activity is not None

    @property
    def activity(self):
        state = self.source
        try:
            return VacuumActivity(state.state) if state else None
        except ValueError:
            return None

    @property
    def supported_features(self):
        native = self.source
        features = VacuumEntityFeature(native.attributes.get("supported_features", 0)) if native else VacuumEntityFeature(0)
        return VacuumEntityFeature.STATE | VacuumEntityFeature.CLEAN_AREA | (features & FORWARDED)

    @property
    def fan_speed(self):
        return self.source.attributes.get("fan_speed") if self.source else None

    @property
    def fan_speed_list(self):
        return list(self.source.attributes.get("fan_speed_list") or []) if self.source else []

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_state_change_event(self.hass, [self.source_id], self._source_updated)
        )

    @callback
    def _source_updated(self, event):
        self.async_write_ha_state()

    async def _authorize_source(self):
        # The normal entity-service dispatch checks the companion's permissions.
        # Also require permission to control the physical vacuum, not just its proxy.
        context = self._context
        if context and context.user_id:
            user = await self.hass.auth.async_get_user(context.user_id)
            if user is None or not user.permissions.check_entity(self.source_id, POLICY_CONTROL):
                raise Unauthorized(context=context, entity_id=self.source_id, permission=POLICY_CONTROL)
        return context

    async def _forward(self, service, **data):
        context = await self._authorize_source()
        if not self.available:
            raise ServiceValidationError("Der Ecovacs-Saugroboter ist nicht verfügbar.")
        await self.hass.services.async_call(
            "vacuum", service, {"entity_id": self.source_id, **data},
            blocking=True, context=context,
        )

    async def async_start(self):
        # Avoid starting a second job while a direct room start is in progress.
        # The native resume command may switch a paused targeted job to auto.
        await self._authorize_source()
        async with self.editor.lock:
            if self.activity == VacuumActivity.PAUSED:
                raise ServiceValidationError("Gezieltes Fortsetzen ist noch nicht geprüft. Bitte die ursprüngliche Ecovacs-Steuerung verwenden.")
            if self.activity not in (VacuumActivity.DOCKED, VacuumActivity.IDLE):
                raise ServiceValidationError("Für einen neuen Auftrag muss der DEEBOT bereit sein.")
            last = self.editor.last_clean_attempt
            if last is not None and time.monotonic() - last < 20:
                raise ServiceValidationError("Start bereits versucht. Roboterstatus prüfen.")
            self.editor.last_clean_attempt = time.monotonic()
            await self._forward("start")

    async def async_pause(self):
        await self._forward("pause")

    async def async_stop(self, **kwargs):
        await self._forward("stop")

    async def async_return_to_base(self, **kwargs):
        await self._forward("return_to_base")

    async def async_locate(self, **kwargs):
        await self._forward("locate")

    async def async_set_fan_speed(self, fan_speed, **kwargs):
        await self._forward("set_fan_speed", fan_speed=fan_speed)

    async def async_get_segments(self):
        """Read only: HA's admin mapping dialog calls this on demand."""
        try:
            data = await self.editor.get_rooms()
        except Exception as err:
            _LOGGER.warning("Legacy room read failed: %s", type(err).__name__)
            raise HomeAssistantError("Raumliste konnte nicht gelesen werden. Bumper und DEEBOT prüfen.") from err
        segments = [Segment(id=sid, name=f"Raum {rid}", group=f"Karte {data['map_id']}")
                    for sid, rid in room_segments(data).items()]
        old = self.last_seen_segments
        if old is not None and {s.id for s in old} != {s.id for s in segments}:
            self.async_create_segments_issue()
        return segments

    async def async_clean_segments(self, segment_ids, **kwargs):
        """Use the verified legacy SpotArea command for exactly one mapped room."""
        await self._authorize_source()
        if len(segment_ids) != 1 or not isinstance(segment_ids[0], str):
            raise ServiceValidationError("Diese Version unterstützt genau einen Raum je Auftrag.")
        try:
            result = await self.editor.clean_segment(segment_ids[0])
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err
        except Exception as err:
            _LOGGER.warning("Legacy area cleaning failed: %s", type(err).__name__)
            raise HomeAssistantError("Reinigungsauftrag fehlgeschlagen oder Status unklar. Roboter prüfen, nicht erneut starten.") from err
        if not result["verified"]:
            raise HomeAssistantError(result["warning"])

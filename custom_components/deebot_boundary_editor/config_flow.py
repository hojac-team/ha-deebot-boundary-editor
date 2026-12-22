"""UI setup; no credentials or device identifiers need to be manually copied."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import entity_registry as er

from .context import DOMAIN, resolve

class BoundaryEditorConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        choices = {}
        for record in er.async_get(self.hass).entities.values():
            if record.domain != "vacuum" or record.platform != "ecovacs":
                continue
            try:
                resolve(self.hass, record.entity_id)
            except ValueError:
                continue
            choices[record.entity_id] = record.name or record.original_name or record.entity_id
        if not choices:
            return self.async_abort(reason="no_supported_device")
        errors = {}
        if user_input is not None:
            vacuum = user_input["vacuum_entity"]
            try:
                _, _, _, image, _ = resolve(self.hass, vacuum)
            except ValueError:
                errors["base"] = "device_unavailable"
            else:
                return self.async_create_entry(
                    title=choices.get(vacuum, "DEEBOT Boundary Editor"),
                    data={"vacuum_entity": vacuum, "image_entity": image},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required("vacuum_entity"): vol.In(choices)}),
            errors=errors,
        )

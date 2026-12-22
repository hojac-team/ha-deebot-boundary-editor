"""Resolve a supported self-hosted Ecovacs device from Home Assistant's registry."""
from ipaddress import ip_address
from urllib.parse import urlparse
from homeassistant.helpers import entity_registry as er

DOMAIN = "deebot_boundary_editor"
MODEL = "ls1ok3"
CARD_URL = "/deebot_boundary_editor/deebot-boundary-editor-card.js"

def local_http_url(value):
    """Allow only explicitly configured local HTTP hosts, not the vendor cloud."""
    if not isinstance(value, str):
        raise ValueError("A local Bumper REST URL is required.")
    url = urlparse(value)
    if (url.scheme != "http" or not url.hostname or url.username or url.password
        or url.path not in ("", "/") or url.query or url.fragment):
        raise ValueError("A local HTTP base URL without a path is required.")
    hostname = url.hostname.lower()
    try:
        private = ip_address(hostname).is_private
    except ValueError:
        private = "." not in hostname or hostname.endswith((".local", ".lan", ".home.arpa"))
    if not private:
        raise ValueError("Only local Bumper hosts are supported.")
    return value.rstrip("/")

def resolve(hass, vacuum_entity):
    registry = er.async_get(hass)
    vacuum = registry.async_get(vacuum_entity)
    if (vacuum is None or vacuum.domain != "vacuum" or vacuum.platform != "ecovacs"
        or not vacuum.device_id or vacuum.disabled_by or not vacuum.config_entry_id):
        raise ValueError("Select an enabled native Ecovacs vacuum.")
    entry = hass.config_entries.async_get_entry(vacuum.config_entry_id)
    if entry is None or entry.domain != "ecovacs":
        raise ValueError("Ecovacs config entry not found.")
    url = local_http_url(entry.data.get("override_rest_url"))
    controller = getattr(entry, "runtime_data", None)
    if controller is None:
        raise ValueError("Load Ecovacs before configuring the editor.")
    candidates = []
    for image in er.async_entries_for_device(registry, vacuum.device_id):
        if (image.domain != "image" or image.platform != "ecovacs"
            or image.config_entry_id != entry.entry_id or image.disabled_by):
            continue
        for device in getattr(controller, "devices", ()):
            if (device.device_info.get("class") == MODEL and device.map
                and image.unique_id == f"{device.device_info['did']}_map"):
                candidates.append((image, device))
    if len(candidates) != 1:
        raise ValueError("An enabled map image for a supported DEEBOT 900 (ls1ok3) is required.")
    image, device = candidates[0]
    return entry, controller, device, image.entity_id, url

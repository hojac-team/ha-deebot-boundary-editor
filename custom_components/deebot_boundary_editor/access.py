"""Use Home Assistant entity permissions for the card's local Bumper API."""
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ


def editor_access(user, editor):
    """Return per-request capabilities for the configured, physical device.

    Both the original vacuum and map must be readable before we disclose
    geometry. Direct cleaning additionally requires control of the original
    vacuum. Permanent boundary changes stay administrator-only.
    """
    check = user.permissions.check_entity
    vacuum = editor.cfg["vacuum_entity"]
    image = editor.cfg["image_entity"]
    read = bool(check(vacuum, POLICY_READ) and check(image, POLICY_READ))
    control = bool(read and check(vacuum, POLICY_CONTROL))
    companion = editor.segment_entity_id() if read else None
    companion_read = bool(companion and check(companion, POLICY_READ))
    details = bool(control and companion_read and check(companion, POLICY_CONTROL))
    return {
        "read": read,
        "control": control,
        "edit_boundaries": bool(control and user.is_admin),
        "edit_settings": bool(control and user.is_admin),
        "segments_entity": companion if details else None,
        "room_names": companion_read,
    }


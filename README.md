# DEEBOT Boundary Editor

**Version 0.3.0-alpha.2 — experimental cleaning-map, quiet-hours and native schedule editor**

A local Home Assistant integration and interactive dashboard card for virtual boundaries, room cleaning, custom rectangle cleaning and native quiet hours on an Ecovacs DEEBOT 900 using Bumper. The native Ecovacs integration remains unchanged.

[Deutsche Anleitung](README.de.md) · [Roadmap](ROADMAP.md)

## Compatibility

- Verified protocol: DEEBOT 900 Series, model ID `ls1ok3`, using XML over MQTT with Bumper.
- Initial target: Home Assistant Core 2026.12.3, Bumper HA app 0.4.2.
- An already working native Ecovacs integration using a **local HTTP custom REST URL** and an enabled map image is required. Cloud mode and other robots are deliberately unsupported.
- One configured device is supported in this version. At least one existing virtual boundary is needed to validate the SVG coordinate transform.

The first end-to-end desktop test on a physical DEEBOT 900 confirmed installation via a HACS custom repository, device selection, map alignment, creating, moving, resizing and deleting boundaries, and successful save/readback. The native Ecovacs map also displayed the changed boundary. Testing is limited to one installation; this is still experimental and new users should start with read-only checks.

## HACS installation

1. Open HACS → menu → Custom repositories.
2. Enter `https://github.com/hojac-team/ha-deebot-boundary-editor` and choose **Integration**.
3. Download the integration from the available default branch/version. Restart Home Assistant Core.
4. Go to Settings → Devices & services → Add integration → **DEEBOT Boundary Editor**. Select the existing locally connected Ecovacs vacuum. The plugin obtains the current local connection details from the installed Ecovacs controller; it does not ask for your Ecovacs password.
5. In Settings → Dashboards → Resources (enable Advanced mode if necessary), add this JavaScript module:
   `/deebot_boundary_editor/deebot-boundary-editor-card.js?v=0.3.0-alpha.2`
6. Add a manual dashboard card:

```yaml
type: custom:deebot-boundary-editor-card
title: DEEBOT – Virtual boundaries
grid_options:
  columns: 12
  rows: auto
```

The card uses the device selected in the integration. No separate frontend download or YAML configuration is required. The initial card controls are in German. After an update, refresh the dashboard/browser; the bundled resource is served without long-lived cache headers.

## Robot controls

The card reports the native HA vacuum state and exposes **Alles reinigen / Pause / Fortsetzen**, **Stopp**, and **Zur Station** in every map mode. These controls use the existing HA vacuum actions, not the editor's XML cleaning command. Full cleaning is distinct from a selected room/rectangle and asks for confirmation; starting is blocked if boundary edits are unsaved. The existing room and rectangle cleaning controls remain separate. Resuming a paused targeted job via the native start action has not yet been verified on this hardware; the card warns before resuming.

## Targeted cleaning (0.2 preview)

The legacy DEEBOT 900 reports room outlines via XML `GetMapSet` / `PullM` with type `sa`, distinct from the virtual boundary set (`vw`). Two hardware-tested cleaning commands use `Clean` with `type="SpotArea"`: `mid` for one room and `p` for a custom rectangle. The robot's `GetCleanState` response is checked after starting.

Select **Räume** to load and color the existing room polygons, then choose one and confirm **Reinigen**. Select **Rechteck** to draw a temporary green cleaning rectangle and confirm **Reinigen**. Cleaning does not write or remove virtual boundaries. Only a docked robot can be started from this card; the existing boundary revision and, for room cleaning, the room revision are checked first. If a start is uncertain, observe the robot and do not retry blindly. **Zur Station** uses the native HA return action.

The direct XML commands were tested on the physical DEEBOT 900, including return to dock. The first preview's packaged UI has now been tested on HA: room polygons rendered, room and rectangle commands worked, and a remote room was reached where accessible. The common robot control panel and alpha.3 companion entity still need real-HA validation. This preview supports exactly one room or rectangle and one cleaning pass. Saved custom rectangle presets, multiple room selection, additional passes and map zoom remain future work.

## Dashboard permissions (alpha.4)

An ordinary Home Assistant user can view the map and room outlines if both the native vacuum and map image entities are readable. Users with control permission on the native vacuum can start full, single-room and rectangle cleaning and use normal robot controls. Boundary, schedule and quiet-hour editing are reserved for administrators; the tools are hidden for other users. Read-only users can inspect rooms but cannot start cleaning. The Details popup requires access to the companion vacuum as well. Every local WebSocket request is checked on the server; changing the card or calling the save endpoint manually does not grant permission. The native HA room-mapping configuration remains administrator-only. This only governs this integration, not commands exposed separately by Ecovacs or other integrations.


## Native quiet hours and schedule management (0.3 preview)

Open **Zeitpläne** to read the robot's existing DND configuration and native cleaning schedules. The two settings are fetched independently. An administrator with control permission may edit start/end times (overnight intervals are supported), save the time pair, or separately enable/disable DND while the robot is docked. Updates are confirmed by reading both times and the enable state back from the robot. Changes require a fresh revision and a private pre-write backup (up to 20 snapshots per config entry in `.storage/deebot_boundary_editor.quiet_backup.<entry_id>`). If a write cannot be verified, refresh and check the existing settings before retrying. Normal authorized users can view but not change the settings.

The local XML commands `GetBlockTime`, `SetBlockTime`, `GetOnOff` and `SetOnOff` (type `b`) have been verified on one physical DEEBOT 900 by changing and restoring the original settings. The packaged alpha.1 DND controls have also been confirmed on the physical installation. No external service or cloud is used. DND is a robot setting; this card does not enforce it against manual starts or actions from other integrations. Its effects across cleaning modes have not been tested.

**Native schedule management (alpha.2).** Administrators can create weekly full-clean schedules, select their time and weekdays, edit, activate/deactivate, and delete individual schedules while docked. New schedules start disabled. Up to ten schedules are supported by this preview; use the robot's local time. The weekday mask begins on Sunday, and the card displays days in Monday–Sunday order. Existing schedules with unrecognized cleaning modes or extra XML fields remain read-only. Schedules with no repeat days can be displayed, disabled or deleted if their format is supported, but not created or enabled here.

The exact legacy `AddSched`, `ModSched` and `DelSched` XML requests were verified on a physical DEEBOT 900 (ARM firmware 2.1.3), including a full create/enable/disable/delete cycle with existing schedules retained. Each operation checks a fresh list revision and stores the original XML in a separate private backup (up to 20 snapshots at `.storage/deebot_boundary_editor.schedule_backup.<entry_id>`). The complete list is read back: the requested target must match and other entries must not change. Only the robot-managed `f` attribute on the changed target may vary. Uncertain writes are never automatically repeated. No HA timers are created, and no existing timer is changed during installation. Scheduled room cleaning and one-time timers are deferred; live testing of the alpha.2 card is pending.

## Native Home Assistant room mapping (from alpha.3)

The editor now creates a separate **DEEBOT Raumreinigung** vacuum entity. It mirrors the state of the existing native Ecovacs vacuum and forwards supported ordinary commands (start, pause, stop, dock, locate and fan speed). It shares the existing local Bumper connection and does not change the native integration or the robot's map. No device reconfiguration is required. Targeted pause/resume is unverified; the companion refuses to resume a paused job via the generic start action.

1. Open **Details** at the top of the editor card, or open the new vacuum entity from the editor integration's entity list. It is not the original Ecovacs entity.
2. Select **Reinigung nach Bereich → Konfigurieren** and map the numbered segments `Raum 0`, `Raum 1` etc. to your existing HA areas. Use the editor's numbered room map to identify them. Save the mapping.
3. Refresh the editor and select **Räume**: mapped HA area names appear in the selection details and, when short enough, on the map.
4. With the robot docked, select one mapped area in the companion's HA dialog and start cleaning. You can also use the standard `vacuum.clean_area` action in automations. Select the **companion entity explicitly** and one area with exactly one mapped segment. Do not select multiple vacuums or all entities.

Example (replace the entity ID and HA area ID with your actual IDs):

```yaml
action: vacuum.clean_area
target:
  entity_id: vacuum.deebot_raumreinigung
data:
  cleaning_area_id:
    - example_area
```

This first native mapping preview accepts **one room per job**; multiple segments are rejected before sending a command. Cleaning requires a docked robot and a fresh room query; a shared start cooldown protects the editor and companion's targeted commands. Existing boundary settings remain unchanged. The segment ID contains a fingerprint of the room outline so a remapped/reused room number cannot silently select a different room. If the robot changes a room outline, even through normal map refinement, the corresponding mapping may need to be saved again. The editor intentionally fails closed in this preview. Native mapping and the companion's HA entity lifecycle have been tested with mocks, not yet with a live HA instance. Existing native Ecovacs controls and legacy boundary editing remain available.

Room mapping does not enforce quiet-hour restrictions or change existing internal schedules.


## Usage and safety

- Open the card and compare all boundaries with the official Ecovacs map. No write occurs just by opening the card.
- Draw a rectangle using **+ Sperrfläche**. Select an existing area to drag it, or drag a corner to resize a rectangle; **Löschen** deletes a draft area and **Verwerfen** discards all local edits.
- The overlay does not edit the native map image. The original SVG's virtual-wall paths are replaced only in the editor display. If the geometry does not align uniquely with the robot's coordinate data, editing is disabled.
- Only HA administrators with control access can save virtual boundaries. The robot must be docked to save. **Speichern** asks for confirmation, re-reads the existing list, verifies the revision, saves a local backup, sends the new full list, then reads it back.
- On this firmware, `SetM` replaces **all** virtual boundaries and assigns new IDs. IDs must not be used as persistent automation identifiers. The last boundary cannot be deleted in this version because empty-list behavior has not been validated.
- Only add/move/resize/delete rectangles (and move/delete existing line boundaries) when you can verify the desired positions. Never rely on virtual boundaries alone to prevent falls or injury.
- If readback differs, do not retry blindly or start a cleaning run. Reload the latest data and inspect the backup. Up to 20 pre-write snapshots are retained in HA's private storage at `.storage/deebot_boundary_editor.backup`. Manual restoration and an export UI are future work.
- The editor requests a targeted update from the native Ecovacs library. If the displayed native image is still stale, reload Ecovacs, then use **Aktualisieren**. The changed boundary was observed on the native map during the first hardware test; automatic refresh without an integration reload still needs explicit confirmation.
- The integration uses existing controller internals to obtain local Bumper details and the SVG. Compatibility can change with Home Assistant or the Deebot client. A race with external clients between preflight check and write cannot be completely excluded. Do not edit the map simultaneously elsewhere.

## Development

The component is installed entirely from `custom_components/deebot_boundary_editor/`. The frontend JavaScript has no external dependencies. It is served by Home Assistant and communicates with an authenticated WebSocket API enforcing HA entity permissions per request; the browser never connects directly to Bumper. No external server or cloud service is used by this editor.

Run:
```sh
python -m unittest discover -s tests -p "test_*.py"
node tests/geometry_test.cjs
node tests/frontend_logic_test.cjs
node tests/settings_frontend_test.cjs
node --check custom_components/deebot_boundary_editor/www/deebot-boundary-editor-card.js
```

The test coordinates are synthetic. Python syntax, protocol and coordinate transformation tests passed locally. A desktop browser and real-HA end-to-end test confirmed the core editing workflow. A Playwright browser test is included for the new modes (`node tests/browser_test.cjs` with Playwright and Chromium installed), but the local Chromium executable was unavailable; end-to-end UI and touch testing of this preview are pending. The separate backend tests use fake device I/O; no real robot is contacted.

## Technical references

- [Home Assistant native SVG image](https://github.com/home-assistant/core/blob/2026.12.3/homeassistant/components/ecovacs/image.py)
- [DeebotUniverse SVG coordinate transform](https://github.com/DeebotUniverse/client.py/blob/bef31f164b3cdbd4c360ff26d5b08a0a76edfb38/src/map/mod.rs)
- [DeebotUniverse map and event handling](https://github.com/DeebotUniverse/client.py/blob/bef31f164b3cdbd4c360ff26d5b08a0a76edfb38/deebot_client/map.py)
- [ecovacs-privacy-control](https://github.com/kushagharahi/ecovacs-privacy-control) — useful reference for the XML `SetM` protocol (the command was then confirmed on a DEEBOT 900).
- [Legacy XML coordinate-cleaning implementation](https://github.com/Ligio/ozmo/blob/master/ozmo/__init__.py) and [upstream XML cleaning fix](https://github.com/DeebotUniverse/client.py/pull/982) — references for legacy `SpotArea` commands.
- [Bumper](https://github.com/DeebotUniverse/bumper)

License: MIT.

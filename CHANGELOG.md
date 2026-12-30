# Changelog

## 0.3.0-alpha.2 – native weekly schedule editor

- Create disabled weekly full-clean schedules, edit time and weekdays, enable/disable, and delete individual schedules on the robot. The Sunday-first weekday mask and exact XML commands were confirmed from the legacy protocol and verified on a physical DEEBOT 900 with ARM firmware 2.1.3.
- The complete add/enable/disable/delete hardware test preserved existing schedules; alpha.1 also displayed an additional disabled native schedule and successfully edited DND in live HA.
- Admin/control authorization, docked state, stale-list guard, private per-entry XML backups, and full-list verification; ignore robot-managed field `f` only on the changed target. No automatic retries or HA-created timers.
- Unknown schedule formats remain read-only. New schedules start disabled; scheduled room cleaning and creation/activation of one-shot timers are deferred.
- Python and JavaScript mock tests cover all four operations, failure paths and UI permissions. Packaged alpha.2 live HA verification remains pending.

## 0.3.0-alpha.1 – native quiet hours and schedule display

- Add a dedicated **Zeitpläne** tab with native DND start/end and enable state, plus a read-only list of robot-side cleaning schedules.
- DND time and switch commands were verified on a physical DEEBOT 900 by writing, reading back, restoring and verifying the original values. The packaged controls use one write per action, with HA permission, docked-state and stale-revision checks, private pre-write backup and full readback.
- Existing robot schedules remain unchanged: two `ModSched` payload variants were rejected by the tested firmware. No native schedule write or HA-managed schedule is exposed. Partial weekday bitmasks are displayed without guessing their weekday order.
- DND is a native robot setting, not a global HA block on manual/automatic cleaning actions; its behavior in every cleaning mode has not been validated.
- Local Python and JavaScript mock tests cover new protocol, authorization, readback and UI behavior. Live HA testing of the packaged changes is pending.

## 0.2.0-alpha.4 – user and administrator permissions

- Normal authorized HA users may view maps, inspect rooms and control cleaning. Read-only users cannot initiate cleaning.
- Server-side per-request checks require read access to the actual vacuum and map; direct cleaning additionally requires control of the actual vacuum.
- Boundary changes remain administrator-only; hide editing controls and block pointer edits and direct unauthorized save calls.
- Only disclose the companion entity and room names as permitted.
- Includes all alpha.3 native room mapping changes; no separate alpha.3 installation needed. Mock authorization and frontend tests passed; live HA testing pending.

## 0.2.0-alpha.3 – native HA room mapping

- Companion vacuum entity with native HA segment mapping and single-room `vacuum.clean_area` automation support.
- Original Ecovacs integration remains unchanged; ordinary supported controls are forwarded.
- Revalidate current legacy room geometry before cleaning; refuse stale mappings, multiple segments and ambiguous duplicate starts.
- Details button opens the companion's HA dialog; mapped HA area names appear in the room view.
- Mock tests for permissions, lifecycle-independent state mirroring, segment IDs, safe single-room dispatch and stale mappings. Live HA validation still pending.

## 0.2.0-alpha.2 – integrated vacuum controls

- Live vacuum state and native start/pause, stop and return-to-dock controls in every map mode.
- Separate and confirmed full-clean start; keep targeted room and rectangle cleaning independent.
- Prevent a full-clean start while boundary edits are unsaved or a targeted start is pending.
- Mock frontend tests; real-HA validation of the new controls and targeted resume still pending.
- Document successful alpha.1 hardware use (selected room and rectangle cleaning; no-go zones can limit accessibility).


## 0.2.0-alpha.1 – interactive cleaning map preview

- Read legacy XML room set `sa` and room polygons independently of virtual boundaries.
- Add separate room selection and rectangle cleaning modes, preserving all boundary-editing functionality.
- Direct local `SpotArea` commands use either `mid` (room ID) or `p` (rectangle). The legacy commands, including return to dock, have been tested on physical hardware.
- Check docked state and map revisions, confirm the intended target, and read back the reported cleaning mode. Never retry an ambiguous start automatically.
- Automated protocol, mock backend and geometry tests. New HA UI and touch behavior are not yet hardware-validated. Single room/rectangle with one pass only for now.


## 0.1.0 – first experimental release

- Local Home Assistant integration and interactive SVG boundary editor for the DEEBOT 900 (ls1ok3), using Bumper.
- Read, create, select, move, resize and delete virtual boundaries.
- Confirmed writes with a revision check, pre-write local backup and readback verification.
- First successful end-to-end test: HACS custom repository installation, device selection, SVG alignment, moving/resizing a test boundary, adding another boundary, deleting both and verifying the remaining four.
- The changed boundary was also observed on the native Ecovacs map.

Tested on one DEEBOT 900 installation with Home Assistant Core 2026.12.3 and Bumper app 0.4.2. Still experimental: touch, backup restoration, reliable automatic native-map refresh without reload, HACS update flow and other models remain unverified. At least one existing boundary is required. Deleting the final boundary is intentionally disabled. Virtual boundaries are not a substitute for physical fall protection.

No runtime behavior changed from 0.1.0-alpha.1; this release updates version metadata and the documentation to reflect the first hardware test.

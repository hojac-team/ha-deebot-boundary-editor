# Roadmap

## 0.1 – first experimental release
- [x] GetMapSet / PullM / SetM protocol proof of concept on DEEBOT 900 (ls1ok3).
- [x] Interactive SVG overlay, draft editing, confirmation, revision guard, backup and readback verification.
- [x] Validate UI setup, SVG alignment, mouse editing, adding and removing test boundaries, and save/readback on a physical DEEBOT 900.
- [x] Confirm installation through a HACS custom repository.
- [ ] Confirm native map refresh without integration reload, touch interactions, backup restoration and HACS update flow.

## 0.2 – interactive cleaning map
- [x] Legacy room set (`sa`) and room polygon readout hardware verified.
- [x] Legacy `SpotArea` cleaning with room ID and custom rectangle hardware verified.
- [x] Preview: separate boundary, room selection, and rectangle modes; confirmation and target readback.
- [x] Validate the first packaged preview on HA (room readout, selected room and rectangle cleaning).
- [x] Common native vacuum controls in all map modes (alpha.2; live test pending).
- [ ] Validate native controls, targeted pause/resume and touch interactions.
- [x] Companion HA vacuum exposing legacy room segments, native area mapping and single-room `vacuum.clean_area` actions (alpha.3, mock-tested).
- [x] Role-aware dashboard with HA read/control permissions and administrator-only boundary writes (alpha.4, mock-tested).
- [ ] Validate ordinary-user tablet access, native HA area assignment and room cleaning on hardware, including map-refinement behavior.
- [ ] Named persistent rectangle presets; multi-room selection and multiple passes after hardware validation.
- [ ] Review any remaining fan-speed and locate controls in the card.
- [ ] Zoom, pan and full-screen editor.

## 0.3 – native quiet hours and schedules
- [x] Read native robot schedules and DND settings on a physical DEEBOT 900.
- [x] Verify native DND time changes and on/off switching with readback and restoration.
- [x] Add read-only schedule list and administrator-only DND controls with revision checks, backup and readback (alpha.1; mock tested).
- [x] Live HA test of the alpha.1 DND and schedule tab; a second disabled native timer was displayed.
- [ ] Validate ordinary-user access to settings and DND behavior across cleaning modes.
- [x] Exact legacy native schedule payloads, Sunday-first bit order and full create/modify/enable/disable/delete hardware verification.
- [x] Native weekly full-clean schedule editor (alpha.2; mock-tested, live HA card validation pending).
- [ ] Test the packaged alpha.2 controls on HA; verify behavior at a scheduled start.
- [ ] Scheduled room cleaning with safe treatment of changing room IDs, and one-time schedules; evaluate quiet-time enforcement separately.

## Later – backup and coordinates
- Backup export/import and preview before restore.
- Optional coordinate input and Home Assistant actions with explicit write safeguards.
- Investigate safe behavior for an empty boundary list.
- Additional XML models only after hardware validation.

## 0.4 – CAD/DXF layer
- Import a local DXF floor plan and convert suitable layer geometry to SVG.
- Select architectural layers (walls, doors, windows, room labels); exclude drawing frames, furniture and other irrelevant details.
- Align surveyed floor plan to the robot's map via translation, rotation, scaling and coordinate-axis orientation. Use at least two reference points and an independent third point to estimate alignment error.
- Support an adjustable overlay transparency and optional display of missing or incomplete detected walls.
- Keep edits in robot coordinates and make proposed virtual boundaries visually reviewable.
- **Do not overwrite the robot's SLAM map.** DXF is initially a visual reference only; editing or augmenting the robot's actual navigation map is a separate, unverified research task. Missing walls may optionally be represented as manually confirmed virtual restrictions.

## Later exploration
- Room naming and further room management, if supported by the device protocol.
- Support additional DEEBOT models after hardware validation.

Do not upload private household floor plans, real device IDs, access tokens, or real map coordinates to this repository. Use synthetic fixtures.

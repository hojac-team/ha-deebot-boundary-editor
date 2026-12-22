# Roadmap

## 0.1 – initial alpha
- [x] GetMapSet / PullM / SetM protocol proof of concept on DEEBOT 900 (ls1ok3).
- [x] Interactive SVG overlay, draft editing, confirmation, revision guard, backup and readback verification.
- [ ] Validate UI setup and native map refresh against a real HA instance.
- [ ] Test touch and mouse interactions; test restoring and removing a test boundary.
- [ ] Confirm HACS installation and update flow.

## 0.2
- Backup export/import and preview before restore.
- Optional coordinate input and Home Assistant actions with explicit write safeguards.
- Investigate safe behavior for an empty boundary list.
- Additional XML models only after hardware validation.

## 0.3 – CAD/DXF layer
- Import a local DXF floor plan and convert suitable layer geometry to SVG.
- Select architectural layers (walls, doors, windows, room labels); exclude drawing frames, furniture and other irrelevant details.
- Align surveyed floor plan to the robot's map via translation, rotation, scaling and coordinate-axis orientation. Use at least two reference points and an independent third point to estimate alignment error.
- Support an adjustable overlay transparency and optional display of missing or incomplete detected walls.
- Keep edits in robot coordinates and make proposed virtual boundaries visually reviewable.
- **Do not overwrite the robot's SLAM map.** DXF is initially a visual reference only; editing or augmenting the robot's actual navigation map is a separate, unverified research task. Missing walls may optionally be represented as manually confirmed virtual restrictions.

Do not upload private household floor plans, real device IDs, access tokens, or real map coordinates to this repository. Use synthetic fixtures.

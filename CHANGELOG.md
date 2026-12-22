# Changelog

## 0.1.0 – first experimental release

- Local Home Assistant integration and interactive SVG boundary editor for the DEEBOT 900 (ls1ok3), using Bumper.
- Read, create, select, move, resize and delete virtual boundaries.
- Confirmed writes with a revision check, pre-write local backup and readback verification.
- First successful end-to-end test: HACS custom repository installation, device selection, SVG alignment, moving/resizing a test boundary, adding another boundary, deleting both and verifying the remaining four.
- The changed boundary was also observed on the native Ecovacs map.

Tested on one DEEBOT 900 installation with Home Assistant Core 2026.12.3 and Bumper app 0.4.2. Still experimental: touch, backup restoration, reliable automatic native-map refresh without reload, HACS update flow and other models remain unverified. At least one existing boundary is required. Deleting the final boundary is intentionally disabled. Virtual boundaries are not a substitute for physical fall protection.

No runtime behavior changed from 0.1.0-alpha.1; this release updates version metadata and the documentation to reflect the first hardware test.

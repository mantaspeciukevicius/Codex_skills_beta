# Miniature Rigid Assembler v0.3.3

ChatGPT/Codex plugin for manual/reference-guided assembly of scanned tabletop miniatures. Original STL bytes, Blender mesh geometry/topology, dimensions and individual source mesh objects remain unchanged. **Never rescale, remodel or silently fuse pieces.** Uses Blender for local headless rigid transformations. Geometry integrity does not prove anatomical correctness.

## Requirements and connection

- Blender 3.6+ with STL importer available. Blender 4.1+ has native `wm.stl_import`.
- Python 3.10+ for the local MCP server; no pip packages needed on the host. Blender ships NumPy for local candidate scoring and contact sheets.
- A client supporting stdio MCP plugins locally (e.g. Codex CLI). Simply installing this plugin in a ChatGPT account does not grant cloud ChatGPT access to local Blender.
- `BLENDER_BIN` optional Blender executable path; `MINI_ASSEMBLY_ROOT` optional path jail (defaults to home). Never store unrelated private files in the working project root.

The installed `.mcp.json` now launches `server/v3_mcp_server.py`; that launches `server/v3_worker.py` inside Blender. It **loads and extends the existing v0.2** `server/mcp_server.py` and `server/blender_worker.py` rather than replacing them. Preserve all four scripts. Restart the local MCP client after installing/updating this package.

Example manual Codex registration after extracting the full plugin package:

Windows PowerShell:

```powershell
$plugin = "$env:USERPROFILE\miniature-plugins\miniature-rigid-assembler"
$project = "$env:USERPROFILE\Documents\KriegAssembly"
New-Item -ItemType Directory -Force -Path $project | Out-Null
codex mcp add blender-mini-assembler --env "MINI_ASSEMBLY_ROOT=$project" -- python "$plugin\server\v3_mcp_server.py"
codex mcp list
```

Ubuntu:

```bash
codex mcp add blender-mini-assembler --env "MINI_ASSEMBLY_ROOT=$HOME/KriegAssembly" -- python3 "$HOME/miniature-plugins/miniature-rigid-assembler/server/v3_mcp_server.py"
codex mcp list
```

If the older `blender-mini-assembler` was already registered, update/remove that **single local connection** before adding the new one; do not run duplicate servers under the same name. Check `codex mcp --help` for your installed Codex CLI's supported update/remove syntax. This is a local runtime, not a network service.

## Manual-first, low-token workflow

1. Interpret user-provided *exact* assembly manual page(s), current scan meshes and reference photos once; keep a compact reference/loadout pose record. Blender MCP tools cannot interpret manual photographs by themselves.
2. Use `create_assembly` or `baseline_blend` once, then `assembly_digest` (short part inventory and source SHA verification).
3. Fit torso/legs/head first; wrists/weapon and backpack next. Use `detect_joints` only for ambiguous interfaces and prefer manual-confirmed connector frame anchors.
4. `propose_joint_fit` generates rigid, no-scale alternatives; `rank_fit_proposals` scores local nearest-surface match and optional explicit manual orientation checks; `refine_rigid_fit` can conservatively improve a plausible pose within a declared joint region. **None of these certifies anatomy or saves a pose.**
5. `preview_fits` renders up to four alternatives in **one comparison sheet**, without modifying input. Review manual + scan and select the correct candidate.
6. To reject a candidate, `compare_checkpoints` identifies moved parts; resume the previous reviewed `.blend` rather than deforming or overwriting it. Supply verified `front_world` and `up_world` for anatomically oriented images when model axes differ from Blender defaults. Commit with `set_part_transforms` or `transform_group` to a new stage. Saving actions now stage, verify, and promote only after source SHA/mesh-scale/stationary-pose checks pass. Output `.blend` remains separate original scan meshes.
7. `reference_pose_audit` validates optional explicit manual-derived axis constraints; `surface_contacts` diagnoses penetration/gaps near the *actual* joint. `review_sheet` produces one labeled six-view PNG and originals; `verify_delivery` checks integrity, sources, and supplied constraints. Finish with one retained `.blend` and one contact sheet per loadout.

## Key limitations

- Joint detection uses bounded, grouped **planar surface samples**. False positives such as armor panels and cloth decorations are expected. Read actual cuts and the manual. It does not identify anatomy automatically.
- Rigid fitting minimizes only defined geometric mismatches; symmetrical joints can have multiple orientations. No automatic pose chosen without review. Optional ICP is conservatively step-bounded and must be visually approved.
- A result based on a baseline `.blend` cannot independently authenticate the original STL geometry if the raw STLs were not supplied. Source hash checking applies to STLs referenced by original `create_assembly` records.
- The latest v0.2 core still handles contact diagnostics and normal renders. v0.3 supplies faster one-sheet delivery and staged saving. No automatic PDF rasterization, semantic image recognition or full automatic anatomy guarantee is included.
- `refine_rigid_fit` uses a local ROI and cannot guarantee watertight fit, printability or accuracy when the intended mating surfaces are not specified.

## Tests

Pure Python server/protocol checks (no Blender needed):

```bash
python -m unittest discover -s tests -v
```

Actual end-to-end Blender test, **when Blender is installed**, run from plugin root:

```bash
blender -b --factory-startup --python tests/blender_regression.py -- .
```

Tests include synthetic mesh baseline, uncompromised source file, stationary unselected part, candidate detection and proposal, good/bad manual orientation check, multi-angle contact sheet, non-destructive candidate preview and delivery audit. Only call Blender functionality verified after running the actual regression in the target client.

## Manual photo angle matching

Match the camera to fixed body landmarks before comparing weapon tip height and grip-to-tip angle. Check roll, joint seating, and clearance in a second view. After correcting a pose, regenerate and verify the print STL and render. See the [camera-matching guide](skills/miniature-reference-planning/references/photo-angle-matching.md).

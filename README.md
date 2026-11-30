# Codex Skills Beta

Reusable Codex skills for assembling scanned tabletop miniatures in Blender. The repository includes standalone instructions and the **Miniature Rigid Assembler** plugin, which bundles the skills with a local Blender server.

## Get started

- **Use the full plugin** for fitting parts, rendering comparison views, and preparing print files. Follow the [plugin setup guide](plugins/miniature-rigid-assembler/README.md) to connect Codex to your local Python and Blender installations.
- **Use the standalone skills** for reference planning, joint fitting, and assembly review. Copy the three folders under [`skills/`](skills/) together into your project's `.agents/skills/` directory so their cross-links work. Tasks that call Blender tools need the server from the plugin.

## What the plugin covers

| Skill | Purpose |
| --- | --- |
| [Reference planning](plugins/miniature-rigid-assembler/skills/miniature-reference-planning/SKILL.md) | Identify manual panels, part choices, and pose cues. |
| [Joint fitting](plugins/miniature-rigid-assembler/skills/miniature-joint-fitting/SKILL.md) | Fit the actual sockets and seams while preserving scan geometry. |
| [Rigid assembly](plugins/miniature-rigid-assembler/skills/rigid-miniature-assembly/SKILL.md) | Assemble editable Blender models with rigid transforms. |
| [Variants](plugins/miniature-rigid-assembler/skills/miniature-variants/SKILL.md) | Build and review distinct loadouts from shared body assemblies. |
| [Resin preparation](plugins/miniature-rigid-assembler/skills/miniature-resin-preparation/SKILL.md) | Check cavities and validate the exported solid STL. |
| [Delivery](plugins/miniature-rigid-assembler/skills/miniature-delivery/SKILL.md) | Package the Blender file, print STL, JPG render, and source parts. |

## Comparing a pose with the manual

Use the [manual photo angle guide](skills/miniature-reference-planning/references/photo-angle-matching.md) to match the camera using fixed body landmarks. Compare the projected tip height and grip-to-tip angle, then check roll, joint seating, and clearance from a second view. When a pose changes, regenerate and verify the corresponding STL and render.

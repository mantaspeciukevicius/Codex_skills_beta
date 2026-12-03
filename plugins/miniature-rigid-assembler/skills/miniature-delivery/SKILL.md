---
name: miniature-delivery
description: Package each final scanned figure or loadout with one editable Blender file, solid resin-print STL, JPG render, and source Parts folder. Verify the package and preserve the original scans.
---

# Minimal validated delivery

## Final figure folder

Use one folder per figure or distinct loadout under the requested destination. A figure with multiple loadouts can have a parent folder containing the individual loadout folders. Each final folder contains exactly these entries.

```text
Figure or Loadout/
  Figure or Loadout.blend
  Figure or Loadout.stl
  Figure or Loadout.jpg
  Parts/
```

- Save and reopen the latest editable Blender assembly with the scanned parts as separate objects. Include the user's saved pose edits.
- Prepare the solid print STL from that assembly using [miniature-resin-preparation](../miniature-resin-preparation/SKILL.md).
- Render the current assembly to a single JPG. Use a six-view sheet when multiple angles are useful.
- Copy only the original scans used in that figure or loadout into `Parts/`. Verify the copies against the source bytes and keep the originals at their existing paths. Where supported, store source references relative to the Blender file so the package can move as a unit.

Keep drafts, temporary meshes, diagnostics, pose JSONs, and additional review views outside final figure folders. Use a staging location when reopening a package or while resolving a failed delivery check.

Before delivery, check the folder inventory and run `verify_delivery`. Verify mesh signatures, scales, source and packaged part hashes, untouched-part matrices, and manual-derived orientation cues if supplied. Visually check the render for correct weapon hand and palm, elbow, knee and foot, head seating, backpack joints, frame clipping, equipment and floating parts. Use contact distances to diagnose fits. If source STL references are absent, report the scope of the Blender baseline check.

For a multipart accessory, inspect a focused seam/end and bottom view at a readable scale; the six-view whole-figure sheet cannot substitute for this. Compare actual outer contours and rim/handle landmarks to the reference. Do not describe an intersecting, doubled or visibly open shell as closed. Treat `verified=true` as its reported integrity/axis scope, never as visual assembly acceptance. If the user rejects a delivery, mark its pose record rejected and refresh any matching render only from the user's saved corrected model; preserve their geometry and edits.

Check the evidence behind axis tests too: an assumed flat sole or upright arm does not become a manual requirement because its numerical check passed. Preserve intentional running/stepping angles shown by the reference or the user.

Mention exact output paths, which manual/loadout was used, unresolved joints, and whether images were actually reviewed. Be explicit when the Blender runtime or visual image inspection was unavailable. A passing integrity check is not sufficient to declare assembly success.

## Cleanup only if explicitly requested

Inventory first, distinguish originals from generated variants and unknown provenance, prepare exact keep/delete list, preserve all requested options and latest user edits. Render and hash-verify retained versions BEFORE deleting superseded generated checkpoints/galleries. Limit deletion to approved folders/files, do not remove ambiguous original parts, and report locked files. Do not delete files merely to optimize tokens or folder clutter.
## Resin print derivatives

For solid STL exports and hidden-void filling, use [miniature-resin-preparation](../miniature-resin-preparation/SKILL.md). Preserve the editable Blender source and verify the serialized destination STL. Report topology, sealed cavities, scoped open channels and exterior checks separately; a passing silhouette or manifold check is not universal cavity or surface verification.

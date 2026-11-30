---
name: rigid-miniature-assembly
description: Assemble multipart scanned tabletop miniatures against a user manual and reference photos in Blender, using rapid, rigid-only, auditable transformations with minimal redundant renders/tokens.
---

# Precision-first, low-token scanned miniature assembly

## Hard rules

Use ONLY source scanned parts; never create, delete, remesh, deform, decimate, join, Boolean, apply scale, mirror, edit vertices, or modify original STL bytes in the editable assembly. Every assembly movement is an object-level **proper rotation + translation only**. Keep source meshes separate in the editable assembly. For the final figure folder and its derived print STL, use [miniature-delivery](../miniature-delivery/SKILL.md). Respect the user's latest edited `.blend` and original manual or photo. Verify scan shape and the actual connection before using scanner axes or filenames as evidence. Use a separate working save to preserve the user's reviewed file. Check anatomical pose independently of geometry integrity.

## High-speed pipeline

1. Follow `miniature-reference-planning` to parse the manual's exact figure/loadout, collect referenced original parts, and record the anatomical frame and critical pose constraints ONCE in a compact pose plan outside source folders. Reuse rather than reread every page/image. Mark uncertainty rather than hallucinating missing views.
2. Establish baseline with `create_assembly` (preferred original STLs) or `baseline_blend` from newest untouched `.blend`. If baseline exists, reuse. `assembly_digest` is preferred to verbose `inspect_assembly`; note scene units and integrity/provenance. Identify original component inventory.
3. Lay out coherent **core skeleton** first (torso/pelvis, legs/feet, head), then arms, wrist/weapon chain, backpack and accessories. Preserve correct handedness, soles, knee fronts, finger/palm surfaces, rifle barrel and any integral details.
4. Known verified poses: reuse source-matched absolute matrices with `set_part_transforms`; do not blindly transplant matrices between recentered scans. For existing connected clusters use `transform_group`. For ambiguous joints, invoke `miniature-joint-fitting` and candidate analysis; do NOT run expensive detection over every mesh if the manual/fit is already obvious.
5. For hard joints use `detect_joints` limited to the two parts and `propose_joint_fit` with user/reference-verified anchor surfaces whenever possible. Candidates are heuristic planar patches, not automatic joint recognition. Use `rank_fit_proposals` on a small, manually identified joint ROI and optionally `refine_rigid_fit` for a conservative rigid ICP correction; neither determines anatomy. Preview no more than FOUR plausible twists per trial with `preview_fits` (1â€“2 targeted views); inspect contact sheet. Choose based on source/manual and physiology, not best distance alone. If two trials reject the connection hypothesis, re-inspect scan/manual rather than stacking arbitrary translations.
6. For anatomically oriented views, supply verified `front_world` and `up_world` to `review_sheet`/`preview_fits` (otherwise panels follow Blender default -Y front and +Z up). Only commit the reviewed option using `set_part_transforms` or `transform_group` to a NEW output. v0.3 validates original source hashes, scale/mesh fingerprints, stationary nonselected parts, and stage-before-promotion. `reference_pose_audit` validates explicit manual-derived world-axis cues; do not infer them silently. Use `surface_contacts` for opposing actual joint ROIs, not decorative surfaces.
7. Finalize using one `review_sheet` of 6 views, focused close-up only for remaining suspect joints. Check every cut interface, wrist orientation, sole, knee, head location, backpack seating, floating accessories, weapons and protrusions. Inspect the contact-sheet image, not just its filesystem path. Run `verify_delivery` and report integrity / manual constraints / surface fit separately. A contact metric is never visual approval.

## Minimal output and budget

For complementary accessories, use the [accessory-shell checks](../miniature-joint-fitting/references/accessory-shells.md) before declaring the joint finished. When the user corrects an assembly, compare the saved revision and preserve it; a rejected agent pose must not remain the canonical template for future variants. Distinguish source preservation from actual joint acceptance in both evidence records and the final response.

- Reuse small pose JSON (source paths+hashes, manual step numbers, joint ROI/frames, absolute transform, manual evidence). No per-iteration full mesh dumps, repeated manual narration, six separate images, lengthy logs, or hundreds of candidates.
- One `assembly_digest` upfront; one concise change summary per accepted joint; at most 4 preview proposals; 6-view sheet at major pose change/final. Use compact `include_images` preferences only when relevant to old render tool; v3 sheets return ONE composite image.
- Prefer one current editable `.blend` and one validated final contact sheet per loadout; use temporary folders for trials. Never delete any original or prior approved output absent explicit cleanup permission. For rejected changes, use `compare_checkpoints` to identify unintended movement and resume from the last accepted `.blend` (no destructive rollback).
- If the manual's angle is impossible to read or connectors are ambiguous, state the exact unresolved joint and needed view rather than promising fully automatic assembly.

## Boundaries

Geometry+scale audit and SHA-256 verification establish source preservation, not anatomical fit, valid print assembly, or uniqueness of a registration solution. `detect_joints` scores sampled planar patches; false positives on armor and cloth are expected. `propose_joint_fit` returns proper rigid transforms and equal-twist possibilities, not autonomous anatomical judgment. Base tooling requires Python 3.10+, Blender 3.6+, local MCP connection; ChatGPT account installation alone cannot run Blender on the user's computer. Read the narrower fitting/variants/delivery skills only as needed.



## Separate print preparation

When the user requests Boolean union, remeshing or internal cavity filling for printing, route to [miniature-resin-preparation](../miniature-resin-preparation/SKILL.md). These operations apply to derived print meshes, not the rigid source assembly.

For orientation review, use the [manual camera and landmark method](../miniature-reference-planning/references/photo-angle-matching.md). Keep the matched camera fixed across candidate poses and verify the joint from a second view.

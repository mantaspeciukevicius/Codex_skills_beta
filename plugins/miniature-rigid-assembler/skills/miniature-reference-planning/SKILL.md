---
name: miniature-reference-planning
description: Convert scanned-miniature assembly manuals, photographs and user-marked revisions into a minimal, evidence-grounded joint and pose plan for accurate, low-token Blender assembly.
---

# Manual-first assembly evidence plan

For a running or stepping figure, distinguish a lifted foot, toe contact and full-sole support from the actual reference. Do not flatten a sole or level the whole figure merely to satisfy a convenient world-axis test. Label inferred constraints as assumptions; do not call an axis "manual-derived" unless the manual, reference or user correction actually supports it. A passing test cannot validate the assumption used to create it.

Work from the specific user's manual and their latest reference images, not unrelated kit illustrations. Inspect the relevant pages/images ONCE, identifying exact build step, variant (Trooper/Gunner/Vox/Sergeant), all required scanned parts, integral vs separate hands/equipment, front-facing direction, handedness, weapons/grips, silhouette, exposed joints and assembly order. If a page number or part label is unclear, mark it ambiguous; do not fabricate a scan label, dimension, or vector.

Use a compact scratch record, not repeated prose, modeled on [manual pose record](references/manual-pose-record.md). Record per joint: moving part, fixed part, manual page/diagram, visual cues (sole/toe/palm/grip/knee), connector feature (mouth/base/tangent), confidence as *evidence-dependent*, observed/pending orientation and alternatives. When scan-specific 3D anchor centers/normals/tangents become available, store them in world or source-local units clearly; reference image coordinates alone are not valid Blender coordinates.

For a readable manual matching an unchanged scanned kit, use direct verified pose reuse and `reference_pose_audit`. For connector geometry not resolved from manual, compare joint candidate patches with real cut geometry, propose rigid poses, and inspect quick contact-sheet previews. Prioritize locking torso/legs/head before accessory chains. Always favor actual current scans over aesthetically plausible invented details.

**Token budget:** inventory/loadout plan once, digest once, one joint at a time, ≤4 proposed twists only when ambiguous, 1–2 close-up views for joint candidates, 6-view contact sheet once for final assembly. Do not re-describe manuals after every action. If confidence low, request one precise additional close-up rather than generating unbounded alternatives.

Do not claim automatic manual image parsing by the Blender MCP tools: visual interpretation belongs to the agent with supplied images/manual. Numerical axis checks are only as correct as explicit constraints extracted from verified references.

For angle-sensitive poses, follow [camera and landmark matching](references/photo-angle-matching.md) before deriving the pose from the manual.

For a multi-variant review, track each manual panel and record which saved poses changed. A discrepancy remains open until the corrected Blender pose and its print and render derivatives pass verification.

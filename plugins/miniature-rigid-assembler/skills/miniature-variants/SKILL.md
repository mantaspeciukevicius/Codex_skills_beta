---
name: miniature-variants
description: Produce distinct scanned miniature loadouts from verified body assemblies while preserving exact original geometry, pose and user-selected manual options.
---

# Fast loadout variants

Read the exact manual option and build a compact inventory of shared body, torso variant, weapons, integrated hands, arms, backpack and specialist equipment. Respect user-selected loadout and original part IDs. No double-hand/weapon or unwanted Comms-only details. Keep each variant in a separate output `.blend`, while originals stay where they are. Do not reset a locked baseline to force an incompatible replacement.

Use a verified prior pose record only when component source hashes and local-coordinate frames match. For recentered or differently scanned equivalents, establish proper rigid registration and inspect residuals; no scaling to close gaps. Bring over confirmed torso/pelvis/head/leg matrices first, then solve shoulders/wrists/weapon chain together using manual cues and `miniature-joint-fitting` only on changed joints.

A user-rejected delivery is not a verified variant base. Prefer the saved user-corrected source, inspect the relative joints they changed, and record acceptance/evidence separately from geometry audit status. Do not propagate the prior bag, coat, leg or arm errors into a new loadout.

If the user applied a rigid transform into vertices, the old locked mesh fingerprint can be stale while the physical shape is unchanged. Confirm this by read-only rigid registration and topology checks. For a new locked variant, import the original STLs into a fresh assembly and transfer the registered corrected world poses; do not reset the old baseline or edit the user's saved model to make an audit pass.

Prefer one `assembly_digest`, at most four preview hypotheses per ambiguous joint, targeted images and one final six-panel `review_sheet` per finished loadout. Commit accepted pose into a new verified version; check stationary shared-part transforms and source hashes, plus reference-axis constraints when available. Deliver the precise current figure, not recycled renders from another loadout. Only delete superseded output on explicit cleanup request.

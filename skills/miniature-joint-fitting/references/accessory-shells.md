# Complementary accessory shells

Applies to scanned bags, medical cases, armor shells, containers and similar multipart accessories, for any miniature range. The Krieg Medic case is an observed failure example, not a universal pose.

## Identify the pieces before fitting

Label visible external front/back, handle/top, bottom, side ends and the actual internal mating rim. A broad flat surface may be a recess floor, external panel or ordinary scan flattening. A matching centroid, normal or PCA axis cannot identify the correct side, insertion depth or 180-degree choice. If uncertain, isolate the pair and mark the suspected faces by color or ray-pick their coordinates instead of repeatedly reinterpreting an unchanged full-model image.

Keep an integrated arm/hand/front shell fixed when that pose is user-corrected. Fit the detached half to it. Choose at least three non-collinear, feature-matched locations spread across the seam, such as both upper rim ends and a lower corner; include an asymmetric feature to resolve orientation. Fit a proper rigid transform only. If landmark spacing or contours conflict, recheck the feature identity and source scale; do not hide the conflict by scaling or penetration.

## Judge the complete seam

Inspect a close end/side view and the bottom, plus the marked external face. Require the two halves to form the intended single outer outline: aligned rim ends, a continuous bottom and side curve, correct handle clearance, and any tabs seated in their actual counterparts. Reject crossed panels, duplicate offset bottoms, a raised rim covering the emblem, an exposed internal negative cast, or a half merely buried in the other. These are visible failures even when nearest-distance and mesh-integrity checks pass.

An orthographic full-figure sheet is not sufficient to check a small accessory. Preserve one focused seam comparison with the evidence record. A diagnostic color per part can reveal which object owns a protruding surface; a neutral render helps assess the resulting silhouette. Neither replaces comparison with the user's corrected views.

## Solver limits

Use bounds/PCA only to initialize orientation. Use nearest-surface/ICP only after actual seam landmarks agree, with a local ROI and limits expressed at the seam, not the distant STL origin. Compare known landmark errors and the whole outline before/after refinement. Reject a lower numerical residual if it worsens a known rim, tab, handle or bottom. After two rejected fits, revisit the marked surfaces; do not keep changing depth/normal hypotheses from memory.

## Learning from a correction

Record what the corrected images demonstrate separately from what the saved geometry measures. Compare the detached-half transform relative to the fixed half; whole-model motion cancels. Record source hashes, frame convention, evidence and residuals before storing a reusable matrix. If edits are unsaved, source ordering changed, or geometry/scale differs, do not invent a measured correction. Do not reuse a rejected pose because its old audit said verified.

Applied rigid user edits change local mesh coordinates, so raw object matrices and old local landmark coordinates can give a false comparison. Use the explicit read-only registration mode when topology/vertex correspondence remains exact; reject unexplained residuals, scaling, reflection or deformation. To render a before/after from source-frame matrices, import the original parts into a disposable scene. Applying source-frame matrices to the already baked corrected mesh applies the local correction twice and can put a shell out of frame. Check that both pieces are visible in each comparison panel before interpreting it.

In the Medic A61/A62 failure, the agent accepted visibly crossed case halves and protruding internal/rim features, then described the case as closed. The user's corrected case shows the intended continuous rounded end, bottom, handle alignment and external emblem. This lesson invalidates that delivery's accessory fit; it does not establish a fixed rotation or offset for other sources.

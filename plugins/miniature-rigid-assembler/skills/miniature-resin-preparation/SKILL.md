---
name: miniature-resin-preparation
description: Prepare assembled scanned miniature Blender models as solid resin-print STL derivatives while preserving exterior details, with cavity classification and exported-file validation.
---

# Solid resin derivatives

Use this workflow for hidden-void filling and Boolean print exports from existing assemblies. Keep rigid assembly and original scan geometry unchanged; perform print operations only on derived copies. Read [cavity validation](references/cavity-validation.md) before filling.

Inventory the latest user-edited Blender sources and exact output paths. Hash sources and back up existing STLs with a manifest before replacing anything. Extract evaluated world-space geometry from those sources rather than repeatedly processing an older STL. Reopen saved sources when checking user changes.

Distinguish sealed internal voids, open internal assembly channels, and intentional exterior recesses. Preserve exterior details and negative spaces when requested. An open bag, muzzle, coat-to-leg recess or arm/body gap is not automatically a defect. Classify ambiguous pockets using sections and source-part context before filling.

Build a reversible pilot for each genuinely different body/accessory geometry. Use exact Boolean union where viable. Local filling masks must be constrained to demonstrated internal regions; a whole-assembly convex hull or multi-axis hole fill can bridge exterior gaps. Global voxel remeshing is unsuitable when exterior preservation cannot tolerate its changes. Document resolution and any local precision repair.

Validate the actual serialized STL, not only Blender or an intermediate mesh. The bundled read-only tool `scripts/audit_stl.py MODEL.stl --report REPORT.json` checks mesh topology and reports disconnected shells and reversed-shell evidence. It does not detect all open pockets or certify printability. Run in a Python environment with numpy and trimesh installed.

Inspect matched source/final exterior views, focused problem areas, and capped cross-sections through filled regions. Silhouette equality alone does not prove unchanged exterior surfaces. Investigate surface differences even when outlines pass. Audit open channels independently of closed contour tests, with recorded regions, resolution and tolerances.

Promote only validated candidates, verify destination hashes after replacement, and preserve source hashes. Record PASS, FAIL or UNKNOWN separately for topology, sealed cavities, scoped open cavities, exterior preservation and physical printing. Never translate a limited check into an unrestricted claim such as "all cavities removed" or "perfect".

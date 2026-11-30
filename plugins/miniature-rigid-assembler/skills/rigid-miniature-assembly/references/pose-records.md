# Reusable pose records

Keep compact facts outside the parts folders: source relative path and SHA-256, mesh fingerprint/counts, existing scale/world metric, scene units, anatomy axes and row-major affine source-to-world matrix (column-vector convention).

For each connector record source-local center, outward normal, optional tangent/major axis, ROI bounds and the actual mesh feature or reference used to identify it. Distinguish socket mouth, floor, boss tip and base; they are different depth references. Record counterpart, inspected views and unresolved contacts. Do not mark a user-rejected pose canonical merely because geometry checks passed.

If the user applies a rigid transform into vertices, old local landmarks no longer apply. Use proper rigid registration from corresponding unchanged vertices when ordering matches, otherwise verified features. Check determinant +1, unchanged linear metric, maximum/RMS residual in stated units and size ratio. Numerical-precision residual is evidence; unexplained residuals or differing size are not permission to scale.

Reuse matrices only for matching source frames/hashes or after verified registration. Prefer a small pose JSON and concise changed-part summaries to repeated full inventories, mesh dumps and render galleries. Portable plugin instructions must not hardcode this user's Windows paths or one model's magic offsets.

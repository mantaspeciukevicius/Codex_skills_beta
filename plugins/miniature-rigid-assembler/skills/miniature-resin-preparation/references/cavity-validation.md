# Cavity filling without changing the outside

## Failure modes observed

- A watertight union may still contain inward-facing closed shells or a hollow body connected to the outside through a narrow channel. Manifoldness and closed horizontal contours alone cannot establish solidity.
- Whole-model hulls, multi-axis slice filling and broad waist filling can create columns between arms and equipment or fill intentional coat/leg recesses. A mask inside a convex hull is not evidence that it is inside the intended solid.
- A cutaway hole is not sufficient evidence of an internal cavity: it may be an exterior recess cut through by the plane. Compare source parts and trace its connection before changing it.
- Eighteen matching render silhouettes are useful regression evidence, not a proof of full surface equality. Visible interior walls can change without affecting outlines.
- A valid indexed mesh can develop degenerate faces or nonmanifold edges after STL float32 serialization and coordinate welding. Reimport the file that will actually be delivered.

## Practical evidence

Establish source geometry and bounds before processing. Inspect signed shells with consistent winding; inward-facing nested shells are cavity evidence, while mixed or inconsistent winding requires diagnosis. Do not blindly delete every negative component without understanding nesting and orientation.

For an open body channel, define a source-derived local envelope and explicit region of interest. Below the torso, preserve nonconvex body/coat boundaries. At a demonstrated central torso opening, a locally bounded hull can be useful, but must be reviewed around the channel mouth and protected rim. Model-specific seeds, heights and offsets from a prior figure are not reusable defaults.

Check both closed slice holes and open concavity residuals. Sample at more than one slice phase; record spacing, minimum detectable area, excluded seam bands and the full checked region. Narrow or oblique channels can evade one sampling grid. Unchecked regions remain UNKNOWN. Physical resin trapping also depends on print orientation and cannot be certified by topology alone.

Use identical cameras, lighting and scale for source/final comparisons. Examine surface differences and close views of arm/body, case/body and coat/leg gaps; add sections in another direction where ambiguity remains. Quantitative surface comparisons need spatial classification so that intended internal cap changes are not mistaken for exterior damage.

Precision cleanup should be measured and local. Existing-coordinate welding or tiny degenerate-face repairs can be preferable to a global remesh, but document displacement, changed triangles and any added material. No fixed micrometre threshold is universally safe across model scales.

Reject a candidate immediately when it changes a protected outside region. Preserve it as rejected evidence outside final folders, return to clean source geometry and narrow the mask. Do not repeatedly enlarge a failed filler. Delivery reports should state exactly which regions passed and which were not checked.

# Lightweight reference-driven pose record

Store under work/scratch, not with immutable STL originals. Small JSON object per figure:

```json
{
  "loadout": "Krieg Comms Veteran / exact manual option",
  "reference": [{"manual_file": "<provided name>", "page": 2, "diagram": "B"}],
  "units": "BLENDER_NATIVE_NOT_ASSUMED_MM",
  "anatomical_frame": {"front": "derived from a readable diagram", "up": "derived from a readable diagram"},
  "parts": ["torso", "right_arm", "left_arm", "head"],
  "joints": [{"moving": "right_arm", "fixed": "torso", "feature": "cut shoulder surface", "evidence": "manual page 2 + scan cut", "manual_checks": ["glove palm faces weapon grip"], "status": "unresolved"}],
  "rejected_candidates": [],
  "accepted_pose_matrices": {}
}
```

Source-local frames and source hashes must accompany reusable absolute matrices; if original geometry was recentered or baked, never transplant matrices without proper rigid registration. For `reference_pose_audit`, use unit-length **verified** world-axis cues with the correct scene basis (local_axis plus expected_world_axis) and a stated tolerance. The presence of an image does not automatically provide an absolute 3D vector.

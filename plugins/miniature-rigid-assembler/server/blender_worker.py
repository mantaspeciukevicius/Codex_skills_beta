"""Blender-side worker for rigid-only multipart miniature assembly.
Called using: blender -b --factory-startup --python blender_worker.py -- job.json result.json
No third-party Python dependencies required inside Blender.
"""
import colorsys
import hashlib
import json
import math
import os
import struct
import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector, kdtree

BASE_KEY = "_mini_rigid_assembly_baseline_v1"


def fail(message):
    raise ValueError(message)


def mesh_fingerprint(mesh):
    h = hashlib.sha256()
    h.update(struct.pack("<III", len(mesh.vertices), len(mesh.edges), len(mesh.polygons)))
    for v in mesh.vertices:
        h.update(struct.pack("<3f", float(v.co.x), float(v.co.y), float(v.co.z)))
    for e in mesh.edges:
        h.update(struct.pack("<2I", *e.vertices))
    for p in mesh.polygons:
        h.update(struct.pack("<I", len(p.vertices)))
        for i in p.vertices:
            h.update(struct.pack("<I", int(i)))
    return h.hexdigest()


def matrix_data(obj):
    m = obj.matrix_world
    basis = [Vector((m[0][i], m[1][i], m[2][i])) for i in range(3)]
    return {
        "gram": [[float(basis[i].dot(basis[j])) for j in range(3)] for i in range(3)],
        "det": float(m.to_3x3().determinant()),
    }


def stats(obj):
    vertices = obj.data.vertices
    corners = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
    low = [min(p[i] for p in corners) for i in range(3)]
    high = [max(p[i] for p in corners) for i in range(3)]
    mid = [(low[i] + high[i]) / 2.0 for i in range(3)]
    return {
        "name": obj.name,
        "vertices": len(vertices),
        "faces": len(obj.data.polygons),
        "source_signature": mesh_fingerprint(obj.data),
        "location": [round(float(x), 6) for x in obj.matrix_world.translation],
        "world_center": [round(float(x), 6) for x in mid],
        "world_bounds_min": [round(float(x), 6) for x in low],
        "world_bounds_max": [round(float(x), 6) for x in high],
        "world_size": [round(float(high[i] - low[i]), 6) for i in range(3)],
        "object_scale": [round(float(x), 8) for x in obj.scale],
        "modifiers": [mod.name + ":" + mod.type for mod in obj.modifiers],
    }


def meshes():
    return sorted([o for o in bpy.data.objects if o.type == "MESH"], key=lambda x: x.name)


def source_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def make_baseline(sources=None):
    if BASE_KEY in bpy.context.scene:
        fail("This file already has a baseline; never replace it to hide changes.")
    parts = meshes()
    if not parts:
        fail("No mesh objects found for baseline.")
    baseline = {}
    for obj in parts:
        if len(obj.modifiers):
            fail("Modifiers on %r are not permitted in a rigid-only baseline." % obj.name)
        baseline[obj.name] = {
            "mesh_signature": mesh_fingerprint(obj.data),
            "matrix": matrix_data(obj),
            "source_stl": (sources or {}).get(obj.name),
        }
    data = {"schema": 1, "parts": baseline,
            "note": "Proves mesh and scale invariance relative to this recorded baseline, not against missing raw scans."}
    bpy.context.scene[BASE_KEY] = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return data


def get_baseline():
    raw = bpy.context.scene.get(BASE_KEY)
    if not raw:
        fail("No embedded baseline. Run create_assembly on STLs or baseline_blend on an original .blend first.")
    return json.loads(raw)


def audit():
    base = get_baseline()["parts"]
    current = {o.name: o for o in meshes()}
    issues = []
    for name in sorted(set(base) - set(current)):
        issues.append("MISSING ORIGINAL MESH: " + name)
    for name in sorted(set(current) - set(base)):
        issues.append("UNAPPROVED EXTRA MESH: " + name)
    for name in sorted(set(base) & set(current)):
        obj = current[name]
        if mesh_fingerprint(obj.data) != base[name]["mesh_signature"]:
            issues.append("GEOMETRY OR TOPOLOGY CHANGED: " + name)
        if obj.modifiers:
            issues.append("UNAPPROVED MODIFIERS: " + name)
        cur = matrix_data(obj)
        ori = base[name]["matrix"]
        for i in range(3):
            for j in range(3):
                a, b = cur["gram"][i][j], ori["gram"][i][j]
                if abs(a-b) > 2e-5 * max(1.0, abs(b)):
                    issues.append("SCALE OR SHEAR CHANGED: " + name)
                    break
            else:
                continue
            break
        a, b = cur["det"], ori["det"]
        if abs(a-b) > 2e-5 * max(1.0, abs(b)):
            issues.append("ORIENTATION PARITY OR VOLUME SCALE CHANGED: " + name)
    return {"pass": not issues, "issues": issues, "baseline_parts": len(base), "current_parts": len(current)}


def require_pass():
    result = audit()
    if not result["pass"]:
        fail("Rigid-only integrity audit failed: " + "; ".join(result["issues"]))
    return result


def load_blend(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    bpy.context.view_layer.update()


def save_new(path):
    if path.exists():
        fail("Refusing to overwrite an existing .blend: " + str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    expected = {o.name: o.matrix_world.copy() for o in meshes()}
    bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False, compress=True)
    load_blend(path)
    require_pass()
    for obj in meshes():
        if max(abs(obj.matrix_world[i][j] - expected[obj.name][i][j])
               for i in range(4) for j in range(4)) > 2e-5:
            fail('Saved transform changed after reopening: ' + obj.name)
    return str(path)


def create_assembly(job):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    source_map = {}
    for stl in job["stl_files"]:
        src = Path(stl)
        before = set(bpy.data.objects.keys())
        if bpy.app.version >= (4, 1, 0):
            bpy.ops.wm.stl_import(filepath=str(src), global_scale=1.0)
        else:
            try:
                bpy.ops.preferences.addon_enable(module='io_mesh_stl')
            except Exception:
                pass
            bpy.ops.import_mesh.stl(filepath=str(src), global_scale=1.0)
        new = [o for o in bpy.data.objects if o.name not in before and o.type == 'MESH']
        if len(new) != 1:
            fail("Expected one mesh object per STL; %s imported %d. Separate scanned parts first." % (src, len(new)))
        obj = new[0]
        obj.name = src.stem
        source_map[obj.name] = {"path": str(src), "sha256": source_sha256(src)}
    bpy.context.view_layer.update()
    base = make_baseline(source_map)
    save_new(Path(job["output_blend"]))
    return {"blend_file": job["output_blend"], "baseline_parts": len(base["parts"]),
            "parts": [stats(o) for o in meshes()], "audit": audit()}


def baseline_blend(job):
    load_blend(job["input_blend"])
    base = make_baseline()
    save_new(Path(job["output_blend"]))
    return {"blend_file": job["output_blend"], "baseline_parts": len(base["parts"]),
            "parts": [stats(o) for o in meshes()], "audit": audit()}


def inspect_assembly(job):
    load_blend(job["input_blend"])
    report = audit()
    return {"blend_file": job["input_blend"], "audit": report,
            "parts": [stats(o) for o in meshes()],
            "scene_unit_scale_length": bpy.context.scene.unit_settings.scale_length,
            "scene_units": bpy.context.scene.unit_settings.system}


def move_parts(job):
    load_blend(job["input_blend"])
    require_pass()
    names = {o.name: o for o in meshes()}
    logs = []
    for move in job["moves"]:
        name = move["object"]
        if name not in names:
            fail("Part not in locked baseline: " + name)
        obj = names[name]
        t = Vector(tuple(float(x) for x in move.get("translation", [0, 0, 0])))
        angles = tuple(math.radians(float(x)) for x in move.get("rotation_deg", [0, 0, 0]))
        if any(not math.isfinite(x) for x in list(t) + list(angles)):
            fail("Transform contains NaN or infinity: " + name)
        # Bounding-box center as rotation pivot prevents STL-origin-based huge spins.
        current_corners = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
        pivot = Vector(tuple((min(p[i] for p in current_corners) + max(p[i] for p in current_corners)) / 2.0 for i in range(3)))
        rot = Euler(angles, 'XYZ').to_matrix().to_4x4()
        delta = Matrix.Translation(t) @ Matrix.Translation(pivot) @ rot @ Matrix.Translation(-pivot)
        obj.matrix_world = delta @ obj.matrix_world
        bpy.context.view_layer.update()
        logs.append({"part": name, "translation": list(t), "rotation_deg": move.get("rotation_deg", [0, 0, 0]),
                     "pivot_before": list(pivot)})
    checked = require_pass()
    save_new(Path(job["output_blend"]))
    return {"blend_file": job["output_blend"], "moves_applied": logs, "audit": checked,
            "parts": [stats(o) for o in meshes()]}


def contact_gaps(contacts):
    objects = {o.name: o for o in meshes()}
    output = []
    for pair in contacts:
        a, b = pair["a"], pair["b"]
        if a not in objects or b not in objects:
            fail("Contact pair references an unknown part: " + a + "/" + b)
        obj_a, obj_b = objects[a], objects[b]
        va, vb = obj_a.data.vertices, obj_b.data.vertices
        if not va or not vb:
            output.append({"a": a, "b": b, "error": "empty mesh"}); continue
        # A bounded vertex-distance diagnostic, not surface intersection detection.
        stride_b = max(1, math.ceil(len(vb) / 10000))
        samples_b = list(range(0, len(vb), stride_b))
        tree = kdtree.KDTree(len(samples_b))
        for j, ix in enumerate(samples_b):
            tree.insert(obj_b.matrix_world @ vb[ix].co, j)
        tree.balance()
        stride_a = max(1, math.ceil(len(va) / 3000))
        best = min(float(tree.find(obj_a.matrix_world @ va[ix].co)[2]) for ix in range(0, len(va), stride_a))
        max_gap = float(pair.get("max_vertex_gap", -1))
        output.append({"a": a, "b": b, "sampled_min_vertex_gap": round(best, 6),
                       "within_requested_threshold": best <= max_gap if max_gap >= 0 else None,
                       "diagnostic_only": True})
    return output


def audit_assembly(job):
    load_blend(job["input_blend"])
    result = audit()
    if job.get("contacts"):
        result["approximate_contact_gaps"] = contact_gaps(job["contacts"])
    return result


VIEWS = {
    "front": (0, -1, 0.2),
    "back": (0, 1, 0.2),
    "left": (-1, 0, 0.2),
    "right": (1, 0, 0.2),
    "three_quarter": (1, -1.4, 0.8),
    "top": (0, 0, 1),
}


def render_assembly(job):
    load_blend(job["input_blend"])
    require_pass()
    parts = meshes()
    output_dir = Path(job["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    views = job.get("views") or list(VIEWS)
    for name in views:
        if name not in VIEWS:
            fail("Unknown render view: " + name)
        if (output_dir / (name + '.png')).exists():
            fail("Refusing to overwrite existing review image: " + name + '.png')
    # All preview changes are in memory only; do NOT save the scene.
    requested = job.get('objects')
    if requested:
        unknown = set(requested) - {o.name for o in parts}
        if unknown:
            fail('Unknown render parts: ' + ', '.join(sorted(unknown)))
        parts = [o for o in parts if o.name in requested]
        for obj in meshes():
            obj.hide_render = obj.name not in requested
        # Explicit selection may include hidden baseline parts; this affects previews only.
        for obj in parts:
            obj.hide_render = False
            for col in obj.users_collection:
                col.hide_render = False
    else:
        parts = [o for o in parts if not o.hide_render and o.visible_get()]
    points = [obj.matrix_world @ Vector(p) for obj in parts for p in obj.bound_box]
    if not points:
        fail("No visible mesh bounds to render.")
    bounds_min = Vector([min(p[i] for p in points) for i in range(3)])
    bounds_max = Vector([max(p[i] for p in points) for i in range(3)])
    center = (bounds_min + bounds_max) / 2
    size = bounds_max - bounds_min
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x = int(job.get('image_size', 850))
    scene.render.resolution_y = int(job.get('image_size', 850))
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.film_transparent = False
    try:
        shade = scene.display.shading
        shade.light = 'STUDIO'
        shade.color_type = 'OBJECT'
        shade.show_cavity = True
        shade.show_shadows = True
    except (AttributeError, ValueError):
        pass
    for part in parts:
        value = int(hashlib.sha256(part.name.encode()).hexdigest()[:8], 16)
        h = (value % 360) / 360.0
        part.color = (*colorsys.hsv_to_rgb(h, .36, .80), 1)
    data = bpy.data.cameras.new('rigid_review_camera')
    camera = bpy.data.objects.new('rigid_review_camera', data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    data.type = 'ORTHO'
    data.clip_end = max(10000, float(max(size)) * 100)
    results = []
    for name in views:
        offset = Vector(VIEWS[name]).normalized()
        camera.location = center + offset * max(15, float(max(size)) * 3)
        camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()
        right = camera.rotation_euler.to_matrix() @ Vector((1, 0, 0))
        up = camera.rotation_euler.to_matrix() @ Vector((0, 1, 0))
        dx = [float((p - center).dot(right)) for p in points]
        dy = [float((p - center).dot(up)) for p in points]
        framed_center = (Vector(job['focus_world']) if 'focus_world' in job else
                         center + right * ((max(dx)+min(dx))/2) + up * ((max(dy)+min(dy))/2))
        camera.location = framed_center + offset * max(15, float(max(size)) * 3)
        data.ortho_scale = float(job.get('ortho_scale', max(max(dy)-min(dy), max(dx)-min(dx), 0.1) * 1.15))
        path = output_dir / (name + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        results.append(str(path))
    return {"blend_file": job["input_blend"], "images": results, "audit": audit(),
            "note": "Preview objects recolored in memory only; original .blend and mesh data not saved/changed."}


def finite_vector(value, label):
    if (not isinstance(value, list) or len(value) != 3 or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value)):
        fail(label + ' must contain three finite numbers.')
    return Vector(value)


def set_world_targets(targets):
    objects = {o.name: o for o in meshes()}
    unknown = set(targets) - set(objects)
    if unknown:
        fail('Unknown baseline parts: ' + ', '.join(sorted(unknown)))
    wanted = {name: targets.get(name, obj.matrix_world.copy()) for name, obj in objects.items()}
    def depth(obj):
        n = 0
        while obj.parent:
            n += 1
            obj = obj.parent
        return n
    for obj in sorted(objects.values(), key=depth):
        obj.matrix_world = wanted[obj.name]
        bpy.context.view_layer.update()
    for name, obj in objects.items():
        if max(abs(obj.matrix_world[i][j]-wanted[name][i][j]) for i in range(4) for j in range(4)) > 2e-5:
            fail('Parent or constraint prevents requested world transform: ' + name)
    require_pass()


def transform_group(job):
    load_blend(job['input_blend'])
    require_pass()
    selected = job['objects']
    if not selected or len(set(selected)) != len(selected):
        fail('Select at least one distinct part.')
    objects = {o.name: o for o in meshes()}
    if set(selected) - set(objects):
        fail('Unknown group part.')
    pivot = finite_vector(job['pivot_world'], 'pivot_world')
    axis = finite_vector(job['axis_world'], 'axis_world')
    if axis.length < 1e-12:
        fail('Rotation axis must be nonzero.')
    angle = job['angle_deg']
    if isinstance(angle, bool) or not isinstance(angle, (int, float)) or not math.isfinite(angle):
        fail('angle_deg must be finite.')
    from mathutils import Quaternion
    rotation = Quaternion(axis.normalized(), math.radians(angle)).to_matrix().to_4x4()
    shift = finite_vector(job.get('translation', [0, 0, 0]), 'translation')
    delta = Matrix.Translation(shift) @ Matrix.Translation(pivot) @ rotation @ Matrix.Translation(-pivot)
    targets = {name: delta @ objects[name].matrix_world for name in selected}
    set_world_targets(targets)
    save_new(Path(job['output_blend']))
    return {'blend_file': job['output_blend'], 'parts_moved': selected,
            'shared_delta_world': [list(row) for row in delta], 'audit': audit(), 'reopened': True}


def set_part_transforms(job):
    load_blend(job['input_blend'])
    require_pass()
    targets = {}
    for item in job['transforms']:
        name = item['object']
        raw = item['matrix_world']
        if (not isinstance(raw, list) or len(raw) != 4 or
                any(not isinstance(row, list) or len(row) != 4 for row in raw) or
                any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x)
                    for row in raw for x in row)):
            fail('matrix_world must be a finite 4x4 row-major matrix.')
        if name in targets:
            fail('Duplicate transform for ' + name)
        if any(abs(raw[3][j] - [0, 0, 0, 1][j]) > 1e-8 for j in range(4)):
            fail('matrix_world must be affine.')
        targets[name] = Matrix(raw)
    if not targets:
        fail('No transforms supplied.')
    set_world_targets(targets)
    save_new(Path(job['output_blend']))
    return {'blend_file': job['output_blend'], 'parts_moved': list(targets), 'audit': audit(), 'reopened': True}


def surface_contacts(job):
    from mathutils.bvhtree import BVHTree
    import statistics
    load_blend(job['input_blend'])
    checked = require_pass()
    objects = {o.name: o for o in meshes()}
    cache = {}
    def geometry(name):
        if name not in objects:
            fail('Unknown contact part: ' + name)
        if name not in cache:
            obj = objects[name]
            points = [obj.matrix_world @ v.co for v in obj.data.vertices]
            polygons = [list(p.vertices) for p in obj.data.polygons]
            if not points or not polygons:
                fail('Contact mesh is empty: ' + name)
            edges = {}
            for face in polygons:
                for i, a in enumerate(face):
                    edge = tuple(sorted((a, face[(i+1) % len(face)])))
                    edges[edge] = edges.get(edge, 0) + 1
            cache[name] = (points, BVHTree.FromPolygons(points, polygons), all(v == 2 for v in edges.values()))
        return cache[name]
    def inside(point, bvh):
        votes = 0
        for d in [(1, .317, .179), (-.271, 1, .419), (.191, -.283, 1)]:
            direction = Vector(d).normalized()
            start = point.copy()
            count = 0
            for unused in range(256):
                hit, normal, index, distance = bvh.ray_cast(start, direction)
                if hit is None:
                    votes += count % 2
                    break
                count += 1
                start = hit + direction * 1e-5
            else:
                return None
        return votes >= 2
    output = []
    for pair in job['contacts']:
        a, b = pair['a'], pair['b']
        if a == b:
            fail('Contact parts must be distinct.')
        limit = pair.get('max_samples', 256)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 16 <= limit <= 2000:
            fail('max_samples must be between 16 and 2000.')
        threshold = pair.get('penetration_tolerance', .05)
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(threshold) or threshold < 0:
            fail('penetration_tolerance must be a finite nonnegative scene-unit distance.')
        roi = pair.get('roi_world')
        if roi:
            low = finite_vector(roi['min'], 'roi min')
            high = finite_vector(roi['max'], 'roi max')
            if any(low[i] >= high[i] for i in range(3)):
                fail('ROI minimum must be below maximum.')
        directions = []
        for src, dst in [(a, b), (b, a)]:
            points, unused, unused_closed = geometry(src)
            unused_points, bvh, closed = geometry(dst)
            samples = [p for p in points if not roi or all(low[i] <= p[i] <= high[i] for i in range(3))]
            if len(samples) > limit:
                samples = [samples[round(i*(len(samples)-1)/(limit-1))] for i in range(limit)]
            distances, signed, penetrations = [], [], []
            for point in samples:
                hit, normal, index, distance = bvh.find_nearest(point)
                if hit is None:
                    continue
                sd = (point-hit).dot(normal)
                distances.append(float(distance))
                signed.append(float(sd))
                if closed and pair.get('confirm_inside', True) and sd < -threshold:
                    confirmed = inside(point, bvh)
                    if confirmed:
                        penetrations.append({'depth': float(distance), 'source_world': list(point)})
            penetrations.sort(key=lambda v: -v['depth'])
            ds = sorted(distances)
            directions.append({'source': src, 'target': dst, 'sampled': len(ds),
                               'min_surface_distance': min(ds) if ds else None,
                               'median_surface_distance': statistics.median(ds) if ds else None,
                               'p95_surface_distance': ds[min(len(ds)-1, int(.95*len(ds)))] if ds else None,
                               'minimum_nearest_normal_signed_distance': min(signed) if signed else None,
                               'target_closed_edge_incidence': closed,
                               'confirmed_inside_count': len(penetrations) if closed and pair.get('confirm_inside', True) else None,
                               'deepest_confirmed': penetrations[:5]})
        output.append({'a': a, 'b': b, 'directions': directions})
    return {'audit': checked, 'contacts': output, 'units': 'Blender native coordinates', 'diagnostic_only': True,
            'limitations': 'Bounded vertex-to-triangle sampling can miss contacts. Nearest-normal signs alone do not prove inside/outside. Edge-closed meshes may still self-intersect. No automatic pose or seating certification.'}


HANDLERS = {
    "create_assembly": create_assembly,
    "baseline_blend": baseline_blend,
    "inspect_assembly": inspect_assembly,
    "move_parts": move_parts,
    "audit_assembly": audit_assembly,
    "render_assembly": render_assembly,
    "transform_group": transform_group,
    "set_part_transforms": set_part_transforms,
    "surface_contacts": surface_contacts,
}


def main():
    argv = sys.argv[sys.argv.index('--')+1:]
    inp, out = map(Path, argv[:2])
    try:
        job = json.loads(inp.read_text(encoding='utf-8'))
        kind = job['action']
        if kind not in HANDLERS:
            fail("Unsupported action: " + kind)
        result = HANDLERS[kind](job)
        out.write_text(json.dumps({"ok": True, "result": result}), encoding='utf-8')
    except Exception as exc:
        out.write_text(json.dumps({"ok": False, "error": str(exc),
                                   "traceback": traceback.format_exc(limit=4)}), encoding='utf-8')
        raise

if __name__ == '__main__':
    main()

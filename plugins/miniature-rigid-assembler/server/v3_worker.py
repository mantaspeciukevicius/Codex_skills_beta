"""Additive, backward-compatible v0.3 execution layer around the v0.2 Blender worker.
Existing Blender-side actions are reused without replacing historical implementation.
"""
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import traceback
import uuid

import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import joint_geometry as joints
import fit_quality
from atomic_output import promote_new
core = runpy.run_path(str(HERE / 'blender_worker.py'), run_name='blender_v2_core')


def fail(message):
    raise ValueError(message)


def _load(path):
    core['load_blend'](path)
    core['require_pass']()


def _sha(path):
    return core['source_sha256'](path)


def source_integrity():
    base = core['get_baseline']()['parts']
    checked = 0
    missing = []
    mismatch = []
    unbound = []
    for name, item in base.items():
        src = item.get('source_stl')
        if not src or not src.get('path') or not src.get('sha256'):
            unbound.append(name)
            continue
        p = Path(src['path'])
        if not p.is_file():
            missing.append({'part': name, 'path': str(p)})
        elif _sha(p) != src['sha256']:
            mismatch.append(name)
        else:
            checked += 1
    return {'verified_source_files': checked, 'unlinked_sources': unbound,
            'missing_sources': missing, 'modified_sources': mismatch,
            'pass': not missing and not mismatch,
            'note': 'Parts from baseline_blend cannot be independently authenticated without raw source STLs.'}


def _pose_snap():
    return {o.name: o.matrix_world.copy() for o in core['meshes']()}


def _diff_unchanged(before, allowed, tol=2e-5):
    now = _pose_snap()
    errors = []
    for name, mat in before.items():
        if name not in allowed and name in now:
            deviation = max(abs(mat[i][j] - now[name][i][j]) for i in range(4) for j in range(4))
            if deviation > tol:
                errors.append({'part': name, 'max_matrix_change': round(deviation, 8)})
    return errors


def guarded_save(action, job):
    dest = Path(job['output_blend'])
    if dest.exists():
        fail('Output already exists. Never overwrite a reviewed version.')
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(f'.{dest.stem}.stage-{uuid.uuid4().hex}.blend')
    working = dict(job, output_blend=str(temp))
    before = None
    original_input_hash = None
    original_inputs = {}
    if action not in ('baseline_blend', 'create_assembly'):
        _load(job['input_blend'])
        before = _pose_snap()
        original_input_hash = _sha(job['input_blend'])
    if action == 'create_assembly':
        original_inputs = {p: _sha(p) for p in job['stl_files']}
    if action == 'baseline_blend':
        original_input_hash = _sha(job['input_blend'])
    try:
        result = core['HANDLERS'][action](working)
        _load(temp)
        sig = source_integrity()
        if not sig['pass']:
            fail('Source STL integrity failed: ' + json.dumps(sig))
        if original_input_hash and _sha(job['input_blend']) != original_input_hash:
            fail('Original input .blend was modified')
        for p, sha in original_inputs.items():
            if _sha(p) != sha:
                fail('Original source STL was modified: ' + p)
        unchanged = []
        if before is not None:
            if action == 'move_parts':
                allowed = {m['object'] for m in job['moves']}
            elif action == 'set_part_transforms':
                allowed = {m['object'] for m in job['transforms']}
            else:
                allowed = set(job['objects'])
            unchanged = _diff_unchanged(before, allowed)
        if unchanged:
            fail('Unrequested parts moved: ' + json.dumps(unchanged))
        if dest.exists():
            fail('Output file appeared during validation; refusing overwrite')
        promote_new(temp, dest)
        result['blend_file'] = str(dest)
        result['integrity_v3'] = {'pass': True, 'originals': sig, 'unrequested_parts_unchanged': True,
                                  'input_file_unchanged': True, 'promoted_after_validation': True}
        return result
    finally:
        temp.unlink(missing_ok=True)


def assembly_digest(job):
    _load(job['input_blend'])
    objects = core['meshes']()
    parts = []
    for obj in objects:
        a = core['stats'](obj)
        parts.append({'part': obj.name, 'verts': a['vertices'], 'center': [round(x, 2) for x in a['world_center']],
                      'size': [round(x, 2) for x in a['world_size']]})
    return {'source': job['input_blend'], 'integrity': core['audit'](), 'source_files': source_integrity(),
            'units': bpy.context.scene.unit_settings.system, 'scale_length': bpy.context.scene.unit_settings.scale_length,
            'parts': parts, 'next': 'Use manual/reference to identify real mating surfaces before proposing a pose.'}


def detect_joints(job):
    _load(job['input_blend'])
    names = job.get('parts') or [o.name for o in core['meshes']()]
    objs = {o.name: o for o in core['meshes']()}
    if any(n not in objs for n in names):
        fail('Unknown scan part in detect_joints')
    return {'file': job['input_blend'],
            'results': [joints.detect_part(objs[n], int(job.get('max_faces', 12000)), int(job.get('top_k', 8))) for n in names],
            'note': 'Hypotheses only. Inspect real plugs/sockets and manual before using a proposed pose.'}


def propose_joint_fit(job):
    _load(job['input_blend'])
    objs = {o.name: o for o in core['meshes']()}
    moving, target = job['moving_part'], job['target_part']
    if moving == target or moving not in objs or target not in objs:
        fail('Require two distinct existing mesh parts')
    def anchors(part, prefix):
        a = job.get(prefix + '_anchor')
        if a is not None:
            return [joints.explicit_anchor(a, prefix + '_manual')]
        candidates = joints.detect_part(objs[part], int(job.get('max_faces', 12000)), int(job.get('top_k', 8)))['candidates']
        id_ = job.get(prefix + '_candidate')
        if id_ is not None:
            candidates = [c for c in candidates if c['id'] == id_]
            if not candidates:
                fail('Candidate ID not found: ' + id_)
        return candidates
    aa = anchors(moving, 'moving')
    bb = anchors(target, 'target')
    results = joints.rigid_hypotheses(objs[moving], objs[target], aa, bb,
                                       max_pairs=int(job.get('max_pairs', 2)),
                                       twists=job.get('twists_deg'), gap=job.get('gap', 0))
    return {'source_file': job['input_blend'], 'moving_part': moving, 'fixed_part': target,
            'proposals': results, 'proposal_count': len(results),
            'warning': 'No automatic anatomical validation: alternative twists can be equally valid geometrically. Use manual front/left-right cues, preview and check all joints.'}


_FONT = {
    'A':['01110','10001','10001','11111','10001','10001','10001'],
    'B':['11110','10001','10001','11110','10001','10001','11110'],
    'C':['01111','10000','10000','10000','10000','10000','01111'],
    'D':['11110','10001','10001','10001','10001','10001','11110'],
    'E':['11111','10000','10000','11110','10000','10000','11111'],
    'F':['11111','10000','10000','11110','10000','10000','10000'],
    'G':['01111','10000','10000','10111','10001','10001','01111'],
    'H':['10001','10001','10001','11111','10001','10001','10001'],
    'I':['11111','00100','00100','00100','00100','00100','11111'],
    'K':['10001','10010','10100','11000','10100','10010','10001'],
    'L':['10000','10000','10000','10000','10000','10000','11111'],
    'N':['10001','11001','10101','10011','10001','10001','10001'],
    'O':['01110','10001','10001','10001','10001','10001','01110'],
    'P':['11110','10001','10001','11110','10000','10000','10000'],
    'Q':['01110','10001','10001','10001','10101','10010','01101'],
    'R':['11110','10001','10001','11110','10100','10010','10001'],
    'S':['01111','10000','10000','01110','00001','00001','11110'],
    'T':['11111','00100','00100','00100','00100','00100','00100'],
    'U':['10001','10001','10001','10001','10001','10001','01110'],
    'V':['10001','10001','10001','10001','10001','01010','00100'],
    'W':['10001','10001','10001','10101','10101','10101','01010'],
    'Y':['10001','10001','01010','00100','00100','00100','00100'],
    '0':['01110','10011','10101','10101','10101','11001','01110'],
    '1':['00100','01100','00100','00100','00100','00100','01110'],
    '2':['01110','10001','00001','00010','00100','01000','11111'],
    '3':['11110','00001','00001','00110','00001','00001','11110'],
    '4':['00010','00110','01010','10010','11111','00010','00010'],
    '5':['11111','10000','10000','11110','00001','00001','11110'],
    '6':['01111','10000','10000','11110','10001','10001','01110'],
    '7':['11111','00001','00010','00100','01000','01000','01000'],
    '8':['01110','10001','10001','01110','10001','10001','01110'],
    '9':['01110','10001','10001','01111','00001','00001','11110'],
    ' ':['00000']*7,
}


def _draw_label(array, bottom_y, left_x, label, tile_height, tile_width):
    text = label.upper().replace('_',' ')
    scale = 2
    glyph_w = 6*scale
    text = text[:max(1,(tile_width-16)//glyph_w)]
    x_start = left_x + 8
    y_start = bottom_y + tile_height - 8 - 7*scale
    bgw = min(tile_width-8, len(text)*glyph_w+10)
    array[y_start-5:y_start+7*scale+5, x_start-5:x_start-5+bgw,:3] = .09
    array[y_start-5:y_start+7*scale+5, x_start-5:x_start-5+bgw,3] = 1
    for c,char in enumerate(text):
        bitmap = _FONT.get(char,_FONT[' '])
        for row, bits in enumerate(bitmap):
            for col, bit in enumerate(bits):
                if bit == '1':
                    x = x_start + c*glyph_w + col*scale
                    y = y_start + (6-row)*scale
                    array[y:y+scale,x:x+scale,:3] = 1
                    array[y:y+scale,x:x+scale,3] = 1


def _combine_pngs(image_paths, output, columns=3, labels=None):
    """Compile one contact sheet. Blender ships NumPy; no external Python installation."""
    import numpy as np
    imgs = []
    for name in image_paths:
        img = bpy.data.images.load(str(name), check_existing=False)
        w, h = int(img.size[0]), int(img.size[1])
        arr = np.empty((h*w*4,), dtype=np.float32)
        img.pixels.foreach_get(arr)
        imgs.append((img, arr.reshape((h, w, 4)), h, w))
    width = max(x[3] for x in imgs)
    height = max(x[2] for x in imgs)
    rows = math.ceil(len(imgs)/columns)
    out = np.ones((rows*height, columns*width, 4), dtype=np.float32)
    for i, (_, arr, h, w) in enumerate(imgs):
        row, col = divmod(i, columns)
        out[(rows-row-1)*height:(rows-row-1)*height+h, col*width:col*width+w, :] = arr
    for idx, label in enumerate(labels or []):
        row, col = divmod(idx, columns)
        if row < rows:
            _draw_label(out, (rows-row-1)*height, col*width, str(label), height, width)
    sheet = bpy.data.images.new(f'review_{uuid.uuid4().hex}', width=columns*width, height=rows*height, alpha=True)
    sheet.pixels.foreach_set(out.ravel())
    sheet.filepath_raw = str(output)
    sheet.file_format = 'PNG'
    sheet.save()
    for image, _, _, _ in imgs:
        bpy.data.images.remove(image)
    bpy.data.images.remove(sheet)
    return str(output)


def orient_preview_scene(front_world, up_world, focus_world=None):
    """Change only disposable preview pose so -Y is user-verified anatomical front.

    Returns a proper rotation applied to ALL parts; original file never saved.
    """
    front = joints._normal(joints._v3(front_world))
    up = joints._normal(joints._v3(up_world))
    up = up - front * up.dot(front)
    if up.length < 1e-6:
        fail('anatomical front and up must not be parallel')
    up.normalize()
    right = up.cross(front).normalized()
    # Original columns right, backward, up -> canonical +X,+Y,+Z.
    basis = Matrix((right, -front, up)).transposed()
    rotation = basis.transposed().to_4x4()
    points = [o.matrix_world @ Vector(p) for o in core['meshes']() for p in o.bound_box]
    center = Vector([sum(x[i] for x in points)/len(points) for i in range(3)])
    delta = Matrix.Translation(center) @ rotation @ Matrix.Translation(-center)
    core['set_world_targets']({obj.name: delta @ obj.matrix_world for obj in core['meshes']()})
    record={'anatomical_front_world':list(front),'anatomical_up_world':list(up)}
    if focus_world is not None:
        record['mapped_focus_world']=list(delta @ joints._v3(focus_world))
    return record


def review_sheet(job):
    _load(job['input_blend'])
    output_dir = Path(job['output_dir'])
    output_dir.mkdir(parents=True, exist_ok=True)
    views = job.get('views') or ['front', 'back', 'left', 'right', 'three_quarter', 'top']
    if (output_dir / 'contact_sheet.png').exists():
        fail('Contact sheet already exists; use a new review folder.')
    render_job = {'input_blend': job['input_blend'], 'output_dir': str(output_dir), 'views': views,
                  'image_size': int(job.get('image_size', 550))}
    for key in ('objects', 'focus_world', 'ortho_scale'):
        if key in job:
            render_job[key] = job[key]
    orientation = None
    if 'front_world' in job:
        with tempfile.TemporaryDirectory(prefix='mini_v3_camera_') as tmp:
            orientation = orient_preview_scene(job['front_world'], job.get('up_world', [0,0,1]), job.get('focus_world'))
            if 'mapped_focus_world' in orientation:
                render_job['focus_world'] = orientation['mapped_focus_world']
            scratch = Path(tmp) / 'camera_frame.blend'
            core['save_new'](scratch)
            render_job['input_blend'] = str(scratch)
            response = core['render_assembly'](render_job)
    else:
        response = core['render_assembly'](render_job)
    sheet_file = output_dir / 'contact_sheet.png'
    if sheet_file.exists():
        fail('Contact sheet already exists. Use a new review folder.')
    sheet = _combine_pngs(response['images'], sheet_file, columns=3 if len(views)>4 else 2, labels=views)
    return {'blend_file': job['input_blend'], 'sheet': sheet, 'panels_in_order': views,
            'all_render_paths': response['images'], 'geometry_pass': True,
            'semantic_status': 'NOT CERTIFIED: inspect all panels and manual landmarks',
            'anatomical_frame_used':orientation}


def preview_fits(job):
    _load(job['input_blend'])
    outdir = Path(job['output_dir'])
    if outdir.exists() and any(outdir.iterdir()):
        fail('Preview folder must be new or empty')
    outdir.mkdir(parents=True, exist_ok=True)
    proposals = job['proposals']
    image_paths = []
    ids = []
    with tempfile.TemporaryDirectory(prefix='mini_v3_pose_') as tmp:
        for i, proposal in enumerate(proposals):
            _load(job['input_blend'])
            obj = proposal['moving_part']
            mat = Matrix(proposal['matrix_world'])
            core['set_world_targets']({obj: mat})
            if 'front_world' in job:
                mapped = orient_preview_scene(job['front_world'],job.get('up_world',[0,0,1]),job.get('focus_world'))
            scratch = Path(tmp) / f'pose_{i:02d}.blend'
            core['save_new'](scratch)
            folder = outdir / f'candidate_{i:02d}'
            render_job = {'input_blend': str(scratch), 'output_dir': str(folder),
                          'views': job.get('views', ['three_quarter']), 'image_size': int(job.get('image_size', 480))}
            if 'objects' in job: render_job['objects'] = job['objects']
            if 'focus_world' in job:
                render_job['focus_world'] = mapped['mapped_focus_world'] if 'front_world' in job else job['focus_world']
            if 'ortho_scale' in job: render_job['ortho_scale'] = job['ortho_scale']
            r = core['render_assembly'](render_job)
            image_paths += r['images']
            ids.append(proposal.get('id', f'candidate_{i}'))
    sheet = _combine_pngs(image_paths, outdir / 'candidates_sheet.png',
                          columns=2 if len(job.get('views', ['three_quarter'])) == 1 else len(job.get('views', ['three_quarter'])),
                          labels=[f'C{k+1} {view}' for k in range(len(proposals)) for view in job.get('views',['three_quarter'])])
    return {'sheet': sheet, 'candidates_in_row_order': ids,
            'columns_views': job.get('views', ['three_quarter']),
            'panel_order': [{'candidate':ids[k//len(job.get('views',['three_quarter']))],
                             'view':job.get('views',['three_quarter'])[k%len(job.get('views',['three_quarter']))]}
                            for k in range(len(image_paths))],
            'preview_only': True, 'source_unchanged': True,
            'action': 'Pick a proposal by manual/anatomy review, then commit using set_part_transforms.'}


def rank_fit_proposals(job):
    _load(job['input_blend'])
    objs = {o.name: o for o in core['meshes']()}
    moving, target = job['moving_part'], job['target_part']
    if moving not in objs or target not in objs or moving == target:
        fail('Two distinct source parts required')
    return fit_quality.rank_proposals(objs[moving],objs[target], job['proposals'],
                                      job['center_world'],job['radius'],job.get('manual_checks'))


def refine_rigid_fit(job):
    _load(job['input_blend'])
    objs = {o.name: o for o in core['meshes']()}
    moving, target = job['moving_part'], job['target_part']
    if moving not in objs or target not in objs or moving == target:
        fail('Two distinct source parts required')
    result = fit_quality.refine_pose(objs[moving],objs[target],job['matrix_world'],
                                     job['center_world'],job['radius'],int(job.get('iterations',6)))
    # Independently confirm that proposed matrix preserves the baseline linear metric.
    temp = objs[moving].matrix_world.copy()
    try:
        core['set_world_targets']({moving: Matrix(result['matrix_world'])})
        result['geometry_preserved'] = core['audit']()['pass']
    finally:
        core['set_world_targets']({moving: temp})
    return result


def compare_checkpoints(job):
    # Read-only regression summary; prefer returning to a reviewed checkpoint
    # instead of stacking corrections on a rejected pose.
    _load(job['previous_blend'])
    old_sha = _sha(job['previous_blend'])
    original_base = core['get_baseline']()['parts']
    before = _pose_snap()
    centers = {o.name: sum((Vector(p) for p in o.bound_box), Vector()) / 8
               for o in core['meshes']()}
    previous_meshes = ({o.name: _mesh_arrays(o) for o in core['meshes']()}
                       if job.get('allow_baked_rigid', False) else None)
    prev_source = source_integrity()
    if previous_meshes is None:
        _load(job['current_blend'])
    else:
        # Read-only exception for applied rigid user edits. Never used by saves.
        core['load_blend'](job['current_blend'])
    current_sha = _sha(job['current_blend'])
    after = _pose_snap()
    if set(before)!=set(after):
        fail('Part inventories differ between checkpoints')
    new_base = core['get_baseline']()['parts']
    if original_base != new_base:
        fail('Baselines differ; refusing to compare incompatible source geometries')
    current_audit = core['audit']()
    registrations = []
    if previous_meshes is not None:
        for obj in core['meshes']():
            if obj.modifiers or obj.constraints:
                fail('Applied-rigid comparison cannot validate geometry modifiers or pose constraints')
            registration, diagnostics = _rigid_mesh_registration(previous_meshes[obj.name], _mesh_arrays(obj))
            after[obj.name] = after[obj.name] @ registration
            _require_proper_world_edit(before[obj.name], after[obj.name])
            registrations.append({'part': obj.name, **diagnostics})
    changed=[]
    for part, mat in before.items():
        cur=after[part]
        diff=max(abs(mat[i][j]-cur[i][j]) for i in range(4) for j in range(4))
        if diff>2e-5:
            shift=(cur.translation-mat.translation).length
            changed.append({'part':part,'origin_moved':round(float(shift),5),
                            **_pose_delta(mat, cur, centers[part]),
                            'max_matrix_change':round(float(diff),6)})
    relative = []
    for pair in job.get('joints', []):
        a, b = pair['a'], pair['b']
        if a == b or a not in before or b not in before:
            fail('Joint comparison requires two distinct existing part names')
        old_relative = before[a].inverted() @ before[b]
        new_relative = after[a].inverted() @ after[b]
        relative.append({'a': a, 'b': b,
                         **_pose_delta(old_relative, new_relative, centers[b]),
                         'previous_b_in_a': [list(row) for row in old_relative],
                         'current_b_in_a': [list(row) for row in new_relative]})
    if _sha(job['previous_blend']) != old_sha:
        fail('Previous checkpoint changed during comparison')
    if _sha(job['current_blend']) != current_sha:
        fail('Current checkpoint changed during comparison')
    return {'previous':job['previous_blend'],'current':job['current_blend'],
            'geometry_preserved':current_audit['pass'] or bool(registrations),
            'current_baseline_geometry_pass':current_audit['pass'],
            'rigid_local_registrations':registrations,
            'previous_source_integrity':prev_source,'current_source_integrity':source_integrity(),
            'parts_changed':changed,'unchanged_count':len(before)-len(changed),
            'relative_joints': relative,
            'comparison_scope': 'Saved files only. Common whole-figure motion cancels in relative_joints. These changes describe a correction, not proof of fit or permission to reuse it.',
            'recovery':'To reject the current pose, use previous_blend as the input for your next candidate; neither input has been altered.'}


def _mesh_arrays(obj):
    import numpy as np
    mesh = obj.data
    vertices = np.empty(len(mesh.vertices) * 3, dtype=np.float64)
    mesh.vertices.foreach_get('co', vertices)
    sizes = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.polygons.foreach_get('loop_total', sizes)
    indices = np.empty(len(mesh.loops), dtype=np.int32)
    mesh.loops.foreach_get('vertex_index', indices)
    return vertices.reshape(-1, 3), sizes, indices


def _require_proper_world_edit(previous, current):
    import numpy as np
    old, new = np.array(previous, dtype=float), np.array(current, dtype=float)
    delta = new[:3, :3] @ np.linalg.inv(old[:3, :3])
    if (not np.isfinite(delta).all() or np.linalg.det(delta) <= 0
            or not np.allclose(delta.T @ delta, np.eye(3), atol=1e-5, rtol=0)):
        fail('World-space scale, shear or reflection is not a rigid user edit')


def _rigid_mesh_registration(previous, current):
    """Accept only corresponding topology and a proper no-scale local transform."""
    import numpy as np
    a, a_sizes, a_indices = previous
    b, b_sizes, b_indices = current
    if (a.shape != b.shape or not np.array_equal(a_sizes, b_sizes)
            or not np.array_equal(a_indices, b_indices) or len(a) < 3):
        fail('Cannot register changed topology or vertex correspondence')
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        fail('Nonfinite mesh coordinates')
    ac, bc = a.mean(axis=0), b.mean(axis=0)
    u, singular, vt = np.linalg.svd((a - ac).T @ (b - bc))
    if singular[1] <= max(singular[0] * 1e-12, 1e-20):
        fail('Insufficient non-collinear geometry for rigid registration')
    rotation = vt.T @ u.T
    if np.linalg.det(rotation) < 0:
        vt[-1] *= -1
        rotation = vt.T @ u.T
    translation = bc - rotation @ ac
    errors = np.linalg.norm(a @ rotation.T + translation - b, axis=1)
    tolerance = max(1e-6, float(np.linalg.norm(np.ptp(a, axis=0))) * 1e-6)
    if float(errors.max()) > tolerance:
        fail('Revision is not a corresponding proper rigid mesh edit; scale, deformation or reflection cannot be accepted')
    matrix = np.eye(4)
    matrix[:3, :3], matrix[:3, 3] = rotation, translation
    return Matrix(matrix.tolist()), {'max_residual': float(errors.max()),
           'rms_residual': float(np.sqrt(np.mean(errors ** 2))),
           'tolerance_native_units': tolerance, 'determinant': float(np.linalg.det(rotation)),
           'method': 'Corresponding vertices and exact polygon/loop topology; proper rotation and translation, no scale.'}


def _pose_delta(before, after, center):
    """Use a physical part center, not a potentially remote scan origin."""
    angle = before.to_quaternion().rotation_difference(after.to_quaternion()).angle
    angle = min(angle, 2 * math.pi - angle)
    return {'rotation_change_deg': round(math.degrees(angle), 6),
            'part_center_moved': round(float(((after @ center) - (before @ center)).length), 6)}


def reference_pose_audit(job):
    _load(job['input_blend'])
    objects = {o.name: o for o in core['meshes']()}
    checks = []
    for item in job['checks']:
        part = item['part']; title = item.get('label', part)
        if part not in objects:
            checks.append({'check': title, 'pass': False, 'issue': 'part_missing'})
            continue
        if 'local_axis' in item:
            local = joints._normal(joints._v3(item['local_axis']))
            desired = joints._normal(joints._v3(item['expected_world_axis']))
            world = joints._normal(objects[part].matrix_world.to_3x3() @ local)
            cosine = float(world.dot(desired))
            threshold = item.get('minimum_dot', .8)
            checks.append({'check': title, 'pass': cosine >= threshold, 'alignment_dot': round(cosine, 5),
                           'minimum_dot': threshold, 'source': item.get('reference', 'user/manual-derived')})
        else:
            checks.append({'check': title, 'pass': True, 'source': item.get('reference', 'part-existence-only')})
    return {'checks': checks, 'pass': all(x['pass'] for x in checks),
            'limitations': 'Only user/manual-provided world-axis constraints are tested. A PASS is not a visual fit certification.'}


def verify_delivery(job):
    _load(job['input_blend'])
    sources = source_integrity()
    result = {'file': job['input_blend'], 'geometry': core['audit'](), 'sources': sources,
              'verified': sources['pass'], 'fit_certified': False,
              'verification_scope': 'Geometry, linked source hashes and supplied axis checks only; contacts are diagnostics.',
              'assembly_fit_status': 'Requires visual comparison of the actual joints and accessory outlines. verified=true is not assembly acceptance.'}
    if job.get('checks'):
        result['manual_constraints'] = reference_pose_audit(job)
        result['verified'] &= result['manual_constraints']['pass']
    if job.get('contacts'):
        result['surface_contacts'] = core['surface_contacts'](job)
    return result


SAVING_ACTIONS = {'create_assembly', 'baseline_blend', 'move_parts', 'transform_group', 'set_part_transforms'}
NEW_ACTIONS = {'assembly_digest': assembly_digest, 'detect_joints': detect_joints,
               'propose_joint_fit': propose_joint_fit, 'preview_fits': preview_fits,
               'review_sheet': review_sheet, 'reference_pose_audit': reference_pose_audit,
               'verify_delivery': verify_delivery, 'rank_fit_proposals': rank_fit_proposals,
               'refine_rigid_fit': refine_rigid_fit, 'compare_checkpoints': compare_checkpoints}


def main():
    args = sys.argv[sys.argv.index('--')+1:]
    inp, out = map(Path, args[:2])
    try:
        job = json.loads(inp.read_text(encoding='utf-8'))
        action = job['action']
        if action in SAVING_ACTIONS:
            result = guarded_save(action, job)
        elif action in NEW_ACTIONS:
            result = NEW_ACTIONS[action](job)
        elif action in core['HANDLERS']:
            result = core['HANDLERS'][action](job)
        else:
            fail('Unsupported action: ' + action)
        out.write_text(json.dumps({'ok': True, 'result': result}, allow_nan=False), encoding='utf-8')
    except Exception as exc:
        out.write_text(json.dumps({'ok': False, 'error': str(exc),
                                   'traceback': traceback.format_exc(limit=5)}, allow_nan=False), encoding='utf-8')
        raise

if __name__ == '__main__':
    main()

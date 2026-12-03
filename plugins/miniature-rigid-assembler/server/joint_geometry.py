"""Read-only, bounded candidate joint analysis and rotation-only pose hypotheses.

These are *geometric hypotheses*, not automatic semantic/anatomical recognition.
Reference/manual evidence and multi-view review remain mandatory.
"""
import math
from collections import defaultdict

from mathutils import Matrix, Quaternion, Vector


def _v3(x):
    if not isinstance(x, (list, tuple)) or len(x) != 3 or any(type(a) not in (int, float) or not math.isfinite(a) for a in x):
        raise ValueError('Expected a finite 3-vector')
    return Vector(x)


def _normal(v):
    if v.length < 1e-12:
        raise ValueError('Zero-length direction is not a valid joint axis')
    return v.normalized()


def _frame(center, normal, tangent, area, id_, source, support):
    n = _normal(normal)
    t = tangent - n * tangent.dot(n)
    if t.length < 1e-9:
        seed = Vector((1, 0, 0)) if abs(n.x) < .85 else Vector((0, 1, 0))
        t = seed - n * seed.dot(n)
    t.normalize()
    return {'id': id_, 'type': source, 'center_world': [round(float(v), 6) for v in center],
            'normal_world': [round(float(v), 7) for v in n],
            'tangent_world': [round(float(v), 7) for v in t],
            'approx_surface_area': round(float(area), 6), 'support': support,
            'confidence': 'heuristic_geometry_only'}


def detect_part(obj, limit=12000, top_k=10):
    """Clusters sampled approximately coplanar triangles by normal, plane, and spatial bins.

    Uses bounded samples to avoid huge scanned STL processing and does not assume
    that the largest flat region is a socket. No geometry is changed.
    """
    if obj.type != 'MESH':
        raise ValueError('Only mesh objects supported')
    polys = obj.data.polygons
    vertices = obj.data.vertices
    if not polys:
        return {'part': obj.name, 'candidates': [], 'reason': 'No faces'}
    bounds = [obj.matrix_world @ Vector(p) for p in obj.bound_box]
    diag = max(max(max(p[i] for p in bounds)-min(p[i] for p in bounds) for i in range(3)), 1e-5)
    sample_stride = max(1, math.ceil(len(polys) / limit))
    normal_matrix = obj.matrix_world.to_3x3().inverted_safe().transposed()
    clusters = defaultdict(lambda: {'sum': Vector((0, 0, 0)), 'norm': Vector((0, 0, 0)),
                                     'area': 0., 'centers': [], 'count': 0})
    for idx in range(0, len(polys), sample_stride):
        poly = polys[idx]
        if len(poly.vertices) < 3 or poly.area <= 0:
            continue
        center = obj.matrix_world @ poly.center
        normal = normal_matrix @ poly.normal
        if normal.length < 1e-10:
            continue
        normal.normalize()
        # Approximate sampled area. Avoid claiming exact physical area.
        area = float(poly.area) * abs(obj.matrix_world.to_3x3().determinant()) ** (2/3) * sample_stride
        offset = normal.dot(center)
        key = (tuple(round(float(n)*5) for n in normal),
               round(offset / (diag*.035)),
               tuple(round(float(v)/(diag*.24)) for v in center))
        c = clusters[key]
        c['sum'] += center * area
        c['norm'] += normal * area
        c['area'] += area
        c['count'] += 1
        if len(c['centers']) < 96:
            c['centers'].append(center)
    ranked = sorted(clusters.values(), key=lambda c: c['area'], reverse=True)
    candidates = []
    for c in ranked:
        if c['count'] < 1 or c['norm'].length < 1e-10:
            continue
        center = c['sum'] / c['area']
        normal = c['norm'].normalized()
        offsets = [p - center - normal * (p-center).dot(normal) for p in c['centers']]
        tangent = max(offsets, key=lambda p: p.length) if offsets else Vector((1, 0, 0))
        candidates.append(_frame(center, normal, tangent, c['area'],
                                 'patch_%02d' % len(candidates), 'sampled_planar_patch', c['count']))
        if len(candidates) >= top_k:
            break
    return {'part': obj.name, 'faces_total': len(polys), 'faces_sampled': len(range(0, len(polys), sample_stride)),
            'sampling_stride': sample_stride, 'candidates': candidates,
            'limitations': 'Heuristic sampled planar patches; may select armor/decorations instead of connectors. Scan, manual and close-ups are required.'}


def explicit_anchor(raw, name='manual_anchor'):
    if not isinstance(raw, dict):
        raise ValueError('Explicit anchor must be an object')
    center, normal = _v3(raw['center_world']), _v3(raw['normal_world'])
    tangent = _v3(raw.get('tangent_world', [1, 0, 0]))
    return _frame(center, normal, tangent, float(raw.get('approx_surface_area', 1.0)),
                  name, 'reference_confirmed_manual_anchor', 1)


def rigid_hypotheses(moving_obj, target_obj, moving_anchors, target_anchors, max_pairs=2, twists=None, gap=0):
    twists = [0, 90, 180, 270] if twists is None else twists
    if not isinstance(twists, list) or not 1 <= len(twists) <= 8 or any(type(x) not in (int,float) or not math.isfinite(x) for x in twists):
        raise ValueError('twists must contain 1..8 finite numeric angles')
    if type(gap) not in (int,float) or not math.isfinite(gap):
        raise ValueError('Gap must be finite')
    pairs = []
    for a in moving_anchors:
        for b in target_anchors:
            ratio = max(a['approx_surface_area'], 1e-8) / max(b['approx_surface_area'], 1e-8)
            mismatch = abs(math.log(ratio))
            pairs.append((mismatch, a, b))
    pairs.sort(key=lambda t: t[0])
    output = []
    for mismatch, a, b in pairs[:max_pairs]:
        ac, bc = _v3(a['center_world']), _v3(b['center_world'])
        an, bn = _normal(_v3(a['normal_world'])), _normal(_v3(b['normal_world']))
        at, bt = _v3(a['tangent_world']), _v3(b['tangent_world'])
        align = an.rotation_difference(-bn)
        tan = align @ at
        tan -= (-bn)*tan.dot(-bn)
        tangent_target = bt - (-bn) * bt.dot(-bn)
        if tan.length < 1e-8 or tangent_target.length < 1e-8:
            continue
        tan.normalize(); tangent_target.normalize()
        signed_twist = math.atan2((-bn).dot(tan.cross(tangent_target)), tan.dot(tangent_target))
        for extra in twists:
            q = Quaternion(-bn, signed_twist + math.radians(extra)) @ align
            rot = q.to_matrix().to_4x4()
            delta = Matrix.Translation(bc + bn*gap) @ rot @ Matrix.Translation(-ac)
            mat = delta @ moving_obj.matrix_world
            output.append({'id': f"{a['id']}__{b['id']}__twist_{extra:g}",
                           'moving_part': moving_obj.name, 'target_part': target_obj.name,
                           'moving_anchor': a['id'], 'target_anchor': b['id'],
                           'twist_deg': extra, 'area_ratio_mismatch': round(mismatch, 5),
                           'matrix_world': [[round(float(mat[i][j]), 9) for j in range(4)] for i in range(4)],
                           'attachment_center_world': b['center_world'],
                           'ranking_basis': 'surface size only; twist poses are NOT anatomically ranked'})
    return output

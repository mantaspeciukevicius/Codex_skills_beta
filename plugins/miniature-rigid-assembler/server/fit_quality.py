"""Optional local rigid ICP and bounded surface ranking; never automatically commits an assembly.
Avoids SciPy and external dependencies: Blender includes numpy + mathutils.
"""
import math
import numpy as np
from mathutils import Matrix, Vector, kdtree


def _points(obj, matrix, roi_center, radius, max_n=1500):
    verts = obj.data.vertices
    stride = max(1, math.ceil(len(verts)/max_n*2))
    world = [matrix @ v.co for v in (verts[i] for i in range(0,len(verts),stride))]
    subset = [p for p in world if (p - roi_center).length <= radius]
    if len(subset) > max_n:
        step = math.ceil(len(subset)/max_n)
        subset = subset[::step]
    return np.asarray([tuple(p) for p in subset], dtype=np.float64)


def _rigid(src, dst):
    """Row-major Kabsch, determinant +1; never returns a reflection or scale."""
    ca, cb = src.mean(axis=0), dst.mean(axis=0)
    A, B = src-ca, dst-cb
    U, S, Vt = np.linalg.svd(A.T @ B)
    R = Vt.T @ U.T
    if np.linalg.det(R) < 0:
        Vt[-1, :] *= -1
        R = Vt.T @ U.T
    t = cb - R @ ca
    return R, t


def _matrix(values):
    if not isinstance(values,list) or len(values)!=4 or any(not isinstance(r,list) or len(r)!=4 for r in values):
        raise ValueError('matrix_world must be a row-major 4x4 array')
    if any(type(v) not in (int,float) or not math.isfinite(v) for row in values for v in row):
        raise ValueError('matrix_world must be finite')
    return Matrix(values)


def _nearest(src, target):
    tree = kdtree.KDTree(len(target))
    for i,p in enumerate(target): tree.insert(Vector(p), i)
    tree.balance()
    distances, indices = [], []
    for p in src:
        hit, i, d = tree.find(Vector(p))
        distances.append(float(d)); indices.append(i)
    return np.array(distances), np.array(indices)


def rank_proposals(moving_obj, target_obj, proposals, center_world, radius, expected_checks=None):
    center = Vector(center_world)
    target = _points(target_obj, target_obj.matrix_world, center, radius, 2500)
    if len(target)<12:
        raise ValueError('Not enough sampled target vertices within joint region; widen radius or inspect anchors')
    evaluated=[]
    for prop in proposals:
        mat = _matrix(prop['matrix_world'])
        src = _points(moving_obj, mat, center, radius, 1200)
        if len(src)<12:
            evaluated.append({'id':prop.get('id'),'usable':False,'reason':'fewer than 12 local moving vertices'}); continue
        d, _ = _nearest(src,target)
        # First quartile rewards actual local contact, median deters wrong disconnected plane.
        q10, q25, q50 = np.quantile(d, [.1,.25,.5])
        penalties=[]
        for c in expected_checks or []:
            local = Vector(c['local_axis']).normalized()
            expect = Vector(c['expected_world_axis']).normalized()
            actual = (mat.to_3x3() @ local).normalized()
            dot = float(actual.dot(expect))
            min_dot = float(c.get('minimum_dot',.8))
            penalties.append({'label':c.get('label','manual'), 'dot':round(dot,5),'passes':dot>=min_dot})
        penalty = sum(5*radius for p in penalties if not p['passes'])
        evaluated.append({'id':prop.get('id'), 'usable':True, 'joint_samples':len(src),
                          'nearest_q10':round(float(q10),5),'nearest_q25':round(float(q25),5),
                          'nearest_median':round(float(q50),5),
                          'manual_checks':penalties, 'heuristic_score_lower_better':round(float(q25+.3*q50+penalty),5),
                          'matrix_world':prop['matrix_world']})
    evaluated.sort(key=lambda x:(not x['usable'],x.get('heuristic_score_lower_better', float('inf'))))
    return {'ranked':evaluated,
            'warning':'Nearest-point residual is a heuristic and can prefer incorrect poses. Review manual and real connector geometry. No pose modified.'}


def refine_pose(moving_obj,target_obj,initial_world,center_world,radius,iterations=6,max_step_fraction=.10,trim=.65):
    center=Vector(center_world)
    target=_points(target_obj,target_obj.matrix_world,center,radius*1.2,2500)
    if len(target)<16: raise ValueError('Insufficient target surface samples in ROI')
    mat=_matrix(initial_world)
    best_matrix=mat.copy()
    best_error=float('inf')
    traces=[]
    for it in range(iterations):
        src=_points(moving_obj,mat,center,radius*1.2,1200)
        if len(src)<16: raise ValueError('Insufficient moving surface samples in ROI')
        dist, inds = _nearest(src, target)
        keep=np.argsort(dist)[:max(12,int(len(dist)*trim))]
        d=float(np.median(dist[keep]))
        traces.append({'iteration':it,'median_nearest':round(d,6),'sample_count':len(keep)})
        if d >= best_error-1e-7: break
        best_error=d; best_matrix=mat.copy()
        R,t = _rigid(src[keep],target[inds[keep]])
        # Conservative correction to avoid jumping to unrelated armor surfaces.
        angle=math.acos(min(1.,max(-1.,(np.trace(R)-1)/2)))
        if angle>math.radians(8): break
        if np.linalg.norm(R @ np.asarray(tuple(center)) + t - np.asarray(tuple(center))) > radius*max_step_fraction: break
        delta=Matrix.Identity(4)
        for i in range(3):
            for j in range(3):delta[i][j]=float(R[i,j])
            delta[i][3]=float(t[i])
        mat=delta @ mat
    return {'matrix_world':[[round(float(best_matrix[i][j]),9) for j in range(4)] for i in range(4)],
            'initial_matrix_world':initial_world, 'median_nearest_residual':round(best_error,6),
            'iterations_attempted':len(traces), 'trace':traces,
            'warning':'Rigid-only conservative ICP; do not accept if original alignment, manual or anatomy disagrees. No modifications committed.'}

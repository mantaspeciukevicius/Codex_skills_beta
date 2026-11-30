#!/usr/bin/env python3
"""v0.3 MCP extension. The original v0.2 server remains packaged and functional."""
import base64
import json
import math
from pathlib import Path
import sys

import mcp_server as base

base.WORKER = Path(__file__).with_name('v3_worker.py').resolve()
base.MAX_RENDER_IMAGE_BYTES = 12_000_000


def v3(x, name):
    if not isinstance(x, list) or len(x) != 3 or any(type(a) not in (int, float) or not math.isfinite(a) for a in x):
        raise ValueError(name + ' must be a finite XYZ array')
    return x


def valid_matrix(value):
    if (not isinstance(value, list) or len(value) != 4 or
        any(not isinstance(row, list) or len(row) != 4 for row in value) or
        any(type(v) not in (int, float) or not math.isfinite(v) for row in value for v in row) or
        any(abs(value[3][i] - [0, 0, 0, 1][i]) > 1e-8 for i in range(4))):
        raise ValueError('Every proposed matrix must be a finite, affine, row-major 4x4 matrix')
    return value


def check_views(a, default=None):
    views = a.get('views', default)
    allowed = {'front', 'back', 'left', 'right', 'three_quarter', 'top'}
    if views is not None and (not isinstance(views, list) or not 1 <= len(views) <= 6 or
                              len(set(views)) != len(views) or any(s not in allowed for s in views)):
        raise ValueError('views must be distinct names from the six supported views')
    if 'image_size' in a and (type(a['image_size']) is not int or not 256 <= a['image_size'] <= 1600):
        raise ValueError('image_size must be 256..1600')
    if 'objects' in a and (not isinstance(a['objects'], list) or not 1 <= len(a['objects']) <= 100 or
                           any(not isinstance(s, str) or not s for s in a['objects'])):
        raise ValueError('objects must contain 1..100 part names')
    if 'focus_world' in a: v3(a['focus_world'], 'focus_world')
    if 'front_world' in a: v3(a['front_world'], 'front_world')
    if 'up_world' in a: v3(a['up_world'], 'up_world')
    if 'up_world' in a and 'front_world' not in a:
        raise ValueError('up_world requires reference-confirmed front_world')
    if 'ortho_scale' in a and (type(a['ortho_scale']) not in (int,float) or
                               not math.isfinite(a['ortho_scale']) or a['ortho_scale'] <= 0):
        raise ValueError('ortho_scale must be finite and positive')


def check_checks(a):
    checks = a.get('checks', [])
    if not isinstance(checks, list) or len(checks) > 50:
        raise ValueError('checks must contain at most 50 manual constraints')
    for c in checks:
        if not isinstance(c, dict) or not isinstance(c.get('part'), str) or not c['part']:
            raise ValueError('Each check must identify an existing part')
        if ('local_axis' in c) != ('expected_world_axis' in c):
            raise ValueError('Both local_axis and expected_world_axis are required for an orientation check')
        if 'local_axis' in c:
            v3(c['local_axis'], 'local_axis');v3(c['expected_world_axis'], 'expected_world_axis')
        d = c.get('minimum_dot', .8)
        if type(d) not in (int,float) or not -1 <= d <= 1 or not math.isfinite(d):
            raise ValueError('minimum_dot must be -1..1')


def v3_job(name, args):
    a = dict(args)
    if name in ('assembly_digest', 'detect_joints', 'propose_joint_fit', 'preview_fits',
                'review_sheet', 'reference_pose_audit', 'verify_delivery', 'rank_fit_proposals','refine_rigid_fit'):
        a['input_blend'] = str(base.resolve_user_file(a.get('input_blend'), '.blend', True))
    if name in ('preview_fits', 'review_sheet'):
        a['output_dir'] = str(base.resolve_user_file(a.get('output_dir')))
        check_views(a, ['three_quarter'] if name == 'preview_fits' else None)
    if name == 'detect_joints':
        if 'parts' in a and (not isinstance(a['parts'], list) or not 1 <= len(a['parts']) <= 40 or
                             any(not isinstance(v, str) or not v for v in a['parts'])):
            raise ValueError('parts must be 1..40 object names')
    if name in ('detect_joints', 'propose_joint_fit'):
        for field, default, mini, maxi in [('max_faces',12000,500,40000), ('top_k',8,1,20)]:
            k = a.get(field, default)
            if type(k) is not int or not mini <= k <= maxi:
                raise ValueError(f'{field} must be {mini}..{maxi}')
    if name == 'propose_joint_fit':
        for field in ('moving_part','target_part'):
            if not isinstance(a.get(field), str) or not a[field]:
                raise ValueError(field + ' required')
        pairs = a.get('max_pairs', 2)
        if type(pairs) is not int or not 1 <= pairs <= 5:
            raise ValueError('max_pairs must be 1..5')
        if 'twists_deg' in a and (not isinstance(a['twists_deg'], list) or not 1 <= len(a['twists_deg']) <= 8 or
                                 any(type(k) not in (int,float) or not math.isfinite(k) for k in a['twists_deg'])):
            raise ValueError('twists_deg must contain 1..8 finite values')
        for field in ('moving_anchor', 'target_anchor'):
            if field in a:
                anchor = a[field]
                if not isinstance(anchor, dict): raise ValueError(field + ' must be an object')
                for v in ('center_world','normal_world'): v3(anchor.get(v), v)
                if 'tangent_world' in anchor: v3(anchor['tangent_world'],'tangent_world')
        if 'gap' in a and (type(a['gap']) not in (int,float) or not math.isfinite(a['gap'])):
            raise ValueError('gap must be finite')
    if name == 'compare_checkpoints':
        a['previous_blend'] = str(base.resolve_user_file(a.get('previous_blend'), '.blend', True))
        a['current_blend'] = str(base.resolve_user_file(a.get('current_blend'), '.blend', True))
        if 'allow_baked_rigid' in a and type(a['allow_baked_rigid']) is not bool:
            raise ValueError('allow_baked_rigid must be boolean')
        pairs = a.get('joints', [])
        if not isinstance(pairs, list) or len(pairs) > 40:
            raise ValueError('joints must contain at most 40 part pairs')
        for pair in pairs:
            if (not isinstance(pair, dict) or any(not isinstance(pair.get(k), str) or not pair[k] for k in ('a', 'b'))
                    or pair['a'] == pair['b']):
                raise ValueError('Each joint needs distinct nonempty a and b object names')
    if name in ('rank_fit_proposals','refine_rigid_fit'):
        for key in ('moving_part','target_part'):
            if not isinstance(a.get(key),str) or not a[key]:
                raise ValueError(key + ' required')
        v3(a.get('center_world'), 'center_world')
        radius=a.get('radius')
        if type(radius) not in (int,float) or not math.isfinite(radius) or radius <= 0:
            raise ValueError('radius must be positive finite in native Blender units')
        if name == 'refine_rigid_fit':
            valid_matrix(a.get('matrix_world'))
            it=a.get('iterations',6)
            if type(it) is not int or not 1<=it<=10:raise ValueError('iterations must be 1..10')
        else:
            proposals=a.get('proposals')
            if not isinstance(proposals,list) or not 1<=len(proposals)<=16:
                raise ValueError('Rank 1..16 proposed transforms')
            for p in proposals:
                if not isinstance(p,dict):raise ValueError('Each proposal must be an object')
                valid_matrix(p.get('matrix_world'))
            check_checks({'checks':a.get('manual_checks',[])})
    if name == 'preview_fits':
        proposals = a.get('proposals')
        if not isinstance(proposals, list) or not 1 <= len(proposals) <= 4:
            raise ValueError('preview_fits expects 1..4 candidate matrices')
        if len(a.get('views', ['three_quarter'])) > 2:
            raise ValueError('Preview at most 2 angles for each candidate (final review covers all six)')
        for p in proposals:
            if not isinstance(p, dict) or not isinstance(p.get('moving_part'),str):
                raise ValueError('Every proposal needs moving_part')
            valid_matrix(p.get('matrix_world'))
    if name in ('reference_pose_audit', 'verify_delivery'):
        check_checks(a)
    if name == 'verify_delivery' and 'contacts' in a:
        if not isinstance(a['contacts'], list) or len(a['contacts']) > 20:
            raise ValueError('At most 20 contact pairs')
        for p in a['contacts']:
            if not isinstance(p, dict) or not isinstance(p.get('a'),str) or not isinstance(p.get('b'),str):
                raise ValueError('Contact pairs require a and b')
    if name == 'review_sheet':
        if 'views' in a and len(a['views']) > 6: raise ValueError('At most six views')
    if name in base_names:
        a = old_prep(name, args)
    else:
        if name not in new_names:
            raise ValueError('Unsupported tool: ' + name)
        a['action'] = name
    return a

base_names = {x['name'] for x in base.TOOLS}
old_prep = base.prep_job
new_names = {'assembly_digest','detect_joints','propose_joint_fit','preview_fits','review_sheet','reference_pose_audit','verify_delivery','rank_fit_proposals','refine_rigid_fit','compare_checkpoints'}
base.prep_job = v3_job

TEXT = {'type': 'string'}
VECTOR = {'type': 'array', 'items': {'type': 'number'}, 'minItems': 3, 'maxItems': 3}
MATRIX = {'type': 'array', 'minItems': 4, 'maxItems': 4, 'items':
          {'type': 'array', 'items': {'type': 'number'}, 'minItems': 4, 'maxItems': 4}}
INPUT = {'input_blend': TEXT}
FOLDER = {'output_dir': TEXT}
POSE = {'moving_part':TEXT,'matrix_world':MATRIX,'id':TEXT}
CHECK = {'part': TEXT, 'label': TEXT, 'local_axis': VECTOR, 'expected_world_axis': VECTOR,
         'minimum_dot': {'type':'number','minimum':-1,'maximum':1},'reference':TEXT}
ANCHOR = {'center_world':VECTOR, 'normal_world':VECTOR, 'tangent_world':VECTOR,
          'approx_surface_area': {'type':'number','exclusiveMinimum':0}}
CONTACT = {'a':TEXT,'b':TEXT,'max_samples':{'type':'integer','minimum':16,'maximum':2000},
           'confirm_inside':{'type':'boolean'},'penetration_tolerance':{'type':'number','minimum':0},
           'roi_world':base.schema({'min':VECTOR,'max':VECTOR},['min','max'])}
VIEW = {'views': {'type':'array','items':{'type':'string','enum':['front','back','left','right','three_quarter','top']}},
        'image_size': {'type':'integer','minimum':256,'maximum':1600},
        'objects': {'type':'array','items':TEXT}, 'focus_world':VECTOR,
        'front_world':VECTOR,'up_world':VECTOR,
        'ortho_scale': {'type':'number','exclusiveMinimum':0}}

def add(name, desc, props, required):
    base.TOOLS.append({'name':name,'description':desc,'inputSchema':base.schema(props,required)})

add('assembly_digest','Compact audit and part bounds for low-token planning, with original-source SHA checks.',INPUT,['input_blend'])
add('detect_joints','Read-only bounded scan of approximately planar candidate joint patches. Heuristics; not guaranteed pegs/sockets.',
    {**INPUT,'parts':{'type':'array','items':TEXT},'max_faces':{'type':'integer','minimum':500,'maximum':40000},
     'top_k':{'type':'integer','minimum':1,'maximum':20}},['input_blend'])
add('propose_joint_fit','Generate rigid-only alternate mating poses from detected patch IDs or reference-confirmed anchor frames. NEVER commits; variants have no semantic guarantee.',
    {**INPUT,'moving_part':TEXT,'target_part':TEXT,'moving_candidate':TEXT,'target_candidate':TEXT,
     'moving_anchor':base.schema(ANCHOR,['center_world','normal_world']),
     'target_anchor':base.schema(ANCHOR,['center_world','normal_world']),
     'max_faces':{'type':'integer','minimum':500,'maximum':40000}, 'top_k':{'type':'integer','minimum':1,'maximum':20},
     'max_pairs':{'type':'integer','minimum':1,'maximum':5},'twists_deg':{'type':'array','items':{'type':'number'}},
     'gap':{'type':'number'}},['input_blend','moving_part','target_part'])
add('rank_fit_proposals','Read-only ROI nearest-surface scoring and optional explicit manual-axis checks; sorts candidates but is NOT anatomical proof.',
    {**INPUT,'moving_part':TEXT,'target_part':TEXT,'center_world':VECTOR,'radius':{'type':'number','exclusiveMinimum':0},
     'proposals':{'type':'array','minItems':1,'maxItems':16,'items':base.schema(POSE,['moving_part','matrix_world'])},
     'manual_checks':{'type':'array','items':base.schema(CHECK,['part'])}},
    ['input_blend','moving_part','target_part','center_world','radius','proposals'])
add('refine_rigid_fit','Optional bounded proper-rotation/no-scale local ICP from an already plausible pose and explicit joint ROI. Read-only; return new matrix for review.',
    {**INPUT,'moving_part':TEXT,'target_part':TEXT,'matrix_world':MATRIX,'center_world':VECTOR,
     'radius':{'type':'number','exclusiveMinimum':0},'iterations':{'type':'integer','minimum':1,'maximum':10}},
    ['input_blend','moving_part','target_part','matrix_world','center_world','radius'])
add('compare_checkpoints','Read-only comparison of saved revisions: moved part centers/angles, baseline agreement, and optional joint-relative transforms that cancel common whole-figure motion. Describes edits, not fit acceptance.',
    {'previous_blend':TEXT, 'current_blend':TEXT, 'allow_baked_rigid':{'type':'boolean'},
     'joints':{'type':'array','maxItems':40,'items':base.schema({'a':TEXT,'b':TEXT},['a','b'])}},
    ['previous_blend','current_blend'])
add('preview_fits','Preview 1..4 uncommitted rigid poses from proposals in one contact sheet, without altering original blend.',
    {**INPUT, **FOLDER, **VIEW, 'proposals':{'type':'array','minItems':1,'maxItems':4,'items':base.schema(POSE,['moving_part','matrix_world'])}},
    ['input_blend','output_dir','proposals'])
add('review_sheet','Render six manual-review angles into one contact sheet (plus original PNGs); optional part-focus to minimize image/token cost.',
    {**INPUT,**FOLDER,**VIEW},['input_blend','output_dir'])
add('reference_pose_audit','Enforce explicit reference/manual-derived part presence and facing-axis constraints; does not itself interpret PDF/images.',
    {**INPUT,'checks':{'type':'array','items':base.schema(CHECK,['part'])}},['input_blend','checks'])
add('verify_delivery','Check saved blend geometry, all available original-STL hashes, manual axis constraints, optional contact diagnostics; never assert visual fit automatically.',
    {**INPUT,'checks':{'type':'array','items':base.schema(CHECK,['part'])},
     'contacts':{'type':'array','items':base.schema(CONTACT,['a','b'])}},['input_blend'])

old_response = base.method_response

def response(msg):
    if msg.get('method') == 'initialize':
        ret = old_response(msg)
        ret['result']['serverInfo']['version'] = '0.3.1'
        return ret
    if msg.get('method') == 'tools/call':
        name = (msg.get('params') or {}).get('name')
        if name in new_names:
            id_ = msg.get('id')
            try:
                result = base.run_worker(name, (msg.get('params') or {}).get('arguments') or {})
                # Single concise JSON block, single composite PNG. Detail remains on disk.
                compact = dict(result)
                if name in ('review_sheet','preview_fits'):
                    compact.pop('all_render_paths', None)
                content = [{'type':'text','text':json.dumps(compact,ensure_ascii=False,separators=(',',':'),allow_nan=False)}]
                img = result.get('sheet')
                if img and Path(img).stat().st_size <= base.MAX_RENDER_IMAGE_BYTES:
                    content.append({'type':'image','mimeType':'image/png',
                                    'data':base64.b64encode(Path(img).read_bytes()).decode('ascii')})
                return {'jsonrpc':'2.0','id':id_,'result':{'content':content,'isError':False}}
            except Exception as exc:
                return {'jsonrpc':'2.0','id':id_,'result':{'content':[{'type':'text','text':str(exc)}],'isError':True}}
    return old_response(msg)

base.method_response = response
if __name__ == '__main__':
    base.main()

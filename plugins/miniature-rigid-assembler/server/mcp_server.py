#!/usr/bin/env python3
"""Local stdio MCP server launching headless Blender for rigid-only scanned-miniature assembly.
Python 3.10+ standard library only. No remote network, shell, or arbitrary execution tool.
"""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get('MINI_ASSEMBLY_ROOT', str(Path.home()))).expanduser().resolve()
WORKER = Path(__file__).with_name('blender_worker.py').resolve()
MAX_RENDER_IMAGE_BYTES = 3_000_000


def resolve_user_file(name, extension=None, must_exist=False):
    if not isinstance(name, str) or not name.strip():
        raise ValueError('A nonempty file path is required.')
    path = Path(name).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError('File path must remain within MINI_ASSEMBLY_ROOT: ' + str(ROOT))
    if extension and path.suffix.lower() != extension:
        raise ValueError('Expected ' + extension + ' file: ' + str(path))
    if must_exist and not path.is_file():
        raise ValueError('Input file does not exist: ' + str(path))
    return path


def find_blender():
    explicit = os.environ.get('BLENDER_BIN')
    if explicit:
        if Path(explicit).is_file():
            return explicit
        found = shutil.which(explicit)
        if found:
            return found
        raise ValueError('BLENDER_BIN does not point to an executable Blender: ' + explicit)
    p = shutil.which('blender')
    if p:
        return p
    if sys.platform == 'win32':
        for folder in (os.environ.get('ProgramFiles', r'C:\Program Files'),
                       os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')):
            for exe in sorted(Path(folder).glob('Blender Foundation/Blender */blender.exe'), reverse=True):
                return str(exe)
    raise ValueError('Blender was not found. Install Blender or set BLENDER_BIN to the absolute path of blender.exe / blender.')


def require_move_list(value):
    if not isinstance(value, list) or len(value) < 1 or len(value) > 100:
        raise ValueError('moves must contain 1 to 100 part moves.')
    for item in value:
        if not isinstance(item, dict) or not isinstance(item.get('object'), str):
            raise ValueError('Each move requires an object name.')
        for k in ('rotation_deg', 'translation'):
            if k in item and (not isinstance(item[k], list) or len(item[k]) != 3 or
                              not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in item[k])):
                raise ValueError(k + ' must be three numeric coordinates.')
    return value


def prep_job(name, args):
    a = dict(args)
    if name == 'create_assembly':
        files = a.get('stl_files')
        if not isinstance(files, list) or not 1 <= len(files) <= 100:
            raise ValueError('Supply a list of 1 to 100 original STL files.')
        a['stl_files'] = [str(resolve_user_file(p, '.stl', True)) for p in files]
        a['output_blend'] = str(resolve_user_file(a.get('output_blend'), '.blend'))
    elif name == 'baseline_blend':
        a['input_blend'] = str(resolve_user_file(a.get('input_blend'), '.blend', True))
        a['output_blend'] = str(resolve_user_file(a.get('output_blend'), '.blend'))
    elif name in ('transform_group', 'set_part_transforms', 'surface_contacts'):
        a['input_blend'] = str(resolve_user_file(a.get('input_blend'), '.blend', True))
        if name != 'surface_contacts':
            a['output_blend'] = str(resolve_user_file(a.get('output_blend'), '.blend'))
        if name == 'transform_group':
            names = a.get('objects')
            if not isinstance(names, list) or not 1 <= len(names) <= 100 or any(not isinstance(n, str) or not n for n in names):
                raise ValueError('objects must contain 1 to 100 part names.')
        elif name == 'set_part_transforms':
            entries = a.get('transforms')
            if not isinstance(entries, list) or not 1 <= len(entries) <= 100:
                raise ValueError('transforms must contain 1 to 100 entries.')
            if any(not isinstance(p, dict) or not isinstance(p.get('object'), str) or 'matrix_world' not in p for p in entries):
                raise ValueError('Each transform requires object and matrix_world.')
        else:
            contacts = a.get('contacts')
            if not isinstance(contacts, list) or not 1 <= len(contacts) <= 25:
                raise ValueError('contacts must contain 1 to 25 pairs.')
            if any(not isinstance(p, dict) or not isinstance(p.get('a'), str) or not isinstance(p.get('b'), str) for p in contacts):
                raise ValueError('Each pair requires a and b names.')
    elif name == 'move_parts':
        a['input_blend'] = str(resolve_user_file(a.get('input_blend'), '.blend', True))
        a['output_blend'] = str(resolve_user_file(a.get('output_blend'), '.blend'))
        a['moves'] = require_move_list(a.get('moves'))
    elif name in ('inspect_assembly', 'audit_assembly', 'render_assembly'):
        a['input_blend'] = str(resolve_user_file(a.get('input_blend'), '.blend', True))
        if name == 'render_assembly':
            a['output_dir'] = str(resolve_user_file(a.get('output_dir')))
            if 'objects' in a and (not isinstance(a['objects'], list) or not a['objects'] or len(a['objects']) > 100 or any(not isinstance(n, str) for n in a['objects'])):
                raise ValueError('objects must contain 1 to 100 names.')
            if 'image_size' in a and (isinstance(a['image_size'], bool) or not isinstance(a['image_size'], int) or not 256 <= a['image_size'] <= 2400):
                raise ValueError('image_size must be an integer between 256 and 2400.')
            if 'focus_world' in a and (not isinstance(a['focus_world'], list) or len(a['focus_world']) != 3 or any(isinstance(v, bool) or not isinstance(v, (float, int)) for v in a['focus_world'])):
                raise ValueError('focus_world must contain three numbers.')
            if 'ortho_scale' in a and (isinstance(a['ortho_scale'], bool) or not isinstance(a['ortho_scale'], (float, int)) or a['ortho_scale'] <= 0):
                raise ValueError('ortho_scale must be positive.')
            if 'include_images' in a and not isinstance(a['include_images'], bool):
                raise ValueError('include_images must be boolean.')
            allowed_views = {'front', 'back', 'left', 'right', 'three_quarter', 'top'}
            if 'views' in a and (not isinstance(a['views'], list) or not a['views'] or
                                 not set(a['views']) <= allowed_views):
                raise ValueError('Invalid views; select from: ' + ', '.join(sorted(allowed_views)))
        if name == 'audit_assembly' and 'contacts' in a:
            if not isinstance(a['contacts'], list) or len(a['contacts']) > 50:
                raise ValueError('contacts must be an array of at most 50 items.')
            for p in a['contacts']:
                if not isinstance(p, dict) or not isinstance(p.get('a'), str) or not isinstance(p.get('b'), str):
                    raise ValueError('Contact checks need a and b object names.')
    else:
        raise ValueError('Unknown tool name: ' + name)
    if 'output_blend' in a and Path(a['output_blend']).exists():
        raise ValueError('Output file already exists. Use a NEW versioned filename instead.')
    a['action'] = name
    return a


def run_worker(name, args):
    job = prep_job(name, args)
    blender = find_blender()
    with tempfile.TemporaryDirectory(prefix='mini_rigid_') as temp:
        job_path = Path(temp) / 'job.json'
        result_path = Path(temp) / 'result.json'
        job_path.write_text(json.dumps(job, allow_nan=False), encoding='utf-8')
        cmd = [blender, '--background', '--factory-startup', '--python', str(WORKER), '--',
               str(job_path), str(result_path)]
        try:
            completed = subprocess.run(cmd, cwd=str(ROOT), capture_output=True,
                                       text=True, encoding='utf-8', errors='replace', timeout=300, shell=False)
        except subprocess.TimeoutExpired:
            raise ValueError('Blender operation exceeded 300 seconds; inspect the model and try a smaller operation.')
        if not result_path.exists():
            raise ValueError('Blender failed before producing its result (exit %s): %s' %
                             (completed.returncode, (completed.stderr + '\n' + completed.stdout)[-1800:]))
        response = json.loads(result_path.read_text(encoding='utf-8'))
        if not response.get('ok'):
            raise ValueError('Blender operation rejected: ' + response.get('error', 'unknown error'))
        return response['result']


BASE_ARGS = {'input_blend': {'type': 'string', 'description': 'Existing .blend path inside MINI_ASSEMBLY_ROOT.'}}
OUTPUT_ARGS = {'output_blend': {'type': 'string', 'description': 'New .blend path (must NOT already exist).'}}

def schema(props, required):
    return {'type': 'object', 'properties': props, 'required': required, 'additionalProperties': False}


TOOLS = [
    {'name': 'create_assembly',
     'description': 'Import original individual STL scans into a new locked-baseline Blender project. No scaling, mesh changes or fusion. Output is new .blend.',
     'inputSchema': schema({'stl_files': {'type': 'array', 'items': {'type': 'string'}, 'minItems': 1, 'maxItems': 100}, **OUTPUT_ARGS}, ['stl_files', 'output_blend'])},
    {'name': 'baseline_blend',
     'description': 'Take an existing untouched source .blend, record its mesh signatures and linear scale baseline, and save a separate locked copy. Cannot prove it matches missing raw STLs.',
     'inputSchema': schema({**BASE_ARGS, **OUTPUT_ARGS}, ['input_blend', 'output_blend'])},
    {'name': 'inspect_assembly',
     'description': 'Inspect named parts, bounding boxes, scene units and geometry/scale audit of existing locked .blend.',
     'inputSchema': schema(BASE_ARGS, ['input_blend'])},
    {'name': 'move_parts',
     'description': 'Apply named rigid translation + XYZ Euler rotation about each current part bounding-box center. Incremental, world-axis transforms only. Always output a NEW .blend; do not scale or deform any mesh.',
     'inputSchema': schema({**BASE_ARGS, **OUTPUT_ARGS,
       'moves': {'type': 'array', 'minItems': 1, 'maxItems': 100, 'items': {
         'type': 'object', 'properties': {'object': {'type': 'string'},
           'translation': {'type': 'array', 'items': {'type': 'number'}, 'minItems': 3, 'maxItems': 3,
                           'description': 'Incremental world-space shift in Blender native coordinate units.'},
           'rotation_deg': {'type': 'array', 'items': {'type': 'number'}, 'minItems': 3, 'maxItems': 3,
                            'description': 'Incremental XYZ Euler rotations in degrees; rotate about part geometry center.'}},
         'required': ['object'], 'additionalProperties': False}}}, ['input_blend', 'output_blend', 'moves'])},
    {'name': 'audit_assembly',
     'description': 'Verify all original part meshes and scale metrics unchanged. Optional approximate nearest-vertex gap checks between named part pairs, never a substitute for visual review.',
     'inputSchema': schema({**BASE_ARGS, 'contacts': {'type': 'array', 'items': {
        'type': 'object', 'properties': {'a': {'type': 'string'}, 'b': {'type': 'string'},
           'max_vertex_gap': {'type': 'number'}}, 'required': ['a', 'b'], 'additionalProperties': False}}}, ['input_blend'])},
    {'name': 'render_assembly',
     'description': 'Render headless orthographic multi-angle PNG reviews of locked assembly without saving any preview modifications to source .blend. Returns image previews for up to 2 views.',
     'inputSchema': schema({**BASE_ARGS, 'output_dir': {'type': 'string', 'description': 'Folder for new review PNG images.'},
        'views': {'type': 'array', 'items': {'type': 'string', 'enum': ['front', 'back', 'left', 'right', 'three_quarter', 'top']}},
        'objects': {'type': 'array', 'items': {'type': 'string'}, 'minItems': 1, 'maxItems': 100},
        'focus_world': {'type': 'array', 'items': {'type': 'number'}, 'minItems': 3, 'maxItems': 3},
        'ortho_scale': {'type': 'number', 'exclusiveMinimum': 0},
        'image_size': {'type': 'integer', 'minimum': 256, 'maximum': 2400},
        'include_images': {'type': 'boolean', 'description': 'Return image blocks (default true); false returns paths only to reduce context.'}},
        ['input_blend', 'output_dir'])}
]

VECTOR3 = {'type': 'array', 'items': {'type': 'number'}, 'minItems': 3, 'maxItems': 3}
MATRIX4 = {'type': 'array', 'minItems': 4, 'maxItems': 4,
           'items': {'type': 'array', 'items': {'type': 'number'}, 'minItems': 4, 'maxItems': 4}}
TOOLS.extend([
    {'name': 'transform_group',
     'description': 'Rotate connected scanned parts together around an explicit shared world joint pivot/axis, preserving their relative fit. Optional world translation. Original meshes and scale invariant; saves and reopens a new file.',
     'inputSchema': schema({**BASE_ARGS, **OUTPUT_ARGS,
                           'objects': {'type': 'array', 'items': {'type': 'string'}, 'minItems': 1, 'maxItems': 100},
                           'pivot_world': VECTOR3, 'axis_world': VECTOR3, 'angle_deg': {'type': 'number'},
                           'translation': VECTOR3},
                          ['input_blend', 'output_blend', 'objects', 'pivot_world', 'axis_world', 'angle_deg'])},
    {'name': 'set_part_transforms',
     'description': 'Apply absolute row-major world matrices for verified pose reuse or joint fitting. Scale/shear/parity changes fail the baseline audit. Other mesh world poses remain fixed. Saves and reopens a new file.',
     'inputSchema': schema({**BASE_ARGS, **OUTPUT_ARGS,
                           'transforms': {'type': 'array', 'minItems': 1, 'maxItems': 100,
                                          'items': schema({'object': {'type': 'string'}, 'matrix_world': MATRIX4}, ['object', 'matrix_world'])}},
                          ['input_blend', 'output_blend', 'transforms'])},
    {'name': 'surface_contacts',
     'description': 'Read-only bidirectional sampled vertex-to-triangle joint distances with optional world ROI and bounded ray inside checks for edge-closed meshes. Reports diagnostics, never certifies fit or modifies pose.',
     'inputSchema': schema({**BASE_ARGS, 'contacts': {'type': 'array', 'minItems': 1, 'maxItems': 25,
         'items': schema({'a': {'type': 'string'}, 'b': {'type': 'string'},
                          'max_samples': {'type': 'integer', 'minimum': 16, 'maximum': 2000},
                          'penetration_tolerance': {'type': 'number', 'minimum': 0}, 'confirm_inside': {'type': 'boolean'},
                          'roi_world': schema({'min': VECTOR3, 'max': VECTOR3}, ['min', 'max'])}, ['a', 'b'])}},
                          ['input_blend', 'contacts'])}
])


def reply(message):
    sys.stdout.write(json.dumps(message, separators=(',', ':'), ensure_ascii=False, allow_nan=False) + '\n')
    sys.stdout.flush()


def method_response(msg):
    id_ = msg.get('id')
    method = msg.get('method')
    params = msg.get('params') or {}
    if method == 'initialize':
        return {'jsonrpc': '2.0', 'id': id_, 'result': {
            'protocolVersion': params.get('protocolVersion', '2024-11-05'),
            'capabilities': {'tools': {'listChanged': False}},
            'serverInfo': {'name': 'miniature-rigid-assembler', 'version': '0.2.0'}}}
    if method == 'ping':
        return {'jsonrpc': '2.0', 'id': id_, 'result': {}}
    if method == 'tools/list':
        return {'jsonrpc': '2.0', 'id': id_, 'result': {'tools': TOOLS}}
    if method == 'tools/call':
        name = params.get('name')
        try:
            if name not in {t['name'] for t in TOOLS}:
                raise ValueError('Unknown tool: ' + str(name))
            result = run_worker(name, params.get('arguments') or {})
            content = [{'type': 'text', 'text': json.dumps(result, indent=2, ensure_ascii=False)}]
            if name == 'render_assembly' and (params.get('arguments') or {}).get('include_images', True):
                for path in result.get('images', [])[:2]:
                    if Path(path).stat().st_size <= MAX_RENDER_IMAGE_BYTES:
                        content.append({'type': 'image', 'mimeType': 'image/png',
                                        'data': base64.b64encode(Path(path).read_bytes()).decode('ascii')})
            return {'jsonrpc': '2.0', 'id': id_, 'result': {'content': content, 'isError': False}}
        except Exception as exc:
            return {'jsonrpc': '2.0', 'id': id_, 'result': {
                'content': [{'type': 'text', 'text': str(exc)}], 'isError': True}}
    return {'jsonrpc': '2.0', 'id': id_, 'error': {'code': -32601, 'message': 'Method not found'}}


def main():
    # MCP stdio uses one JSON-RPC message per line. stdout is reserved for protocol messages.
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            data = json.loads(line)
            if data.get('method', '').startswith('notifications/') or 'id' not in data:
                continue
            reply(method_response(data))
        except Exception as exc:
            reply({'jsonrpc': '2.0', 'id': data.get('id') if isinstance(data, dict) else None,
                   'error': {'code': -32603, 'message': str(exc)}})

if __name__ == '__main__':
    main()

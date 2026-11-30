"""Read-only serialized STL topology audit; does not certify cavity removal."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import trimesh


def audit(path):
    path = Path(path)
    mesh = trimesh.load_mesh(path, process=True)
    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
        raise ValueError('Expected a nonempty triangle mesh')
    shells = mesh.split(only_watertight=False)
    closed = [s for s in shells if s.is_watertight and s.is_winding_consistent]
    negative = sum(float(s.volume) < 0 for s in closed)
    topology = bool(mesh.is_watertight and mesh.is_winding_consistent
                    and len(shells) == 1 and float(mesh.volume) > 0
                    and np.isfinite(mesh.vertices).all())
    return dict(path=str(path.resolve()), sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                triangles=len(mesh.faces), watertight=bool(mesh.is_watertight),
                winding_consistent=bool(mesh.is_winding_consistent), shell_count=len(shells),
                negative_closed_shells=negative, signed_volume=float(mesh.volume),
                topology_status='PASS' if topology else 'FAIL',
                sealed_cavity_status='FAIL' if negative else 'UNKNOWN',
                open_cavity_status='UNKNOWN', exterior_preservation_status='UNKNOWN',
                physical_print_status='UNKNOWN',
                limits='Topology audit only. Units follow the source coordinates. '
                       'No nesting, open-pocket, surface comparison or print-orientation audit.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stl', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    result = audit(args.stl)
    output = json.dumps(result, indent=2)
    if args.report:
        if args.report.resolve() == args.stl.resolve():
            parser.error('Report must not overwrite input')
        args.report.write_text(output + '\n', encoding='utf-8')
    print(output)
    raise SystemExit(0 if result['topology_status'] == 'PASS' else 1)

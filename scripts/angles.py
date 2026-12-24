"""Looks at the model from all round and puts the pictures on one named sheet. Changes nothing in the .blend.

    blender --background thing.blend --python angles.py -- --objects Box Dial --angles 8 --size 400

Without --objects it looks at everything that is drawn, floor included. --yaw 0,45 --height 10 choose the views; --at
x,y,z and --far bring the camera close to one place (metres), to look for cracks, hard edges and bare spots."""
import argparse
import math
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import common as C

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('--objects', nargs='*', default=[])
parser.add_argument('--angles', type=int, default=8)
parser.add_argument('--yaw', help='only these, in degrees: 0 is from the front, 90 from the right as you see it from there')
parser.add_argument('--height', type=float, default=12)
parser.add_argument('--at', help='x,y,z in metres')
parser.add_argument('--far', type=float, help='how far the camera stands from there, in metres')
parser.add_argument('--action')
parser.add_argument('--frame', type=int)
parser.add_argument('--size', type=int, default=400)
parser.add_argument('--columns', type=int, default=4)
parser.add_argument('--samples', type=int, default=32)
parser.add_argument('--cpu', action='store_true', help='leave the graphics card alone')
parser.add_argument('--out', default=os.path.join(C.OUT, 'angles.png'))
a = C.options(parser)

C.pose(a.action, a.frame)
corners = []
for o in C.objects(a.objects):
    m = np.array(o.matrix_world)
    corners.append(np.array([tuple(c) for c in o.bound_box]) @ m[:3, :3].T + m[:3, 3])
corners = np.concatenate(corners)
low, high = corners.min(0), corners.max(0)
middle = np.array([float(v) for v in a.at.split(',')]) if a.at else (low + high) / 2
lens = 2.2                                                        # in widths of the picture: about 80 mm, so that nothing is bent
far = a.far or np.linalg.norm(high - low) / 2 * lens * 2.15
C.light_up((low + high) / 2, np.linalg.norm(high - low) / 1.5)
print(f'ANGLES of {np.round((high - low) * 100, 2).tolist()} cm (x, y, z), camera {far:.2f} m away, drawn by {C.graphics_card(a.cpu)}')
names = {0: 'FRONT', 90: 'RIGHT', 180: 'BACK', 270: 'LEFT'}
cells, scratch = [], os.path.join(C.OUT, 'one angle.png')
for yaw in [float(v) for v in a.yaw.split(',')] if a.yaw else [360 / a.angles * k for k in range(a.angles)]:
    axes = C.looking(yaw, a.height)
    C.Camera(middle + axes[2] * far, axes, lens * 1000, (500, 500), (1000, 1000)).put((0, 0, 1000, 1000), a.size)
    p = C.render(scratch, a.samples)
    C.write(p, names.get(round(yaw) % 360, f'{yaw:.0f}'), 4, 4)
    cells.append(np.pad(p, ((0, 4), (0, 4), (0, 0))))
os.remove(scratch)
C.save_picture(C.sheet(cells, a.columns), a.out)

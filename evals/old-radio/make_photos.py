"""Makes the photos for this test: a radio like the one in assets/build_template.py, but with sizes that nobody was told.
They go into files/, and what is true goes into truth.json, which only the person who checks the result may read.

    blender --background --factory-startup --python make_photos.py -- [--seed 7] [--to folder]

One photo is stored lying on its side with a note about which way up it belongs, as phones do."""
import argparse
import importlib.util
import json
import os
import struct
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, '..', '..')
sys.path.insert(0, os.path.join(SKILL, 'scripts'))
import numpy as np
import common as C

parser = argparse.ArgumentParser()
parser.add_argument('--seed', type=int, default=7)
parser.add_argument('--to', default=HERE)
a = C.options(parser)
rng = np.random.default_rng(a.seed)
spec = importlib.util.spec_from_file_location('template', os.path.join(SKILL, 'assets', 'build_template.py'))
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)

near = lambda v, by: float(round(v + rng.uniform(-by, by), 4))
s = T.SIZE
s.update(wide=near(.252, .018), high=near(.150, .016), deep=near(.078, .016), edge=near(.011, .004))
s.update(dial=(near(-.052, .012), near(s['high'] * .68, .008), near(.088, .014), near(.034, .007)),
         knob_x=near(.078, .010), knob_z=(near(s['high'] * .72, .006), near(s['high'] * .40, .006)), knob=near(.0155, .003), knob_out=near(.015, .004),
         grille=(near(-.052, .010), near(s['high'] * .28, .004), near(.031, .005)),
         handle_wide=near(.150, .025), handle_high=near(.043, .012), handle=near(.0055, .0012))
t = np.linspace(0, 2 * np.pi, 40, endpoint=False)
r = .013 + .0035 * np.sin(2 * t + rng.uniform(0, 6)) + .002 * np.sin(3 * t + rng.uniform(0, 6)) + .001 * np.sin(5 * t + rng.uniform(0, 6))
patch = {'origin': [near(.045, .012), -s['deep'] / 2, near(.026, .003)], 'normal': [0, -1, 0], 'right': [1, 0, 0], 'up': [0, 0, 1],
         'points': np.stack([1.5 * r * np.cos(t), r * np.sin(t)], 1).round(5).tolist()}
T.build({'worn patch': patch})

C.graphics_card()
middle = np.array([0, 0, s['high'] / 2])
shots = {                                                         # yaw, height, roll, metres away, 35 mm lens, size, which way up it is stored
    'IMG_2041': (-27, 15, 2.5, .62, 26, (1600, 1200), 1), 'IMG_2042': (41, 24, -3, .55, 26, (1600, 1200), 6),
    'IMG_2043': (9, 47, 1, .60, 26, (1200, 1600), 1), 'IMG_2044': (-3, 6, -1, 1.15, 52, (1600, 1200), 1)}
truth = {'size': s, 'patch': patch, 'cameras': {}}
os.makedirs(os.path.join(a.to, 'files'), exist_ok=True)
for name, (yaw, height, roll, far, lens, size, turn) in shots.items():
    yaw, height, roll, far = yaw + rng.uniform(-4, 4), height + rng.uniform(-3, 3), roll + rng.uniform(-1, 1), far * rng.uniform(.93, 1.07)
    axes, c = C.looking(yaw, height), np.radians(roll)
    axes = np.array([[np.cos(c), np.sin(c), 0], [-np.sin(c), np.cos(c), 0], [0, 0, 1]]) @ axes
    aim = middle + rng.uniform(-.02, .02, 3)                      # nobody holds a phone exactly at the middle
    cam = C.Camera(aim + axes[2] * far, axes, lens * np.hypot(*size) / C.DIAGONAL, np.array(size) / 2, size)
    cam.put((0, 0, *size), size[0])
    p = C.render(os.path.join(C.OUT, 'photo.png'), 160)
    p[..., :3] = np.clip(p[..., :3] + rng.normal(0, .006, p.shape[:2])[..., None], 0, 1)
    path = os.path.join(a.to, 'files', name + '.jpg')
    C.save_picture(np.rot90(p, 1) if turn == 6 else p, path)
    if turn == 6:                                                 # the note a phone would add: which way up, and the lens
        notes = b'Exif\0\0II*\0' + struct.pack('<I', 8) + struct.pack('<HHHII', 2, 0x0112, 3, 1, turn) + struct.pack('<HHIII', 0x8769, 4, 1, 38, 0) + struct.pack('<HHHIII', 1, 0xA405, 3, 1, lens, 0)
        with open(path, 'rb') as f:
            data = f.read()
        with open(path, 'wb') as f:
            f.write(data[:2] + b'\xff\xe1' + struct.pack('>H', len(notes) + 2) + notes + data[2:])
    truth['cameras'][name] = cam.notes()
C.bpy.context.view_layer.update()
truth['places'] = {n: q.round(6).tolist() for n, q in C.places({}).items()}
with open(os.path.join(a.to, 'truth.json'), 'w', encoding='utf-8') as f:
    json.dump(truth, f, indent=1)
print('TRUTH written, not shown')

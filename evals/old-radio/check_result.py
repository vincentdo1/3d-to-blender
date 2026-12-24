"""Compares what was measured with what is true. Only for checking the test: whoever builds the radio must not read this.

    python check_result.py cameras.json                (any Python with numpy; Blender brings one)"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
truth = json.load(open(os.path.join(HERE, 'truth.json'), encoding='utf-8'))
found = json.load(open(sys.argv[1], encoding='utf-8'))
names = [n for n in found.get('real', {}) if n in truth['places']]
if len(names) < 4:
    sys.exit('STOPPED: there are no measured places in it; run solve_camera.py with --measure')
A, B = (np.array([d[n] for n in names]) for d in (found['real'], truth['places']))
a, b = A - A.mean(0), B - B.mean(0)                               # where it stands and how it is turned does not matter
u, s, v = np.linalg.svd(a.T @ b)
turn = u @ np.diag([1, 1, np.sign(np.linalg.det(u @ v))]) @ v
size = np.trace(a.T @ b @ turn.T) / (a ** 2).sum()
off = np.linalg.norm(a @ turn - b, axis=1) * 1000
print(f'PLACES: {len(names)} measured, off by {np.median(off):.2f} mm in the middle and {off.max():.2f} mm at most ({names[int(off.argmax())]}); size {100 / size - 100:+.2f} %')
for n, c in found['photos'].items():
    if n in truth['cameras']:
        t = truth['cameras'][n]
        away = np.degrees(np.arccos(np.clip((np.trace((np.array(c['axes']) @ turn) @ np.array(t['axes']).T) - 1) / 2, -1, 1)))
        print(f'CAMERA {n}: turned by {away:.2f} degrees from the true one, lens {100 * c["lens"] / t["lens"] - 100:+.1f} %')

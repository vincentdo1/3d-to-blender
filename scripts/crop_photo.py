"""Enlarges parts of photos and lays a numbered grid over them, so that places can be read off to a few pixels.
The numbers are pixels of the photo at full size, whatever size the sheet is shown at.

    blender --background --factory-startup --python crop_photo.py -- front.jpg front.jpg:600:300:900:600 --out crops.png

file:x0:y0:x1:y1 is a part, a file name alone is the whole photo."""
import argparse
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import common as C

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('parts', nargs='+')
parser.add_argument('--size', type=int, default=720, help='how large each part is drawn, in pixels')
parser.add_argument('--columns', type=int, default=2)
parser.add_argument('--no-grid', action='store_true')
parser.add_argument('--out', default=os.path.join(C.OUT, 'crops.png'))
a = C.options(parser)

photos, cells = {}, []
for part in a.parts:
    m = re.fullmatch(r'(.+):(-?\d+):(-?\d+):(-?\d+):(-?\d+)', part)
    path = m[1] if m else part
    if path not in photos:
        photos[path] = C.load_picture(path)
        h, w = photos[path].shape[:2]
        turn, lens = C.photo_facts(path)
        print('PHOTO', path, f'{w} x {h}', f'lens {lens} mm' if lens else 'lens not noted', '' if turn == 1 else '(stored lying on its side, turned upright here)', flush=True)
    p = photos[path]
    x0, y0, x1, y1 = [int(v) for v in m.groups()[1:]] if m else (0, 0, p.shape[1], p.shape[0])
    if x1 <= x0 or y1 <= y0:
        C.stop(f'{part}: the second corner has to lie right of and below the first')
    k = a.size / max(x1 - x0, y1 - y0)
    q = C.resize(C.cut(p, (x0, y0, x1, y1)), max(1, round((x1 - x0) * k)), max(1, round((y1 - y0) * k)))
    if not a.no_grid:
        step = next(s for s in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000) if (max(x1 - x0, y1 - y0) / s) <= 14)
        xs, ys = (range(-(-lo // step) * step, hi, step) for lo, hi in ((x0, x1), (y0, y1)))
        for v in xs:
            c = min(int((v - x0) * k), q.shape[1] - 1)
            q[:, c, :3] = q[:, c, :3] * .55 + np.array([1, 1, 0]) * .45
        for v in ys:
            r = min(int((v - y0) * k), q.shape[0] - 1)
            q[r, :, :3] = q[r, :, :3] * .55 + np.array([1, 1, 0]) * .45
        for v in xs:
            C.write(q, v, (v - x0) * k + 2, 0, 2)
        for v in ys:
            C.write(q, v, 0, (v - y0) * k + 2, 2)
    cells.append(np.pad(q, ((0, 6), (0, 6), (0, 0))))
C.save_picture(C.sheet(cells, a.columns), a.out)

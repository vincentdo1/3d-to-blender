"""Tries the tools on cases whose answer is known. Takes about half a minute.

    blender --background --factory-startup --python-exit-code 1 --python tests/test_tools.py

The last line says TESTS PASSED or which ones failed. If it is missing, the tests did not finish."""
import argparse
import contextlib
import io
import os
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import bmesh
import bpy
import numpy as np
import bring_over
import common as C
import solve_camera as S

failed, rng, folder = [], np.random.default_rng(3), tempfile.mkdtemp()


def check(name, good, what=''):
    print(('ok     ' if good else 'FAILED ') + name + (f': {what}' if what else ''), flush=True)
    if not good:
        failed.append(name)


# ---- Finding cameras -------------------------------------------------------------------------------------------------
# Places on a thing of 25 x 9 x 16 cm, seen by cameras that stand somewhere in front of it, read off to about 2 pixels.
PLACES = {f'p{i}': q for i, q in enumerate(np.array([(-.12, -.04, 0), (.12, -.04, 0), (-.12, -.04, .15), (.12, -.04, .15), (-.12, .04, .15), (.12, .04, .15), (-.09, -.045, .13), (-.02, -.045, .13), (.08, -.055, .11), (.08, -.055, .06), (-.05, -.041, .04), (-.08, 0, .16), (.08, 0, .16)]))}
blank = {}


def photo(yaw, height, roll, far, lens, size=(1600, 1200), noise=2., names=None, cut=None):
    """A photo with a known camera: its marks, and the camera."""
    axes, c = C.looking(yaw, height), np.radians(roll)
    axes = np.array([[np.cos(c), np.sin(c), 0], [-np.sin(c), np.cos(c), 0], [0, 0, 1]]) @ axes
    aim = np.array([0, 0, .075]) + rng.uniform(-.02, .02, 3)
    cam = C.Camera(aim + axes[2] * far, axes, lens * np.hypot(*size) / C.DIAGONAL, np.array(size) / 2, size)
    names = names or list(PLACES)
    seen = cam.see(np.array([PLACES[n] for n in names]))[0] + rng.normal(0, noise, (len(names), 2))
    if cut:                                                       # only a part of the photo was kept
        seen, size = seen - cut[:2], (cut[2] - cut[0], cut[3] - cut[1])
    if size not in blank:
        blank[size] = os.path.join(folder, f'{size[0]}x{size[1]}.png')
        with contextlib.redirect_stdout(io.StringIO()):
            C.save_picture(np.zeros((size[1], size[0], 4), np.float32), blank[size])
    return {'path': blank[size], 'points': {n: p.tolist() for n, p in zip(names, seen)}, 'cropped': bool(cut)}, cam


def solved(p, where=PLACES):
    """The camera that is found, and what is said about it."""
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        s = S.Shot('photo', p, where).solve()
        s.report(s.P)
    return s, said.getvalue()


def turned_by(a, b):
    return float(np.degrees(np.arccos(np.clip((np.trace(a.axes @ b.axes.T) - 1) / 2, -1, 1))))


worst, far_off = [], []
for yaw, height, roll, far, lens, size in ((-30, 15, 2, .6, 26, (1600, 1200)), (45, 25, -4, .5, 26, (1200, 1600)), (5, 50, 8, .7, 24, (1600, 1200)), (-70, 5, 0, .8, 35, (1600, 1200)), (160, 20, -10, .6, 26, (1600, 1200)), (15, -10, 3, .45, 14, (1600, 1200)), (-10, 10, 25, 1.6, 77, (1600, 1200))):
    p, cam = photo(yaw, height, roll, far, lens, size)
    s, _ = solved(p)
    worst.append(turned_by(s.cam, cam))
    far_off.append(abs(np.linalg.norm(s.cam.place) / np.linalg.norm(cam.place) - 1))
check('cameras from all round, 14 to 77 mm', max(worst) < 4, f'turned by {np.median(worst):.1f} degrees in the middle, {max(worst):.1f} at most; distance off by {100 * np.median(far_off):.0f} % in the middle')

p, cam = photo(-25, 20, 3, .6, 26, cut=(500, 250, 1500, 1050))
s, _ = solved(p)
mine = s.cam.stands(s.middle)[:2]
true = cam.stands(s.middle)[:2]
check('a cut photo', max(abs(a - b) for a, b in zip(mine, true)) < 5, f'seen from {mine[0]:.1f}, {mine[1]:.1f}; true {true[0]:.1f}, {true[1]:.1f}')

p, _ = photo(-25, 20, 3, .6, 26)
_, said = solved(p)
check('nothing to remark on good marks', 'LOOK' not in said, said if 'LOOK' in said else '')
q = {**p, 'points': {n: [1600 - x, y] for n, (x, y) in p['points'].items()}}
check('a mirror image is noticed', 'in a mirror' in solved(q)[1])
q = {**p, 'points': {**p['points'], 'p8': [p['points']['p8'][0] + 90, p['points']['p8'][1] - 60]}}
check('one wrong mark is noticed, and which', '"p8" fits worst' in solved(q)[1])
check('too few marks are noticed', 'only 5 places' in solved(photo(-25, 20, 3, .6, 26, names=['p0', 'p1', 'p2', 'p5', 'p9'])[0])[1])
check('marks in one plane are noticed', 'one plane' in solved(photo(-25, 20, 3, .6, 26, names=['p0', 'p1', 'p2', 'p3'])[0], {n: PLACES[n] for n in ('p0', 'p1', 'p2', 'p3')})[1])

# ---- Measuring: a model with wrong sizes, and four photos of the real thing --------------------------------------------
model = {n: q * (.9, .8, .95) + ((0, 0, .008) if n in ('p6', 'p7') else (0, 0, 0)) for n, q in PLACES.items()}
shots = []
with contextlib.redirect_stdout(io.StringIO()):
    for i, view in enumerate(((-30, 15, 2, .6, 26), (42, 22, -3, .55, 26), (8, 48, 1, .6, 26), (-3, 6, -1, 1.1, 52))):
        shots.append(S.Shot(f'photo {i}', photo(*view)[0], model).solve())
    sizes = [S.Size('wide', ['p2', 'p3', .24]), S.Size('high', ['p0', 'p2']), S.Size('deep', ['p2', 'p4', 'y'])]
    real = S.tell(shots, model, sizes, .05)
off = {s.name: 1000 * (s.of(real) - s.of(PLACES)) for s in sizes}
check('real sizes from a wrong model', max(abs(v) for v in off.values()) < 3, ', '.join(f'{n} off by {v:+.1f} mm' for n, v in off.items()))

# ---- The command line --------------------------------------------------------------------------------------------------
kept, sys.argv = sys.argv, ['blender', '--', '--at', '-0.1,0.2,-0.3', '--yaw', '-35,0', '--height', '-5', 'match.json']
parser = argparse.ArgumentParser()
for option in ('--at', '--yaw', '--height', 'match'):
    parser.add_argument(option)
given = C.options(parser)
check('places with a minus in front', (given.at, given.yaw, given.height, given.match) == ('-0.1,0.2,-0.3', '-35,0', '-5', 'match.json'))
sys.argv = kept

# ---- Pictures --------------------------------------------------------------------------------------------------------
picture = np.zeros((40, 60, 4), np.float32)
picture[..., 3], picture[:10, :20, 0], picture[-5:, -5:, 1] = 1, 1, 1
stored = {1: picture, 2: picture[:, ::-1], 3: picture[::-1, ::-1], 4: picture[::-1], 5: picture.transpose(1, 0, 2), 6: np.rot90(picture, 1), 7: picture[::-1, ::-1].transpose(1, 0, 2), 8: np.rot90(picture, -1)}
check('photos stored on their side', all(np.array_equal(C.upright(p, t), picture) for t, p in stored.items()))
noise = rng.random((30, 50, 4)).astype(np.float32)
check('making pictures smaller keeps their brightness', abs(C.resize(noise, 17, 11).mean() - noise.mean()) < 1e-3 and C.resize(noise, 120, 90).shape == (90, 120, 4))
check('41 letters', len(C.LETTERS) == 41 and all(len(v) == 15 for v in C.LETTERS.values()))

# ---- Patches that only touch ------------------------------------------------------------------------------------------
bm = bmesh.new()
grid = lambda n, x0, x1: [[bm.verts.new((x0 + (x1 - x0) * i / n, j / n, 0)) for j in range(n + 1)] for i in range(n + 1)]
for g in (grid(2, 0, 1), grid(8, 1, 2)):
    for i in range(len(g) - 1):
        for j in range(len(g) - 1):
            bm.faces.new((g[i][j], g[i + 1][j], g[i + 1][j + 1], g[i][j + 1]))
rim = lambda: [e for e in bm.edges if len(e.link_faces) == 1]
before = len(rim())
joined, added = bring_over.join_patches(bm, 1e-5)
inner = [e for e in rim() if all(abs(v.co.x - 1) < 1e-6 for v in e.verts)]
check('a fine patch is joined to a coarse one', not inner and added == 6, f'{before} open edges before, {len(rim())} after, none along the seam')
bm.free()

for f in blank.values():
    os.remove(f)
os.rmdir(folder)
print('TESTS FAILED: ' + ', '.join(failed) if failed else 'TESTS PASSED')
sys.exit(1 if failed else 0)

"""Finds out from where each photo was taken, from places marked both on the model and in the photo.

    blender --background thing.blend --python solve_camera.py -- match.json
    blender --background thing.blend --python solve_camera.py -- match.json --measure

The first solves every photo by itself and trusts the model's places. --measure solves all photos together and lets the
places move as well: it says where they are on the real thing, so it says what is wrong with the model. It needs two or
more photos of a thing that did not change its shape in between; three or more from well apart are better.

The cameras go into cameras.json beside match.json, where compare_photos.py and trace_to_surface.py find them."""
import argparse
import copy
import json
import math
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
import common as C


# ---- Sums ------------------------------------------------------------------------------------------------------------
def turned(w):
    """The rotation about the axis w by as many radians as w is long."""
    a = np.linalg.norm(w)
    if a < 1e-12:
        return np.eye(3)
    x, y, z = w / a
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * k @ k


def settle(off, x, size, rounds=150):
    """Levenberg and Marquardt's method. off(x) is what is left over, size how large a usual change of each number is."""
    lam, r = 1e-2, off(x)
    for _ in range(rounds):
        J = np.stack([(off(x + e) - off(x - e)) / 2e-4 for e in np.diag(size) * 1e-4], 1)
        A, g = J.T @ J, J.T @ r
        while True:
            step = -np.linalg.solve(A + np.diag(lam * np.diag(A) + 1e-9), g) * size
            new = off(x + step)
            if np.isfinite(new).all() and new @ new < r @ r:
                break
            lam *= 5
            if lam > 1e10:
                return x, r, A
        gain = r @ r - new @ new
        x, r, lam = x + step, new, max(lam * .2, 1e-9)
        if gain < 1e-9 * (r @ r) + 1e-13:
            break
    return x, r, A


def soft(d):
    """Counts large misses for less, so that one wrong mark cannot drag everything along."""
    n = np.linalg.norm(d, axis=1, keepdims=True)
    return d * np.sqrt(2 * (np.sqrt(1 + n * n) - 1)) / np.maximum(n, 1e-12)


# ---- One photo -------------------------------------------------------------------------------------------------------
class Shot:
    def __init__(self, name, photo, where):
        self.name = name
        image = bpy.data.images.load(photo['path'])
        w, h = image.size
        bpy.data.images.remove(image)
        turn, noted = C.photo_facts(photo['path'])
        self.size = (h, w) if turn >= 5 else (w, h)
        self.cropped = bool(photo.get('cropped'))
        unknown = [n for n in photo['points'] if n not in where]
        if unknown:
            print(f'LOOK {name}: not marked on the model, left out: {", ".join(unknown)}')
        self.names = [n for n in photo['points'] if n in where]
        self.seen = np.array([photo['points'][n] for n in self.names], float).reshape(-1, 2)
        if len(self.names) < 4:
            C.stop(f'{name} has {len(self.names)} places; it takes 6 or more to be sure, 4 at the very least')
        if (self.seen < 0).any() or (self.seen > self.size).any():
            print(f'LOOK {name}: some places lie outside the photo, which is {self.size[0]} x {self.size[1]}. Were they read from a smaller copy?')
        self.P = np.array([where[n] for n in self.names])
        self.middle = self.P.mean(0)
        self.big = 2 * np.linalg.norm(self.P - self.middle, axis=1).max()
        self.spread = 2 * np.linalg.norm(self.seen - self.seen.mean(0), axis=1).max()
        self.noise = max(1.5, .006 * self.spread)                 # how well a place is read off by eye, in pixels
        lens = photo.get('lens') or (None if self.cropped else noted)
        self.lens = (lens or 26) * math.hypot(*self.size) / C.DIAGONAL   # 26 mm: the main camera of most phones
        self.lens_sure = .04 if lens else .4                      # as a share: noted in the photo, or only guessed

    def camera(self, v):
        """v: turn (3), where the middle of the thing is (right, up, log of distance), log of the lens, centre (2)."""
        axes = turned(v[:3]) @ self.start
        far = self.big * math.exp(np.clip(v[5], -4, 7))           # a wild first step must not run away
        place = self.middle - np.array([v[3] * self.big, v[4] * self.big, -far]) @ axes
        centre = np.array(self.size) / 2 + v[7:9] * max(self.size)
        return C.Camera(place, axes, self.lens * math.exp(np.clip(v[6], -4, 4)), centre, self.size)

    def off(self, v, P, use=slice(None)):
        seen, far = self.camera(v).see(P[use])
        d = soft((seen - self.seen[use]) / self.noise)
        d[far < 1e-6] = 1e4                                       # behind the camera
        guess = [v[6] / self.lens_sure]
        return np.concatenate([d.ravel(), guess, v[7:9] / .1])

    def sizes(self, lens=True):
        c = .1 if self.cropped else 0.                            # a cut photo has lost its middle
        return np.array([.3, .3, .3, .2, .2, .2, .2 if lens else 0., c, c])

    def solve(self):
        """Tries views from all round, then settles the best ones."""
        tries = []
        for height in (-20, 10, 40, 75):
            for yaw in range(-180, 180, 30):
                self.start = C.looking(yaw, height)
                far = max(self.lens * self.big / self.spread, .6 * self.big)
                x, y = (self.seen.mean(0) - np.array(self.size) / 2) * (1, -1) / self.lens * far / self.big
                v, r, _ = settle(lambda v: self.off(v, self.P), np.array([0, 0, 0, x, y, math.log(far / self.big), 0, 0, 0.]), self.sizes(False), 12)
                tries.append((r @ r, v, self.start))
        ends = []
        for _, v, start in sorted(tries, key=lambda t: t[0])[:6]:
            self.start = start
            v, r, A = settle(lambda v: self.off(v, self.P), v, self.sizes())
            ends.append((r @ r, v, start, A))
        ends.sort(key=lambda t: t[0])
        cost, self.v, self.start, self.A = ends[0]
        self.cam = self.camera(self.v)
        self.twin = None
        for other, v, start, _ in ends[1:]:
            cam = self.at(v, start)
            away = math.degrees(math.acos(max(-1, min(1, (np.trace(cam.axes @ self.cam.axes.T) - 1) / 2))))
            if away > 12 and other < 2 * cost + 1:
                self.twin = cam
                break
        return self

    def at(self, v, start):
        kept, self.start = self.start, start
        cam = self.camera(v)
        self.start = kept
        return cam

    def miss(self, cam, P):
        """How far each place lies from its mark, in mm at its distance: right and down."""
        seen, far = cam.see(P)
        return (seen - self.seen) * far[:, None] / cam.lens * 1000

    def without(self, i):
        """How far place i would miss if it had not been used: that shows a wrong mark best."""
        use = np.arange(len(self.names)) != i
        v, _, _ = settle(lambda v: self.off(v, self.P, use), self.v, self.sizes(), 25)
        return np.linalg.norm(self.miss(self.camera(v), self.P)[i])

    def mirrored(self, fit):
        """Whether the marks would fit far better in a mirror: then left and right were mixed up, or the photo is a mirror image."""
        other = copy.copy(self)
        other.seen = self.seen * (-1, 1) + (self.size[0], 0)
        other.solve()
        return math.sqrt((np.linalg.norm(other.miss(other.cam, self.P), axis=1) ** 2).mean()) < fit / 3

    def report(self, P, alone=True, table=True):
        d = np.linalg.norm(self.miss(self.cam, P), axis=1)
        yaw, height, roll = self.cam.stands(P.mean(0))
        fit = math.sqrt((d ** 2).mean())
        far, s = np.linalg.norm(self.cam.place - P.mean(0)), self.sizes()
        give = np.sqrt(np.maximum(np.diag(np.linalg.pinv(self.A + np.eye(len(s)) * 1e-9)), 0)) * s       # how far each number could be off
        print(f'SOLVED {self.name}: fit {fit:.1f} mm, seen from yaw {yaw:.1f} height {height:.1f}, tipped {roll:.1f}' + (f' (to {math.degrees(np.linalg.norm(give[:3])):.0f} degrees)' if alone else '') +
              f', {far:.2f} m away' + (f' (to {100 * give[5]:.0f} %)' if alone else '') + f', lens {self.cam.lens_mm():.0f} mm, {len(d)} places', flush=True)
        if table:
            spare = [self.without(i) for i in range(len(d))] if len(d) > 5 else None
            for i, n in enumerate(self.names):
                x, y = self.miss(self.cam, P)[i]
                print(f'    {n:24s} model minus photo, in mm: {x:+6.1f} right {y:+6.1f} down' + (f'   if it had not been used: {spare[i]:5.1f}' if spare else ''))
            if spare and max(spare) > 4 * np.median(spare) and max(spare) > .02 * self.big * 1000:
                print(f'LOOK {self.name}: "{self.names[int(np.argmax(spare))]}" fits worst. Read it again in the photo; if it is right there, the model is wrong at that place')
        if alone:
            if fit > .02 * self.big * 1000 and self.mirrored(fit):
                print(f'LOOK {self.name}: in a mirror these marks would fit far better. Left and right are mixed up, or the photo is a mirror image')
            if len(d) < 6:
                print(f'LOOK {self.name}: only {len(d)} places. With fewer than 6 a wrong one cannot be noticed')
            if give[5] > .3:
                print(f'LOOK {self.name}: how far away the camera stood is hardly known. Mark places that lie further apart in depth, or note the lens ("lens": 26 is the main camera of most phones)')
            if self.twin:
                y, h, _ = self.twin.stands(P.mean(0))
                print(f'LOOK {self.name}: a view from yaw {y:.0f} height {h:.0f} fits almost as well. Mark a place that lies well in front of or behind the others')
            flat = np.linalg.svd(self.P - self.middle)[1]
            if flat[2] < .04 * flat[0]:
                print(f'LOOK {self.name}: all places lie in one plane, so distance and lens are badly known')
        else:                                                     # here the places were free to move, so only the reading can be wrong
            for i in np.flatnonzero((d > 3 * np.median(d)) & (d > .008 * self.big * 1000)):
                print(f'LOOK {self.name}: "{self.names[i]}" is {d[i]:.1f} mm off from what the other photos say. Read it again')
        return fit


# ---- All photos together ---------------------------------------------------------------------------------------------
class Size:
    """One entry of "sizes" in match.json: two places, then as wanted an axis ("x", "y", "z") and the true length in metres."""

    def __init__(self, name, entry):
        self.name, (self.a, self.b), rest = name, entry[:2], entry[2:]
        self.axis = next(('xyz'.index(r) for r in rest if isinstance(r, str)), None)
        self.known = next((float(r) for r in rest if not isinstance(r, str)), None)

    def of(self, where):
        d = np.asarray(where[self.b]) - np.asarray(where[self.a])
        return abs(d[self.axis]) if self.axis is not None else float(np.linalg.norm(d))


def laid_over(P, M, stretch):
    """Turns and shifts the real places until as many as possible lie where the model has them. What is left then shows
    where the model is wrong, and not how it stands. stretch: change the size as well, when nobody knows the true one."""
    big, w = np.ptp(M, axis=0).max(), np.ones(len(P))
    for _ in range(60):
        a, b = w @ P / w.sum(), w @ M / w.sum()
        u, _, v = np.linalg.svd(((P - a) * w[:, None]).T @ (M - b))
        turn = u @ np.diag([1, 1, np.sign(np.linalg.det(u @ v))]) @ v
        q = (P - a) @ turn
        k = (w[:, None] * q * (M - b)).sum() / (w[:, None] * q * q).sum() if stretch else 1.
        w = 1 / (np.linalg.norm(q * k + b - M, axis=1) + .005 * big)
    return (lambda x: (np.asarray(x) - a) @ turn * k + b), turn


def measure(shots, where, sizes, loose):
    """Solves all cameras and the real places at once. loose: how far the model may be off, as a share of its size."""
    names = sorted({n for s in shots for n in s.names})
    model = np.array([where[n] for n in names])
    index = {n: i for i, n in enumerate(names)}
    rows = [np.array([index[n] for n in s.names]) for s in shots]
    known = [s for s in sizes if s.known]
    first = np.mean([s.known / s.of(where) for s in known]) if known else 1.       # begin at the true size: then only the shape has to give
    for s in shots:
        s.P, s.middle, s.big = s.P * first, s.middle * first, s.big * first
    M = model * first
    big = 2 * np.linalg.norm(M - M.mean(0), axis=1).max()
    n9 = 9 * len(shots)

    def off(x):
        P = M + x[n9:].reshape(-1, 3) * big
        r = [s.off(x[9 * k:9 * k + 9], P[rows[k]]) for k, s in enumerate(shots)]
        return np.concatenate(r + [x[n9:] / loose] + [[(s.of(dict(zip(names, P))) / s.known - 1) / .002] for s in known])

    x = np.concatenate([s.v for s in shots] + [np.zeros(3 * len(names))])
    x, _, A = settle(off, x, np.concatenate([s.sizes() for s in shots] + [np.full(3 * len(names), .05)]), 80)
    P = M + x[n9:].reshape(-1, 3) * big
    for k, s in enumerate(shots):
        s.v = x[9 * k:9 * k + 9]
        s.cam = s.camera(s.v)
    # how sure: leave out what no photo can tell, namely where the thing stands and how it is turned (and its size)
    d = P - P.mean(0)
    free = [np.tile(e, len(P)) for e in np.eye(3)] + [np.cross(e, d).ravel() for e in np.eye(3)] + ([] if known else [d.ravel()])
    q, _ = np.linalg.qr(np.stack(free, 1))
    keep = np.eye(len(q)) - q @ q.T
    spread = np.linalg.pinv(A + np.eye(len(A)) * 1e-9)[n9:, n9:] * (.05 * big) ** 2
    sure = np.sqrt(np.maximum(np.diag(keep @ spread @ keep), 0).reshape(-1, 3).sum(1))
    over, turn = laid_over(P, model, not known)
    for s in shots:                                               # the cameras come along, so that the photos stay as they are
        s.cam.place, s.cam.axes = over(s.cam.place), s.cam.axes @ turn
    return names, model, over(P), sure, bool(known)


def tell(shots, where, sizes, loose):
    """--measure, in words. Gives back the real places."""
    names, model, P, sure, known = measure(shots, where, sizes, loose)
    real = dict(zip(names, P))
    print(f'\nMEASURED from {len(shots)} photos together')
    fits = [s.report(np.array([real[n] for n in s.names]), alone=False, table=False) for s in shots]
    big = np.ptp(model, axis=0).max()
    if max(fits) > .015 * big * 1000:
        print('LOOK the photos do not agree with each other. Did the thing change its shape in between, or is a mark not the same place in all of them?')
    spare = 2 * sum(len(s.names) for s in shots) - 7 * len(shots) - 3 * len(names) + (6 if known else 7)
    if spare < 4 * len(shots):
        print(f'LOOK there are only {max(spare, 0)} numbers more than it takes, so this is little better than a guess, whatever "sure to" says, and a wrong mark cannot be noticed. Mark more places that are seen in several photos')
    if not known:
        print('LOOK no length of the real thing is known, so this gives its proportions, at the size the model has now. Ask for one length')
    if sizes:
        print('SIZES in cm                             model      real thing')
        for s in sizes:
            now, then = s.of(where) * 100, s.of(real) * 100
            print(f'    {s.name:32s}{now:9.2f}{then:12.2f}   ' + ('known' if s.known else f'{then - now:+.2f}'))
    print('PLACES in mm, how far the model has to move     x      y      z     in all  sure to   photos')
    for i in np.argsort(-np.linalg.norm(P - model, axis=1)):
        x, y, z = (P - model)[i] * 1000
        seen = sum(names[i] in s.names for s in shots)
        print(f'    {names[i]:36s}{x:+12.1f}{y:+7.1f}{z:+7.1f}{np.linalg.norm((x, y, z)):9.1f}{sure[i] * 1000:9.1f}{seen:8d}' + ('   once only: its depth is a guess' if seen == 1 else ''))
    return real


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('match')
    parser.add_argument('photos', nargs='*', help='names from match.json; none means all')
    parser.add_argument('--measure', action='store_true', help='solve all photos together and say where the real places are')
    parser.add_argument('--loose', type=float, default=.05, help='how far the model may be off, as a share of its size')
    a = C.options(parser)
    match, cameras, path = C.read_match(a.match)
    names, shots, where = C.chosen(match, a.photos), [], None
    poses = {n: (match['photos'][n].get('action', match.get('action')), match['photos'][n].get('frame', match.get('frame'))) for n in names}
    if a.measure and (len(names) < 2 or len(set(poses.values())) > 1):
        C.stop('--measure takes two or more photos, and the model in the same pose for all of them')
    for n in names:
        C.pose(*poses[n])
        where = C.places(match)
        shots.append(Shot(n, match['photos'][n], where).solve())
        shots[-1].report(shots[-1].P, table=not a.measure)
    if a.measure:
        used = {n for s in shots for n in s.names}
        sizes = [Size(n, e) for n, e in match.get('sizes', {}).items() if e[0] in used and e[1] in used]
        cameras['real'] = {n: p.round(6).tolist() for n, p in tell(shots, where, sizes, a.loose).items()}
    cameras.setdefault('photos', {}).update({s.name: s.cam.notes() for s in shots})
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(cameras, f, indent=1)
    print('CAMERAS', path)


if __name__ == '__main__':
    main()

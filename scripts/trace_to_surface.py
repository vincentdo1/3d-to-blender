"""Throws outlines that were traced in photos back onto the model: the edge of a patch, a label, a marking.

    blender --background thing.blend --python trace_to_surface.py -- match.json

It needs the cameras (solve_camera.py) and, for a photo in match.json,
    "outlines": {"patch": [[812, 403], [840, 398], ...]}           (closed; {"open": true, "points": [...]} for a line)

An outline traced in several photos is averaged, and how far the photos lie apart says how much to trust it. outlines.json
beside match.json then holds, for each: a flat drawing board on the surface ("origin", "right", "up", in the world) and
the outline on it ("points", in metres). In the build script a place P lies at ((P - origin) @ right, (P - origin) @ up)
on that board, and inside() from assets/build_template.py says how far inside the outline that is."""
import argparse
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from mathutils import Vector
import common as C


def evenly(p, n, closed):
    """The same line with n places at even distances."""
    q = np.concatenate([p, p[:1]]) if closed else p
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    at = np.linspace(0, along[-1], n + 1)[:-1] if closed else np.linspace(0, along[-1], n)
    return np.stack([np.interp(at, along, q[:, k]) for k in range(q.shape[1])], 1)


def lined_up(a, b, closed):
    """b, begun where it lies closest to a and run the same way round."""
    turns = [np.roll(c, -s, 0) for c in (b, b[::-1]) for s in range(len(b))] if closed else [b, b[::-1]]
    return min(turns, key=lambda c: ((c - a) ** 2).sum())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('match')
    parser.add_argument('--places', type=int, default=64, help='how many places each outline gets')
    a = C.options(parser)
    match, cameras, path = C.read_match(a.match)
    found = {}
    for n, photo in match['photos'].items():
        if not photo.get('outlines'):
            continue
        if n not in cameras.get('photos', {}):
            C.stop(f'no camera for {n} in {path}: run solve_camera.py first')
        C.pose(photo.get('action', match.get('action')), photo.get('frame', match.get('frame')))
        skin, cam = C.surface(match.get('objects')), C.Camera.from_notes(cameras['photos'][n])
        for name, line in photo['outlines'].items():
            closed = not (isinstance(line, dict) and line.get('open'))
            pixels = np.array(line['points'] if isinstance(line, dict) else line, float)
            hits = [skin.ray_cast(Vector(cam.place), Vector(d)) for d in cam.rays(pixels)]
            on = [(np.array(h[0]), np.array(h[1]) * (-1 if np.dot(h[1], d) > 0 else 1)) for h, d in zip(hits, cam.rays(pixels)) if h[0]]
            if len(on) < len(pixels):
                print(f'LOOK {name} in {n}: {len(pixels) - len(on)} of {len(pixels)} places miss the model')
            if len(on) < 3:
                continue
            found.setdefault(name, []).append((n, closed, np.array([p for p, _ in on]), np.mean([m for _, m in on], 0)))
    if not found:
        C.stop('no photo in match.json has "outlines" that hit the model')
    out = {}
    for name, seen in found.items():
        closed = seen[0][1]
        normal = np.mean([m for *_, m in seen], 0)
        normal /= np.linalg.norm(normal)
        origin = np.mean([p.mean(0) for _, _, p, _ in seen], 0)
        right = np.cross([0, 0, 1.], normal) if abs(normal[2]) < .95 else np.array([1., 0, 0])
        right -= normal * (right @ normal)
        right /= np.linalg.norm(right)
        up = np.cross(normal, right)
        lines = [evenly(np.stack([(p - origin) @ right, (p - origin) @ up], 1), a.places, closed) for _, _, p, _ in seen]
        lines = [lines[0]] + [lined_up(lines[0], b, closed) for b in lines[1:]]
        mean = np.mean(lines, 0)
        apart = np.max([np.linalg.norm(b - mean, axis=1) for b in lines], 0) * 1000
        size = np.ptp(mean, axis=0) * 100
        print(f'OUTLINE {name}: {size[0]:.2f} x {size[1]:.2f} cm, from {", ".join(s[0] for s in seen)}' + (f'; the photos lie {np.median(apart):.1f} mm from the mean, {apart.max():.1f} at most' if len(seen) > 1 else '; one photo only, so nothing says how good it is'))
        out[name] = {'closed': closed, 'origin': origin.round(6).tolist(), 'right': right.round(6).tolist(), 'up': up.round(6).tolist(), 'normal': normal.round(6).tolist(), 'points': mean.round(6).tolist(), 'apart_mm': round(float(apart.max()), 2)}
    to = os.path.join(os.path.dirname(os.path.abspath(a.match)), 'outlines.json')
    with open(to, 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=1)
    print('OUTLINES', to)


if __name__ == '__main__':
    main()

"""Draws the model from where each photo was taken and puts the two side by side, the same part at the same size.

    blender --background thing.blend --python compare_photos.py -- match.json front left --size 480 --samples 48

Each row is one photo: the photo, the model, and the photo with the model's outline in red (that one needs "objects" in
match.json, so that it is known what belongs to the thing). Green crosses are the marks in the photo; on the model a red
line leads from there to where the model has that place. Yellow lines are "outlines" traced in the photo.

"crop" in match.json chooses the part. --at x0,y0,x1,y1 looks closer, for one photo.
The photos may show somebody's home, so the sheet goes to the temporary folder and not into the project."""
import argparse
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import common as C

GREEN, RED, YELLOW = (.1, 1, .2), (1, .12, .1), (1, .9, 0)


def part_of(photo, size, asked):
    """The box to look at: asked for, noted, or round the marks with some room."""
    if asked:
        return [float(v) for v in asked.split(',')]
    if 'crop' in photo:
        return photo['crop']
    p = np.array(list(photo['points'].values()), float)
    middle, half = (p.min(0) + p.max(0)) / 2, .65 * (p.max(0) - p.min(0)).max()
    half = min(half, max(size) / 2)
    return [middle[0] - half, middle[1] - half, middle[0] + half, middle[1] + half]


def outline(alpha):
    """The edge of what was drawn, two pixels wide."""
    m = alpha > .5
    inner = m.copy()
    for _ in range(2):
        e = np.pad(inner, 1, constant_values=True)
        inner = e[1:-1, 1:-1] & e[:-2, 1:-1] & e[2:, 1:-1] & e[1:-1, :-2] & e[1:-1, 2:]
    return m & ~inner


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('match')
    parser.add_argument('photos', nargs='*', help='names from match.json; none means all')
    parser.add_argument('--at', help='x0,y0,x1,y1: the part of the photo to look at')
    parser.add_argument('--size', type=int, default=480, help='how wide each picture is drawn, in pixels')
    parser.add_argument('--samples', type=int, default=48)
    parser.add_argument('--cpu', action='store_true', help='leave the graphics card alone')
    parser.add_argument('--plain', action='store_true', help='no crosses and lines: this is the sheet to show to people')
    parser.add_argument('--out', default=os.path.join(C.OUT, 'compare.png'))
    a = C.options(parser)
    match, cameras, path = C.read_match(a.match)
    names = C.chosen(match, a.photos)
    lost = [n for n in names if n not in cameras.get('photos', {})]
    if lost:
        C.stop(f'no camera for {", ".join(lost)} in {path}: run solve_camera.py first')
    if a.at and len(names) != 1:
        C.stop('--at looks at one photo: name it')
    C.graphics_card(a.cpu)
    ours = C.objects(match['objects']) if match.get('objects') else None
    if not ours:
        print('LOOK no "objects" in match.json, so the outline is left out')
    marks = np.array(list(C.places(match).values()))
    C.light_up(marks.mean(0), np.ptp(marks, axis=0).max())
    cells = []
    for n in names:
        photo = match['photos'][n]
        C.pose(photo.get('action', match.get('action')), photo.get('frame', match.get('frame')))
        cam, real = C.Camera.from_notes(cameras['photos'][n]), C.load_picture(photo['path'])
        box = part_of(photo, cam.size, a.at)
        k = a.size / (box[2] - box[0])
        cam.put(box, a.size)
        scratch = os.path.join(C.OUT, 'one.png')
        mine = C.render(scratch, a.samples)
        real = C.resize(C.cut(real, box), mine.shape[1], mine.shape[0])
        row = [real.copy(), mine]
        if ours:
            edge = outline(C.render(scratch, 8, ours)[..., 3])
            over = real.copy()
            over[edge, :3] = RED
            row.append(over)
        if not a.plain:
            to = lambda p: (np.asarray(p, float) - box[:2]) * k
            where = C.places(match)
            for line in photo.get('outlines', {}).values():
                for cell in row[:2]:
                    C.draw(cell, to(line['points'] if isinstance(line, dict) else line), YELLOW, not (isinstance(line, dict) and line.get('open')))
            for m, p in photo['points'].items():
                x, y = to(p)
                C.cross(row[0], x, y, GREEN)
                C.cross(row[1], x, y, GREEN)
                if m in where:
                    q = to(cam.see(where[m][None])[0][0])
                    C.draw(row[1], [(x, y), q], RED, wide=2)
            C.write(row[0], n, 4, 4)
        cells += [np.pad(c, ((0, 4), (0, 4), (0, 0))) for c in row]
        print('COMPARED', n, 'part', [round(v) for v in box], flush=True)
    os.remove(scratch)
    C.save_picture(C.sheet(cells, 3 if ours else 2), a.out)


if __name__ == '__main__':
    main()

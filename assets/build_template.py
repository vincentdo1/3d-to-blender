"""Builds radio.blend. The .blend is only what comes out: everything about the thing is decided in this file.

    blender --background --factory-startup --python-exit-code 1 --python build_template.py

Metres. x runs to the right as you see it from the front, y away from you, z up: the front looks along -y.
"Left" and "right" in names are as seen from the front.

This is a small radio, to start from. Copy it into the project as build_<thing>.py, keep parts 2, 5 and 6, and replace
what is in 1, 3 and 4."""
import json
import math
import os
import time

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'radio.blend')
OUTLINES = os.path.join(HERE, 'outlines.json')                    # from trace_to_surface.py, if there is one
START = time.time()

# ---- 1. What was measured --------------------------------------------------------------------------------------------
# Every number gets a note that says where it comes from. A guess is called a guess: it is the first thing to check.
SIZE = dict(
    wide=.240, high=.150, deep=.070, edge=.010,                   # the box and how round its edges are: guess
    dial=(-.055, .100, .090, .036),                               # the dial: middle x and z, wide, high: guess
    knob_x=.075, knob_z=(.105, .055), knob=.015, knob_out=.014,   # two knobs, one above the other: guess
    grille=(-.050, .046, .034),                                   # the loudspeaker: middle x and z, radius: guess
    handle_wide=.150, handle_high=.040, handle=.005,              # the handle on top: guess
)
COLOUR = dict(box=(.050, .165, .150), dial=(.72, .66, .50), dark=(.018, .016, .015), knob=(.60, .52, .38), worn=(.46, .38, .27))


# ---- 2. Tools --------------------------------------------------------------------------------------------------------
def say(*what):
    print(f'[{time.time() - START:5.1f} s]', *what, flush=True)


def lerp(a, b, t):
    return np.asarray(a) + (np.asarray(b) - np.asarray(a)) * t


def smooth(a, b, x):
    """0 up to a, 1 from b on, and a soft passage between: change shapes and colours with this and never with a hard box,
    or the edge of the change will show."""
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def inside(x, y, outline):
    """How far places lie inside an outline, below 0 outside of it. smooth(-s, s, inside(...)) paints it with a soft edge."""
    p = np.asarray(outline, float)
    far, odd = np.full(np.shape(x), np.inf), np.zeros(np.shape(x), bool)
    for (ax, ay), (bx, by) in zip(p, np.roll(p, -1, 0)):
        t = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / max((bx - ax) ** 2 + (by - ay) ** 2, 1e-18), 0, 1)
        far = np.minimum(far, np.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay)))
        if by != ay:
            odd ^= ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / (by - ay) + ax)
    return np.where(odd, far, -far)


def solid(name, points, faces, look, sharp=35):
    """An object out of points and faces. Edges steeper than sharp degrees stay sharp."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(p) for p in points], [], [tuple(int(i) for i in f) for f in faces])
    me.materials.append(look)
    me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool))
    if hasattr(me, 'set_sharp_from_angle'):
        me.set_sharp_from_angle(angle=math.radians(sharp))
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def round_box(size, edge, cell=.0015):
    """A box with round edges out of small even squares, so that it can be painted."""
    size = np.asarray(size, float)
    half, points, faces = size / 2, [], []
    for axis in range(3):
        a, b = (axis + 1) % 3, (axis + 2) % 3
        n, m = (max(2, int(round(size[k] / cell))) for k in (a, b))
        for side in (-1, 1):
            u, v = np.meshgrid(np.linspace(-half[a], half[a], n + 1), np.linspace(-half[b], half[b], m + 1), indexing='ij')
            p = np.zeros((n + 1, m + 1, 3))
            p[..., a], p[..., b], p[..., axis] = u, v, side * half[axis]
            core = np.clip(p, edge - half, half - edge)
            out = p - core
            p = core + out / np.linalg.norm(out, axis=-1, keepdims=True) * edge
            i = np.arange((n + 1) * (m + 1)).reshape(n + 1, m + 1) + sum(len(q) for q in points)
            q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
            faces.append(q if side > 0 else q[:, ::-1])
            points.append(p.reshape(-1, 3))
    points, faces = np.concatenate(points), np.concatenate(faces)
    _, first, same = np.unique(points.round(7), axis=0, return_index=True, return_inverse=True)      # join the six sides
    return points[first], same.ravel()[faces]


def lathe(profile, n=64):
    """A shape turned round the z axis, from (radius, height) pairs, beginning and ending in the middle."""
    rings, points, faces = [], [], []
    for r, z in profile:
        k = 1 if r < 1e-9 else n
        rings.append([len(points) + i % k for i in range(n)])
        points += [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z) for i in range(k)]
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            f = list(dict.fromkeys((a[i], a[i - 1], b[i - 1], b[i])))
            if len(f) > 2:
                faces.append(f)
    return np.array(points), faces


def tube(path, radius, n=16):
    """A round rod along a path."""
    path = np.asarray(path, float)
    ahead = np.gradient(path, axis=0)
    ahead /= np.linalg.norm(ahead, axis=1)[:, None]
    up = np.cross(ahead[0], (0, 1, 0) if abs(ahead[0][1]) < .9 else (1, 0, 0))
    points, faces = [], []
    for p, d in zip(path, ahead):
        side = np.cross(up, d)
        side /= np.linalg.norm(side)
        up = np.cross(d, side)
        points += [p + radius * (side * math.cos(2 * math.pi * k / n) + up * math.sin(2 * math.pi * k / n)) for k in range(n)]
    for i in range(len(path) - 1):
        faces += [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for k in range(n)]
    return np.array(points), faces


def look(name, colour=(.8, .8, .8), rough=.5, metal=0., painted=None):
    """A material. painted: the name of the colours stored on the points, used in place of one colour."""
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True                                        # Blender 4 needs to be asked, 5 does it by itself
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*colour, 1)
    b.inputs['Roughness'].default_value, b.inputs['Metallic'].default_value = rough, metal
    if painted:
        a = m.node_tree.nodes.new('ShaderNodeAttribute')
        a.attribute_name = painted
        m.node_tree.links.new(a.outputs['Color'], b.inputs['Base Color'])
    return m


def give(o, name, colours):
    """Stores one colour for every point of an object."""
    a = o.data.attributes.new(name, 'FLOAT_COLOR', 'POINT')
    a.data.foreach_set('color', np.column_stack([colours, np.ones(len(colours))]).astype(np.float32).ravel())


def mark(name, place):
    """Marks a place that can be found again in photos. solve_camera.py and compare_photos.py look for these."""
    e = bpy.data.objects.new(f'Mark {name}', None)
    e.location, e.empty_display_size = [float(v) for v in place], .004
    marks = bpy.data.collections.get('Marks') or bpy.data.collections.new('Marks')
    if marks.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(marks)
    marks.objects.link(e)


# ---- 3. The shape ----------------------------------------------------------------------------------------------------
def shape():
    s = SIZE
    front, r = -s['deep'] / 2, s['edge']
    p, f = round_box((s['wide'], s['deep'], s['high']), r)
    box = solid('Box', p + (0, 0, s['high'] / 2), f, look('Box', painted='colour', rough=.35))
    c = r * (1 - 1 / math.sqrt(3))                                # the outermost place of a round corner
    for up, z in (('bottom', c), ('top', s['high'] - c)):
        for side, x in (('left', -1), ('right', 1)):
            mark(f'box {up} {side}', (x * (s['wide'] / 2 - c), front + c, z))
            if up == 'top':
                mark(f'back {up} {side}', (x * (s['wide'] / 2 - c), -front - c, z))

    x, z, w, h = s['dial']
    p, f = round_box((w, .006, h), .0015)
    solid('Dial', p + (x, front - .001, z), f, look('Dial', COLOUR['dial'], .25))
    p, f = round_box((.0015, .001, h * .8), .0004, .0005)
    solid('Needle', p + (x + w * .18, front - .0043, z), f, look('Needle', (.5, .03, .02), .4))
    for up, k in (('bottom', -1), ('top', 1)):
        for side, i in (('left', -1), ('right', 1)):
            mark(f'dial {up} {side}', (x + i * w / 2, front - .003, z + k * h / 2))

    x, z, r = s['grille']
    p, f = lathe([(0, .0005)] + [(r * t, .0005 + .0012 * abs(math.sin(t * 9 * math.pi))) for t in np.linspace(.04, 1, 100)] + [(r, -.001), (0, -.001)])
    solid('Grille', p @ np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]) + (x, front, z), f, look('Grille', COLOUR['dark'], .7))
    mark('grille', (x, front - .0005, z))

    r, out = s['knob'], s['knob_out']
    for name, z in zip(('upper knob', 'lower knob'), s['knob_z']):
        p, f = lathe([(0, out), (r * .84, out), (r * .92, out - .0012), (r, out - .004), (r * 1.04, 0), (0, 0)])
        solid(name.capitalize(), p @ np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]) + (s['knob_x'], front, z), f, look(name, COLOUR['knob'], .3))
        mark(name, (s['knob_x'], front - out, z))

    w, h, top = s['handle_wide'] / 2, s['handle_high'], s['high']
    t = np.linspace(0, math.pi, 60)
    path = np.stack([-w * np.sign(np.cos(t)) * np.abs(np.cos(t)) ** .35, 0 * t, top - .003 + (h + .003) * np.sin(t) ** .35], 1)
    p, f = tube(path, s['handle'])
    solid('Handle', p, f, look('Handle', COLOUR['dark'], .4))
    mark('handle left', (-w, 0, top))
    mark('handle right', (w, 0, top))
    return box


# ---- 4. The colours, on the finished shape ---------------------------------------------------------------------------
def paint(box, outlines=None):
    """Comes after the shape: what is painted first gets stretched along when the shape changes."""
    if outlines is None and os.path.exists(OUTLINES):
        with open(OUTLINES, encoding='utf-8-sig') as f:
            outlines = json.load(f)
    p = np.empty(len(box.data.vertices) * 3, np.float32)
    box.data.vertices.foreach_get('co', p)
    p = p.reshape(-1, 3).astype(float)
    colours = np.tile(COLOUR['box'], (len(p), 1))
    if outlines and 'worn patch' in outlines:
        o = outlines['worn patch']
        d = p - o['origin']
        there = np.abs(d @ np.array(o['normal'])) < .015          # only on this side of the box
        colours = lerp(colours, COLOUR['worn'], (smooth(-.0008, .0008, inside(d @ np.array(o['right']), d @ np.array(o['up']), o['points'])) * there)[:, None])
    give(box, 'colour', colours)


# ---- 5. Light, floor and camera --------------------------------------------------------------------------------------
def toward(yaw, height, far, middle):
    """A place that lies so far from the middle in that direction, and the turn to look at it: 0 is from the front."""
    a, b = math.radians(yaw), math.radians(height)
    back = np.array([math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)])
    return np.asarray(middle) + back * far, (math.pi / 2 - b, 0, a)


def room(big, middle):
    """big: how large the thing is; light, floor and camera go by that."""
    sc = bpy.context.scene
    solid('Floor', [(-9 * big, -9 * big, 0), (9 * big, -9 * big, 0), (9 * big, 9 * big, 0), (-9 * big, 9 * big, 0)], [(0, 1, 2, 3)], look('Floor', (.42, .33, .25), .6))
    for name, yaw, height, far, wide, watts in (('Window', -45, 48, 4, 2.2, 190), ('Fill', 60, 25, 4, 3, 45), ('Behind', 170, 40, 4, 2, 60)):
        d = bpy.data.lights.new(name, 'AREA')
        d.size, d.energy = wide * big, watts * big ** 2
        o = bpy.data.objects.new(name, d)
        o.location, o.rotation_euler = toward(yaw, height, far * big, middle)
        sc.collection.objects.link(o)
    sc.world = bpy.data.worlds.new('Room')
    if sc.world.node_tree is None:
        sc.world.use_nodes = True
    next(n for n in sc.world.node_tree.nodes if n.type == 'BACKGROUND').inputs['Color'].default_value = (.5, .52, .55, 1)
    o = bpy.data.objects.new('Camera', bpy.data.cameras.new('Camera'))
    o.data.lens = 50
    o.location, o.rotation_euler = toward(-28, 16, 2.6 * big, middle)
    sc.collection.objects.link(o)
    sc.camera = o


# ---- 6. All of it ----------------------------------------------------------------------------------------------------
def build(outlines=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system, sc.render.engine = 'METRIC', 'CYCLES'
    sc.cycles.samples, sc.cycles.use_denoising = 128, True
    box = shape()
    say('shape')
    paint(box, outlines)
    say('colours')
    room(max(SIZE['wide'], SIZE['high']), (0, 0, SIZE['high'] / 2))


if __name__ == '__main__':
    build()
    bpy.context.preferences.filepaths.save_version = 0            # no .blend1 beside it
    bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
    say('saved', OUT, round(os.path.getsize(OUT) / 1e6, 1), 'MB')

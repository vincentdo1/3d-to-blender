"""What the scripts of this skill share. Everything runs in Blender's own Python, so nothing has to be installed.

Places on the model are in metres in Blender's world (z is up). Places in a photo are in pixels from its top left
corner, in the photo at full size and the right way up."""
import json
import math
import os
import re
import struct
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Matrix
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

OUT = os.path.join(tempfile.gettempdir(), '3d-to-blender')        # pictures go here unless told otherwise
DIAGONAL = 43.27                                                  # of a 35 mm negative, in mm: phones give their lens in these terms


# ---- The command line and the notes -----------------------------------------------------------------------------------
def options(parser):
    """What stands after the -- in `blender --background file.blend --python script.py -- ...`"""
    given = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    for i in range(len(given) - 1, 0, -1):                        # "--at -0.1,0,0" would be taken for an option called -0.1,0,0
        if re.match(r'-[\d.]', given[i]) and given[i - 1].startswith('--') and '=' not in given[i - 1]:
            given[i - 1:i + 1] = [f'{given[i - 1]}={given[i]}']
    return parser.parse_args(given)


def stop(why):
    sys.exit(f'STOPPED: {why}')


def read_match(path):
    """match.json, which says what was marked in which photo, and the cameras.json beside it, if there is one."""
    if not os.path.exists(path):
        stop(f'there is no {path}')
    folder = os.path.dirname(os.path.abspath(path))
    with open(path, encoding='utf-8-sig') as f:                   # -sig: Windows PowerShell puts a mark at the start
        match = json.load(f)
    for photo in match['photos'].values():
        photo['path'] = os.path.join(folder, photo['file'])       # a full path stays as it is
        if not os.path.exists(photo['path']):
            stop(f'there is no photo {photo["path"]}')
    solved = os.path.join(folder, 'cameras.json')
    cameras = {}
    if os.path.exists(solved):
        with open(solved, encoding='utf-8-sig') as f:
            cameras = json.load(f)
    return match, cameras, solved


def chosen(match, names):
    """The photos asked for by name, or all of them."""
    wrong = [n for n in names if n not in match['photos']]
    if wrong:
        stop(f'no photo called {", ".join(wrong)}; there are {", ".join(match["photos"])}')
    return names or list(match['photos'])


# ---- Pictures --------------------------------------------------------------------------------------------------------
def exif_tags(t):
    order = '<' if t[:2] == b'II' else '>'

    def table(at):
        tags = {}
        for k in range(struct.unpack(order + 'H', t[at:at + 2])[0]):
            tag, kind, _, value = struct.unpack(order + 'HHI4s', t[at + 2 + 12 * k:at + 14 + 12 * k])
            if kind == 3:
                tags[tag] = struct.unpack(order + 'H', value[:2])[0]
            elif kind == 4:
                tags[tag] = struct.unpack(order + 'I', value)[0]
        return tags

    first = table(struct.unpack(order + 'I', t[4:8])[0])
    return first, table(first[0x8769]) if 0x8769 in first else {}


def photo_facts(path):
    """What a JPEG says about itself: which way up it is (1 to 8) and its lens in 35 mm terms, or None."""
    with open(path, 'rb') as f:
        data = f.read()
    at = 2
    while data[:2] == b'\xff\xd8' and at + 4 <= len(data) and data[at] == 0xFF and data[at + 1] not in (0xDA, 0xD9):
        size = struct.unpack('>H', data[at + 2:at + 4])[0]
        body = data[at + 4:at + 2 + size]
        if data[at + 1] == 0xE1 and body[:6] == b'Exif\0\0':
            try:
                first, more = exif_tags(body[6:])
            except (struct.error, IndexError):
                break
            turn = first.get(0x0112, 1)
            return turn if 1 <= turn <= 8 else 1, more.get(0xA405) or None
        at += 2 + size
    return 1, None


def upright(p, turn):
    """A phone often stores a photo lying on its side and notes which way up it belongs."""
    if turn >= 5:
        p = p.transpose(1, 0, 2)
    if turn in (2, 3, 6, 7):
        p = p[:, ::-1]
    if turn in (3, 4, 7, 8):
        p = p[::-1]
    return p


def load_picture(path, turn=None):
    """A picture as height x width x 4 numbers from 0 to 1, top row first, the right way up."""
    try:
        image = bpy.data.images.load(os.path.abspath(path))
        w, h = image.size
    except RuntimeError as why:
        stop(f'Blender cannot open {path}: {why}')
    if not w:
        stop(f'Blender cannot read {path}. HEIC from an iPhone is one such kind: ask for a JPG or PNG')
    p = np.empty(w * h * 4, np.float32)
    image.pixels.foreach_get(p)
    bpy.data.images.remove(image)
    return upright(p.reshape(h, w, 4)[::-1], photo_facts(path)[0] if turn is None else turn)


def save_picture(p, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    h, w = p.shape[:2]
    q = np.ones((h, w, 4), np.float32)
    q[..., :3] = p[::-1, :, :3]
    image = bpy.data.images.new('sheet', w, h)
    image.pixels.foreach_set(q.ravel())
    image.filepath_raw, image.file_format = os.path.abspath(path), 'JPEG' if path.lower().endswith(('.jpg', '.jpeg')) else 'PNG'
    image.save()
    bpy.data.images.remove(image)
    print('PICTURE', os.path.abspath(path), f'{w} x {h}', flush=True)


def resize(p, w, h):
    """Smaller by averaging, larger by blending neighbours."""
    for axis, n in ((0, h), (1, w)):
        p = np.moveaxis(p, axis, 0)
        m = len(p)
        if n < m:
            total = np.concatenate([np.zeros_like(p[:1], np.float64), np.cumsum(p, 0, np.float64)])
            edge = np.linspace(0, m, n + 1)
            low = np.minimum(edge.astype(int), m - 1)
            part = (edge - low).reshape(-1, *[1] * (p.ndim - 1))
            p = np.diff(total[low] * (1 - part) + total[low + 1] * part, axis=0) * n / m
        elif n > m:
            at = np.clip((np.arange(n) + .5) * m / n - .5, 0, m - 1)
            low = np.minimum(at.astype(int), max(m - 2, 0))
            part = (at - low).reshape(-1, *[1] * (p.ndim - 1))
            p = p[low] * (1 - part) + p[np.minimum(low + 1, m - 1)] * part
        p = np.moveaxis(p, 0, axis)
    return p.astype(np.float32)


def cut(p, box):
    """The part of a picture inside x0, y0, x1, y1; black where the box reaches past the edge."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    out = np.zeros((y1 - y0, x1 - x0, 4), np.float32)
    a, b, c, d = max(x0, 0), max(y0, 0), min(x1, p.shape[1]), min(y1, p.shape[0])
    if c > a and d > b:
        out[b - y0:d - y0, a - x0:c - x0] = p[b:d, a:c]
    return out


# Letters 3 wide and 5 high, row by row: enough to put names and numbers on a sheet.
LETTERS = dict(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.:/+', '''
010101111101101 110101110101110 011100100100011 110101101101110 111100110100111 111100110100100 011100101101011
101101111101101 111010010010111 001001001101010 101101110101101 100100100100111 101111111101101 110101101101101
010101101101010 110101110100100 010101101011001 110101110101101 011100010001110 111010010010010 101101101101111
101101101101010 101101111111101 101101010101101 101101010010010 111001010100111 111101101101111 010110010010111
111001111100111 111001111001111 101101111001001 111100111001111 111100111101111 111001001001001 111101111101111
111101111001111 000000111000000 000000000000010 000010000010000 001001010100100 000010111010000'''.split()))


def write(p, text, x, y, size=3, colour=(1, 1, 0)):
    """Puts a word into a picture, on a dark ground so that it can be read anywhere."""
    x, y = int(x), int(y)
    for c in str(text).upper():
        g = np.array([int(v) for v in LETTERS.get(c, '0' * 15)], bool).reshape(5, 3)
        g = np.pad(g, ((1, 1), (0, 1))).repeat(size, 0).repeat(size, 1)
        h, w = g.shape
        if y < 0 or x < 0 or y + h > p.shape[0] or x + w > p.shape[1]:
            return
        ground = p[y:y + h, x:x + w, :3]
        ground[...] = np.where(g[..., None], colour, ground * .3)
        x += w


def draw(p, points, colour, closed=False, wide=1):
    """A line through places given as x, y in the pixels of this picture."""
    points = [np.asarray(q, float) for q in points]
    for a, b in zip(points, points[1:] + points[:1] if closed else points[1:]):
        if not (np.isfinite(a).all() and np.isfinite(b).all()) or np.abs(np.concatenate([a, b])).max() > 1e5:
            continue
        for x, y in a + (b - a) * np.linspace(0, 1, int(np.abs(b - a).max()) + 2)[:, None]:
            i, j = int(y) - wide // 2, int(x) - wide // 2
            p[max(i, 0):max(i + wide, 0), max(j, 0):max(j + wide, 0), :3] = colour


def cross(p, x, y, colour, size=7, wide=1):
    draw(p, [(x - size, y), (x + size, y)], colour, wide=wide)
    draw(p, [(x, y - size), (x, y + size)], colour, wide=wide)


def sheet(cells, columns):
    """Puts pictures side by side, in rows."""
    h, w = max(c.shape[0] for c in cells), max(c.shape[1] for c in cells)
    page = np.zeros((h * math.ceil(len(cells) / columns), w * min(columns, len(cells)), 4), np.float32)
    for k, c in enumerate(cells):
        y, x = k // columns * h, k % columns * w
        page[y:y + c.shape[0], x:x + c.shape[1]] = c
    return page


# ---- The camera ------------------------------------------------------------------------------------------------------
def looking(yaw, height):
    """The axes (right, up, backwards) of a level camera that looks at the thing from there, in degrees.
    0 is from the front, where Blender's front view stands; 90 is from the side that lies to the right in that view."""
    a, b = math.radians(yaw), math.radians(height)
    back = np.array([math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)])
    right = np.array([math.cos(a), math.sin(a), 0.])
    return np.array([right, np.cross(back, right), back])


class Camera:
    """A camera without distortion: where it stands, which way it is turned and how long its lens is."""

    def __init__(self, place, axes, lens, centre, size):
        self.place = np.asarray(place, float)                     # metres
        self.axes = np.asarray(axes, float)                       # rows: its right, its up, and backwards
        self.lens = float(lens)                                   # in pixels of the photo
        self.centre = np.asarray(centre, float)                   # the pixel straight ahead of the lens
        self.size = tuple(int(v) for v in size)                   # width and height of the photo

    def see(self, points):
        """Where places in the world appear in the photo, and how far ahead of the camera they lie."""
        p = (np.asarray(points, float) - self.place) @ self.axes.T
        far = -p[:, 2]
        return self.centre + self.lens * p[:, :2] * (1, -1) / np.where(np.abs(far) < 1e-9, 1e-9, far)[:, None], far

    def rays(self, pixels):
        """The directions in which places in the photo lie."""
        d = (np.asarray(pixels, float) - self.centre) * (1, -1) / self.lens
        d = np.column_stack([d, -np.ones(len(d))]) @ self.axes
        return d / np.linalg.norm(d, axis=1)[:, None]

    def stands(self, middle):
        """From where it sees the thing, whose middle is there: yaw and height, and how far it is tipped over, in degrees."""
        d = self.place - middle
        yaw, height = math.degrees(math.atan2(d[0], -d[1])), math.degrees(math.atan2(d[2], math.hypot(d[0], d[1])))
        right, _, back = self.axes
        level = looking(math.degrees(math.atan2(back[0], -back[1])), math.degrees(math.asin(max(-1, min(1, back[2])))))
        return yaw, height, math.degrees(math.atan2(right @ level[1], right @ level[0]))

    def lens_mm(self):
        return self.lens * DIAGONAL / math.hypot(*self.size)

    def notes(self):
        return {'place': self.place.round(6).tolist(), 'axes': self.axes.round(8).tolist(), 'lens': round(self.lens, 3),
                'centre': self.centre.round(3).tolist(), 'size': list(self.size)}

    @classmethod
    def from_notes(cls, n):
        return cls(n['place'], n['axes'], n['lens'], n['centre'], n['size'])

    def put(self, box, width):
        """Makes the scene's camera see exactly this part of the photo, so many pixels wide."""
        x0, y0, x1, y1 = box
        wide, high = x1 - x0, y1 - y0
        sc = bpy.context.scene
        o = bpy.data.objects.get('Photo camera') or bpy.data.objects.new('Photo camera', bpy.data.cameras.new('Photo camera'))
        if o.name not in sc.collection.objects:
            sc.collection.objects.link(o)
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = self.axes.T, self.place
        o.matrix_world = Matrix(m.tolist())
        c = o.data
        c.type, c.sensor_fit, c.sensor_width, c.lens = 'PERSP', 'HORIZONTAL', 36, 36 * self.lens / wide
        c.shift_x, c.shift_y = ((x0 + x1) / 2 - self.centre[0]) / wide, -((y0 + y1) / 2 - self.centre[1]) / wide
        c.dof.use_dof, c.clip_start, c.clip_end = False, .001, 1000
        sc.camera = o
        r = sc.render
        r.resolution_x, r.resolution_y, r.resolution_percentage = width, round(width * high / wide), 100
        r.pixel_aspect_x = r.pixel_aspect_y = 1
        r.use_border = False


# ---- The model -------------------------------------------------------------------------------------------------------
def pose(action, frame):
    """Puts every skeleton into this movement at this frame, or leaves it as it was saved."""
    if action:
        a = bpy.data.actions.get(action) or stop(f'no movement called {action}; there are {", ".join(x.name for x in bpy.data.actions)}')
        for o in bpy.data.objects:
            if o.type == 'ARMATURE':
                (o.animation_data or o.animation_data_create()).action = a
                if getattr(a, 'slots', None):                     # since Blender 4.4 a movement can have several slots
                    o.animation_data.action_slot = a.slots[0]
    if frame is not None:
        bpy.context.scene.frame_set(int(frame))
    bpy.context.view_layer.update()


def in_the_middle(edges, near):
    """For the open edges of a bmesh: which points of other open edges lie in their middle, and how far along (0 to 1).
    There a fine patch touches a coarse one without being joined to it."""
    points = list({v for e in edges for v in e.verts})
    tree, found = KDTree(len(points)), {}
    for i, v in enumerate(points):
        tree.insert(v.co, i)
    tree.balance()
    for e in edges:
        a, b = (v.co.copy() for v in e.verts)
        d = b - a
        if d.length_squared < 1e-18:
            continue
        for co, i, _ in tree.find_range((a + b) / 2, d.length / 2 + near):
            t = (co - a).dot(d) / d.length_squared
            if .001 < t < .999 and (co - a - d * t).length < near:
                found.setdefault(e, []).append((t, points[i]))
    return found


def curves_of(action):
    """All curves of a movement. Since Blender 4.4 they lie in layers, strips and bags."""
    if getattr(action, 'layers', None):
        return [c for layer in action.layers for strip in layer.strips for bag in strip.channelbags for c in bag.fcurves]
    return list(getattr(action, 'fcurves', []))


def bring_in(path, empty=True):
    """Opens a .blend, or brings a model from another program into an empty scene (or, with empty=False, into this one)."""
    kind = os.path.splitext(path)[1].lower()
    if not os.path.exists(path):
        stop(f'there is no {path}')
    if kind == '.blend':
        bpy.ops.wm.open_mainfile(filepath=path)
        return
    if empty:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    ways = {'.glb': (bpy.ops.import_scene, 'gltf'), '.gltf': (bpy.ops.import_scene, 'gltf'), '.fbx': (bpy.ops.import_scene, 'fbx'),
            '.obj': (bpy.ops.wm, 'obj_import'), '.stl': (bpy.ops.wm, 'stl_import'), '.ply': (bpy.ops.wm, 'ply_import')}
    if kind not in ways:
        stop(f'{kind} files are not known here; use {", ".join(ways)} or .blend')
    way, extra = getattr(*ways[kind]), {}
    if 'disable_bone_shape' in way.get_rna_type().properties:     # or every bone gets a ball to show it, which looks like a lost part
        extra['disable_bone_shape'] = True
    way(filepath=path, **extra)


def places(match):
    """The places marked on the model: empties called 'Mark ...', and whatever match.json lists itself."""
    graph = bpy.context.evaluated_depsgraph_get()
    found = {o.name[5:]: np.array(o.evaluated_get(graph).matrix_world.translation) for o in bpy.data.objects if o.name.startswith('Mark ')}
    found.update({n: np.array(p, float) for n, p in match.get('places', {}).items()})
    if not found:
        stop('nothing is marked on the model: add empties called "Mark <name>" in the build script, or "places" in match.json')
    return found


def objects(names):
    """Objects by name. No names: everything that is drawn and is not a mark."""
    if not names:
        return [o for o in bpy.context.scene.objects if o.type in ('MESH', 'CURVES', 'CURVE', 'SURFACE', 'META') and not o.hide_render]
    return [bpy.data.objects.get(n) or stop(f'no object called {n}; there are {", ".join(sorted(o.name for o in bpy.data.objects))}') for n in names]


def surface(names):
    """The skin of these objects as it is now, in the world, to find out what a ray hits."""
    graph = bpy.context.evaluated_depsgraph_get()
    points, faces, n = [], [], 0
    for o in objects(names):
        if o.type != 'MESH':
            continue
        e = o.evaluated_get(graph)
        me = e.to_mesh()
        if hasattr(me, 'calc_loop_triangles'):
            me.calc_loop_triangles()
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get('co', co)
        tri = np.empty(len(me.loop_triangles) * 3, np.int32)
        me.loop_triangles.foreach_get('vertices', tri)
        m = np.array(o.matrix_world)
        points.append(co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3])
        faces.append(tri.reshape(-1, 3) + n)
        n += len(points[-1])
        e.to_mesh_clear()
    if not n:
        stop('there is no mesh to look at')
    return BVHTree.FromPolygons(np.concatenate(points).tolist(), np.concatenate(faces).tolist(), all_triangles=True)


# ---- Drawing the scene -----------------------------------------------------------------------------------------------
def graphics_card(cpu=False):
    """Uses the graphics card for Cycles if there is one. --cpu leaves it alone, for instance while a game runs."""
    sc = bpy.context.scene
    if not cpu:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        for kind in ('OPTIX', 'CUDA', 'HIP', 'METAL', 'ONEAPI'):
            try:
                prefs.compute_device_type = kind
            except TypeError:
                continue                                          # not known on this system
            prefs.get_devices()
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == kind
                sc.cycles.device = 'GPU'
                return kind
    sc.cycles.device = 'CPU'
    return 'CPU'


def light_up(middle, big):
    """Lamps for a scene that has none, as with a model from elsewhere. They are only there for the picture."""
    sc = bpy.context.scene
    if any(o.type == 'LIGHT' and not o.hide_render for o in sc.objects):
        return
    print('LIT by lamps of this script, because the scene has none')
    for yaw, height, wide, watts in ((-45, 45, 2, 190), (60, 20, 3, 60), (170, 40, 2, 70)):
        lamp = bpy.data.lights.new('Own lamp', 'AREA')
        lamp.size, lamp.energy = wide * big, watts * big ** 2
        o, m, axes = bpy.data.objects.new('Own lamp', lamp), np.eye(4), looking(yaw, height)
        m[:3, :3], m[:3, 3] = axes.T, np.asarray(middle) + axes[2] * 4 * big
        o.matrix_world = Matrix(m.tolist())
        sc.collection.objects.link(o)
    sc.world = bpy.data.worlds.new('Own light')
    if sc.world.node_tree is None:
        sc.world.use_nodes = True
    next(n for n in sc.world.node_tree.nodes if n.type == 'BACKGROUND').inputs['Color'].default_value = (.5, .52, .55, 1)


def render(path, samples, only=None):
    """Draws the scene and reads the picture back. only: these objects alone, on nothing, for their outline."""
    sc = bpy.context.scene
    r, before = sc.render, {o: o.hide_render for o in sc.objects}
    kept = r.engine, r.film_transparent, sc.cycles.samples, sc.cycles.use_denoising
    if hasattr(r.image_settings, 'media_type'):                   # since Blender 5.0 films and pictures are told apart here
        r.image_settings.media_type = 'IMAGE'
    r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = 'PNG', 'RGBA', '8'
    if only:
        for o in sc.objects:
            o.hide_render = o not in only
        r.engine, r.film_transparent, sc.cycles.use_denoising = 'CYCLES', True, False
    sc.cycles.samples = samples
    if hasattr(sc.eevee, 'taa_render_samples'):
        sc.eevee.taa_render_samples = samples
    os.makedirs(os.path.dirname(path), exist_ok=True)
    r.filepath, r.use_file_extension = path, True
    bpy.ops.render.render(write_still=True)
    r.engine, r.film_transparent, sc.cycles.samples, sc.cycles.use_denoising = kept
    for o, hidden in before.items():
        o.hide_render = hidden
    return load_picture(path, 1)

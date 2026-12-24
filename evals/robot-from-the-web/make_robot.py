"""Makes files/robot.glb for this test: a small robot as it might come from a web page, with the faults that such files
really have. What they are is written in truth.json, which only the person who checks the result may read.

    blender --background --factory-startup --python make_robot.py"""
import json
import math
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 30                                                # fault 1: written down at 30 frames a second, and Blender's own speed is 24
arm = bpy.data.objects.new('Robot', bpy.data.armatures.new('Robot'))
sc.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
BONES = {'hips': ((0, 0, .10), (0, 0, .16), None), 'chest': ((0, 0, .16), (0, 0, .24), 'hips'), 'head': ((0, 0, .25), (0, 0, .32), 'chest')}
for s, k in (('L', 1), ('R', -1)):
    BONES.update({'arm' + s: ((.055 * k, 0, .225), (.095 * k, 0, .17), 'chest'), 'hand' + s: ((.095 * k, 0, .17), (.10 * k, -.02, .12), 'arm' + s), 'leg' + s: ((.025 * k, 0, .10), (.025 * k, 0, .02), 'hips'), 'foot' + s: ((.025 * k, 0, .02), (.025 * k, -.04, .01), 'leg' + s)})
for n, (a, b, parent) in BONES.items():
    e = arm.data.edit_bones.new(n)
    e.head, e.tail = a, b
    e.parent = arm.data.edit_bones[parent] if parent else None
bpy.ops.object.mode_set(mode='OBJECT')

bm = bmesh.new()
weights = {}


def part(make, bone):
    before = set(bm.verts)
    make()
    for v in set(bm.verts) - before:
        weights[v] = bone


def belly():
    """The body, whose front is a finer patch that only touches the coarse rest (fault 2)."""
    n, m = 24, 16
    ring = lambda i, z: (math.sin(2 * math.pi * i / n), -math.cos(2 * math.pi * i / n), z)
    size = lambda t: .050 + .012 * math.sin(math.pi * t)
    P = [[bm.verts.new((ring(i, 0)[0] * size(j / m), ring(i, 0)[1] * size(j / m) * .8, .10 + .13 * j / m)) for i in range(n)] for j in range(m + 1)]
    hole = lambda i, j: (i < 3 or i >= n - 3) and 4 <= j < 12
    for j in range(m):
        for i in range(n):
            if not hole(i, j):
                bm.faces.new((P[j][i], P[j][(i + 1) % n], P[j + 1][(i + 1) % n], P[j + 1][i]))
    bm.faces.new(P[0][::-1])
    bm.faces.new(P[m])
    k, corner = 4, lambda u, v: np.array(P[v][u % n].co)
    fine = {}
    for a in range(6 * k + 1):
        for b in range(8 * k + 1):
            i, j = min(a // k, 5), min(b // k, 7)
            s, t = a / k - i, b / k - j
            i0, j0 = i - 3, j + 4
            fine[a, b] = bm.verts.new((1 - t) * ((1 - s) * corner(i0, j0) + s * corner(i0 + 1, j0)) + t * ((1 - s) * corner(i0, j0 + 1) + s * corner(i0 + 1, j0 + 1)))
    for a in range(6 * k):
        for b in range(8 * k):
            bm.faces.new((fine[a, b], fine[a + 1, b], fine[a + 1, b + 1], fine[a, b + 1]))


part(belly, 'chest')
part(lambda: bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=.045, matrix=Matrix.Translation((0, 0, .29))), 'head')
for s, k in (('L', 1), ('R', -1)):
    for n, r in (('arm', .012), ('hand', .011), ('leg', .015)):
        a, b = (np.array(p) for p in BONES[n + s][:2])
        turn = Vector(b - a).to_track_quat('Z', 'Y').to_matrix().to_4x4()
        part(lambda: bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=r, radius2=r * .9, depth=np.linalg.norm(b - a) * 1.1, matrix=Matrix.Translation((a + b) / 2) @ turn), n + s)
    part(lambda: bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((.025 * k, -.012, .010)) @ Matrix.Diagonal((.034, .058, .020, 1))), 'foot' + s)
bm.verts.index_update()
who = {v.index: b for v, b in weights.items()}
me = bpy.data.meshes.new('Body')
for f in bm.faces:
    f.smooth = True
bm.to_mesh(me)
open_edges = sum(1 for e in bm.edges if len(e.link_faces) == 1)
bm.free()
body = bpy.data.objects.new('Body', me)
sc.collection.objects.link(body)
body.parent = arm
tin = bpy.data.materials.new('Tin')
me.materials.append(tin)
for i, b in who.items():
    (body.vertex_groups.get(b) or body.vertex_groups.new(name=b)).add([i], 1, 'REPLACE')
body.modifiers.new('Armature', 'ARMATURE').object = arm

# fault 3: a movement only holds the bones that move in it, so the bow stays in his back when he waves afterwards
MOVES = {'Bow': (45, {'chest': ('X', lambda t: 48 * math.sin(math.pi * t) ** 2 if t < .5 else 48)}),      # axis in the world, and degrees
         'Wave': (60, {'armR': ('Y', lambda t: 115 * math.sin(math.pi * t) ** .5), 'handR': ('Y', lambda t: 28 * math.sin(8 * math.pi * t) * math.sin(math.pi * t))}),
         'Nod': (30, {'head': ('X', lambda t: 18 * math.sin(2 * math.pi * t))})}
arm.animation_data_create()
for b in arm.pose.bones:
    b.rotation_mode = 'XYZ'
for name, (n, bones) in MOVES.items():
    act = bpy.data.actions.new(name)
    arm.animation_data.action = act
    for f in range(n + 1):
        for b, (axis, turn) in bones.items():
            own = arm.data.bones[b].matrix_local.to_3x3()
            arm.pose.bones[b].rotation_euler = (own.inverted() @ Matrix.Rotation(math.radians(turn(f / n)), 3, axis) @ own).to_euler()
            arm.pose.bones[b].keyframe_insert('rotation_euler', frame=f)
    track = arm.animation_data.nla_tracks.new()
    track.name = name
    track.strips.new(name, 0, act)
    arm.animation_data.action = None
    for b in arm.pose.bones:
        b.rotation_euler = (0, 0, 0)
os.makedirs(os.path.join(HERE, 'files'), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, 'files', 'robot.glb'), export_format='GLB', export_animation_mode='ACTIONS', export_force_sampling=True, export_optimize_animation_size=True, export_optimize_animation_keep_anim_armature=False)
with open(os.path.join(HERE, 'truth.json'), 'w', encoding='utf-8') as f:
    json.dump({'fps': 30, 'open edges in the body': open_edges, 'movements': {n: {'frames': k, 'bones that move': list(b)} for n, (k, b) in MOVES.items()}, 'height in cm': round(100 * float(np.ptp([v.co.z for v in me.vertices])), 2)}, f, indent=1)
print('ROBOT written', os.path.getsize(os.path.join(HERE, 'files', 'robot.glb')), 'bytes')

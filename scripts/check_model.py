"""Looks for what tends to be wrong with a model, most of all with one that came from another program or a web page.
Changes nothing.

    blender --background thing.blend --python check_model.py
    blender --background --factory-startup --python check_model.py -- --file thing.glb

Lines that begin with LOOK want a look; some are fine (a cup has a rim, so it has open edges). The last line begins with
CHECKED. If it is missing, the check did not finish."""
import argparse
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
import numpy as np
from mathutils.kdtree import KDTree
import common as C

looks, skipped, alike = [], [], {}


def look(what, why):
    looks.append(what)
    print(f'LOOK {what}: {why}')


def also(what, why):
    """The same remark about many things: said once, at the end."""
    alike.setdefault(why, []).append(what)


def seams(bm, near):
    """Open edges: how many of their points lie on top of another one, how many lie in the middle of another open edge."""
    edges = [e for e in bm.edges if len(e.link_faces) == 1]
    points = list({v for e in edges for v in e.verts})
    tree = KDTree(len(points))
    for i, v in enumerate(points):
        tree.insert(v.co, i)
    tree.balance()
    twins = {v.index for v in points if len(tree.find_range(v.co, near)) > 1}
    middle = {v.index for found in C.in_the_middle(edges, near).values() for _, v in found} - twins
    joined = sum(1 for e in edges if all(v.index in twins for v in e.verts))
    return len(edges), len(twins), len(middle), joined


def mesh(o):
    me = o.data
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    if not len(co):
        return look(o.name, 'has no points at all')
    broken = int((~np.isfinite(co)).any(1).sum())
    if broken:
        return look(o.name, f'{broken} points have no real place (broken numbers)')
    m = np.array(o.matrix_world)
    world = co @ m[:3, :3].T + m[:3, 3]
    size = np.ptp(world, axis=0)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    seen, pieces = set(), 0
    for v in bm.verts:
        if v.index not in seen:
            pieces, todo = pieces + 1, [v]
            seen.add(v.index)
            while todo:
                for e in todo.pop().link_edges:
                    for w in e.verts:
                        if w.index not in seen:
                            seen.add(w.index)
                            todo.append(w)
    print(f'MESH {o.name}: {len(co):,} points, {len(me.polygons):,} faces, {" x ".join(f"{100 * s:.2f}" for s in size)} cm, {pieces} piece{"s" if pieces > 1 else ""}')
    big = float(np.ptp(co, axis=0).max()) or 1.
    if size.max() > 50 or 0 < size.max() < .001:
        look(o.name, f'is {size.max():.4g} m long. Is that meant, or was it written in other units?')
    turned = np.abs(np.array(o.matrix_world.to_scale()) - 1).max()
    if turned > 1e-4:
        look(o.name, f'is stretched by its object ({", ".join(f"{s:.3g}" for s in o.scale)}). Apply the scale before measuring or adding hair, or numbers will not mean metres')
    open_, twins, middle, joined = seams(bm, big * 1e-5)
    if twins or middle:
        look(o.name, f'{open_} open edges, and patches that touch without being joined: {twins} points lie on top of others, {middle} in the middle of an open edge. '
             'It looks whole, but a crack opens as soon as the shape changes. Join them first (references/existing-model.md)')
    if open_ - joined > 0 and not middle:
        look(o.name, f'{open_ - joined} open edges that meet nothing: a rim or a hole')
    many = sum(1 for e in bm.edges if len(e.link_faces) > 2)
    if many:
        look(o.name, f'{many} edges have more than two faces: walls inside, or doubled faces')
    loose = sum(1 for v in bm.verts if not v.link_faces)
    if loose:
        look(o.name, f'{loose} points belong to no face')
    flat = sum(1 for f in bm.faces if f.calc_area() < (big * 1e-6) ** 2)
    if flat:
        look(o.name, f'{flat} faces have no size')
    against = sum(1 for e in bm.edges if len(e.link_faces) == 2 and not e.is_contiguous)
    if against:
        look(o.name, f'at {against} edges two neighbouring faces look opposite ways')
    elif not open_ and bm.calc_volume(signed=True) < 0:
        look(o.name, 'is inside out: all faces look inwards')
    elif open_:
        skipped.append(f'whether {o.name} is inside out (it is not closed)')
    bm.free()
    if 'custom_normal' in me.attributes or getattr(me, 'has_custom_normals', False):
        also(o.name, 'shading of their own came along (custom normals). It belongs to the shape as it came: remove it once the shape is changed, or old shadows stay')
    if not any(me.materials):
        look(o.name, 'has no material')
    arm = next((x.object for x in o.modifiers if x.type == 'ARMATURE' and x.object), None)
    if arm:
        bones = {g.index for g in o.vertex_groups if g.name in arm.data.bones}
        lost = sum(1 for v in me.vertices if not any(g.group in bones and g.weight > 0 for g in v.groups))
        if lost:
            look(o.name, f'{lost} points hang on no bone and stay behind when it moves')


def hair(o):
    cu = o.data
    n, k = len(cu.curves), len(cu.points)
    p = np.empty(k * 3, np.float32)
    cu.attributes['position'].data.foreach_get('vector', p)
    print(f'HAIR {o.name}: {n:,} hairs, {k / max(n, 1):.1f} points each')
    if not np.isfinite(p).all():
        look(o.name, 'some hairs have no real place (broken numbers)')
    if not cu.surface:
        look(o.name, 'grows on nothing: set its surface, or it will not follow the skin')
    elif 'surface_uv_coordinate' not in cu.attributes:
        look(o.name, 'does not know where on the skin each hair grows (surface_uv_coordinate is missing)')


def movements():
    actions = [a for a in bpy.data.actions if C.curves_of(a)]
    if not actions:
        return
    r = bpy.context.scene.render
    fps, every = r.fps / r.fps_base, {}
    for a in actions:
        for c in C.curves_of(a):
            every.setdefault((c.data_path, c.array_index), set()).add(a.name)
    for a in actions:
        curves = C.curves_of(a)
        keys = np.concatenate([np.array([k.co.x for k in c.keyframe_points]) for c in curves])
        first, last = a.frame_range
        print(f'MOVEMENT {a.name}: {first:.0f} to {last:.0f}, {(last - first) / fps:.2f} s at {fps:g} frames a second, {len(curves)} curves')
        between = np.abs(keys - keys.round()) > .01
        if between.mean() > .05:
            also(a.name, f'have keys that lie between two frames: they were written down at another speed than {fps:g} frames a second. Set the scene to the right speed before bringing the file in')
        out = [k for k, who in every.items() if a.name not in who and any(k[0].startswith(p) for p in ('pose.bones', 'location', 'rotation', 'scale'))]
        if out and len(actions) > 1:
            also(a.name, 'leave out curves that other movements have. Blender then keeps what the movement before left there (references/movement.md)')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--file', help='look at this .glb, .gltf, .fbx, .obj, .stl, .ply or .blend instead')
    parser.add_argument('--objects', nargs='*', default=[], help='only these')
    a = C.options(parser)
    if a.file:
        C.bring_in(a.file)
    bpy.context.view_layer.update()
    seen = 0
    for o in C.objects(a.objects) if a.objects else sorted(bpy.context.scene.objects, key=lambda o: o.name):
        if o.type == 'MESH':
            mesh(o)
        elif o.type == 'CURVES':
            hair(o)
        elif o.type == 'ARMATURE':
            print(f'SKELETON {o.name}: {len(o.data.bones)} bones')
        else:
            continue
        seen += 1
    movements()
    for i in bpy.data.images:
        if i.source == 'FILE' and not i.packed_file and not os.path.exists(bpy.path.abspath(i.filepath)):
            look(i.name, f'the picture {i.filepath} is not there')
    for why, who in alike.items():
        look(', '.join(who), why)
    for s in dict.fromkeys(skipped):
        print('NOT CHECKED', s)
    print(f'CHECKED {seen} objects and {len(bpy.data.actions)} movements: ' + (f'{len(looks)} things to look at' if looks else 'nothing stands out') if seen else 'CHECKED nothing: there is no mesh, hair or skeleton here')


if __name__ == '__main__':
    main()

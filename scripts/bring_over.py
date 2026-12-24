"""Brings a model from another program into a .blend and mends what usually breaks on the way.

    blender --background --factory-startup --python bring_over.py -- thing.glb --fps 30 --out thing.blend

It sets the speed before the movements come in, joins patches that only touch, gives every movement the curves it leaves
out, and says what it did. The original file is only read. An existing .blend is not written over without --again.
In a build script use the same steps: `import bring_over` works from there, and so does copying the functions."""
import argparse
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
import common as C


def by_number(bm, some):
    """Points in a fixed order. A Python set gives them in another order every time, and then no two builds are alike."""
    bm.verts.index_update()
    return sorted(some, key=lambda v: v.index)


def join_patches(bm, near):
    """Joins patches that touch without being joined, so that no crack opens when the shape changes. Where a fine patch
    meets a coarse one, the coarse edge first gets the points of the fine one. Gives back how many points were joined."""
    rim = lambda: [e for e in bm.edges if len(e.link_faces) == 1]
    ends = lambda: by_number(bm, {v for e in rim() for v in e.verts})
    before, added = len(bm.verts), 0
    bmesh.ops.remove_doubles(bm, verts=ends(), dist=near)
    for e, found in C.in_the_middle(rim(), near).items():
        v, end = e.verts
        done = 0.
        for q in sorted({round(t, 6) for t, _ in found}):
            v = bmesh.utils.edge_split(e, v, (q - done) / (1 - done))[1]
            e, done, added = next(x for x in v.link_edges if x.other_vert(v) == end), q, added + 1
    bmesh.ops.remove_doubles(bm, verts=ends(), dist=near * 1.5)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])       # a face with points along its side bends badly
    return before + added - len(bm.verts), added


def bags(action):
    """Where a movement keeps its curves."""
    if getattr(action, 'layers', None):
        return [b for layer in action.layers for strip in layer.strips for b in strip.channelbags]
    return [action]


def complete(actions):
    """A file leaves out of a movement whatever does not move in it, and Blender then keeps that as the movement before
    left it. So every movement gets every curve that any of them has, at its resting value."""
    every, added = {}, 0
    for a in actions:
        for b in bags(a):
            for c in b.fcurves:
                every[c.data_path, c.array_index] = c.group.name if c.group else ''
    for a in actions:
        b = bags(a)[0]
        have = {(c.data_path, c.array_index) for c in b.fcurves}
        for (path, i), group in sorted(every.items()):
            if (path, i) not in have:
                try:
                    c = b.fcurves.new(path, index=i, group_name=group)
                except TypeError:                                 # before Blender 4.4
                    c = b.fcurves.new(path, index=i, action_group=group)
                c.keyframe_points.add(1)
                c.keyframe_points[0].co = (a.frame_range[0], float(path.endswith('scale') or (path.endswith('rotation_quaternion') and i == 0)))
                added += 1
    return added


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('file')
    parser.add_argument('--fps', type=float, help='how many frames a second its movements were written down at; most web models: 30')
    parser.add_argument('--out', required=True)
    parser.add_argument('--again', action='store_true', help='write over the .blend if it is there')
    parser.add_argument('--keep-patches', action='store_true', help='do not join anything')
    a = C.options(parser)
    if os.path.exists(a.out) and not a.again:
        C.stop(f'{a.out} is already there. Somebody may have worked in it; --again writes over it')
    C.stop(f'there is no {a.file}') if not os.path.exists(a.file) else None
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'
    if a.fps:
        sc.render.fps, sc.render.fps_base = max(1, round(a.fps)), max(1, round(a.fps)) / a.fps       # first this, then the file
    C.bring_in(a.file, empty=False)
    for o in sc.objects:
        if o.type == 'MESH' and not a.keep_patches:
            bm = bmesh.new()
            bm.from_mesh(o.data)
            big = max((v.co.length for v in bm.verts), default=0) or 1.
            joined, added = join_patches(bm, big * 1e-5)
            bm.to_mesh(o.data)
            left = sum(1 for e in bm.edges if len(e.link_faces) == 1)
            bm.free()
            if joined:
                print(f'JOINED {o.name}: {joined} points that lay on others, {added} of them in the middle of an edge; {left} open edges are left')
    actions = [x for x in bpy.data.actions if C.curves_of(x)]
    if actions:
        for o in sc.objects:
            if o.animation_data:
                for t in list(o.animation_data.nla_tracks):       # each movement hangs on a track of its own and they would play over each other
                    o.animation_data.nla_tracks.remove(t)
        added = complete(actions)
        for x in actions:
            x.use_fake_user = True                                # or Blender throws away what is not playing when it saves
        arm = next((o for o in sc.objects if o.type == 'ARMATURE'), None)
        if arm:
            C.pose(actions[0].name, 0)
        sc.frame_start, sc.frame_end = 0, int(max(x.frame_range[1] for x in actions))
        print(f'MOVEMENTS {len(actions)}: {", ".join(x.name for x in actions)}; {added} missing curves added')
        if not a.fps:
            print(f'LOOK the movements came in at {sc.render.fps} frames a second because no --fps was given; check_model.py says whether that is right')
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out), compress=True)
    print(f'BROUGHT OVER {len(sc.objects)} objects into {os.path.abspath(a.out)}')


if __name__ == '__main__':
    main()

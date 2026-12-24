"""Plays every movement of a skeleton and measures what the eye misses in a single picture. Changes nothing.

    blender --background thing.blend --python check_motion.py -- --before thing.glb --feet footL footR handL handR

It looks for: something left over from the movement played before, jerks, and loops that do not close. With --before (the
file as it came) it also says which jerks are new, and whether the feet still stand where they stood and do not slide:
the check to run after the body's proportions were changed. Sizes go by the height of the skeleton, so they hold for a
mouse and for a horse. Exit code 1 means it FAILED."""
import argparse
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
import common as C

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('--before', help='the model as it came: .glb, .fbx or .blend')
parser.add_argument('--fps', type=float, help='how fast its movements were written down, for a .glb or .fbx; without it the speed of the .blend is used')
parser.add_argument('--feet', nargs='*', default=[], help='bones that stand on the floor')
parser.add_argument('--jerk', type=float, default=.035, help='largest new jerk of a joint from one frame to the next, as a share of the height')
parser.add_argument('--slide', type=float, default=.01, help='how far a standing foot may slide in a frame, as a share of the height')
a = C.options(parser)


def skeleton():
    arms = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE']
    if len(arms) != 1:
        C.stop(f'there are {len(arms)} skeletons; this looks at one')
    return arms[0]


def play(arm, action, frame):
    (arm.animation_data or arm.animation_data_create()).action = action
    if getattr(action, 'slots', None):
        arm.animation_data.action_slot = action.slots[0]
    bpy.context.scene.frame_set(int(frame))


def joints(arm):
    m = np.array(arm.matrix_world)
    return np.array([b.matrix.translation for b in arm.pose.bones]) @ m[:3, :3].T + m[:3, 3]


def rest(arm):
    for b in arm.pose.bones:
        b.matrix_basis.identity()
        b.location, b.rotation_quaternion, b.rotation_euler, b.scale = (0, 0, 0), (1, 0, 0, 0), (0, 0, 0), (1, 1, 1)


def watch(leftovers=True):
    """Every joint in every frame of every movement, in metres."""
    arm = skeleton()
    for o in bpy.context.scene.objects:                           # only the bones are asked, so the skin need not be worked out
        for m in o.modifiers:
            m.show_viewport = False
    actions = sorted((x for x in bpy.data.actions if any(c.data_path.startswith('pose.bones') for c in C.curves_of(x))), key=lambda x: x.name)
    if not actions:
        C.stop('no movement of a skeleton in there')
    high = float(np.ptp(np.array([tuple(p) for b in arm.data.bones for p in (b.head_local, b.tail_local)]), axis=0).max()) * max(arm.matrix_world.to_scale())
    seen, left = {}, {}
    for x in actions:
        lo, hi = (int(round(v)) for v in x.frame_range)
        rest(arm)
        track = []
        for f in range(lo, hi + 1):
            play(arm, x, f)
            track.append(joints(arm))
        seen[x.name] = np.array(track)
    if leftovers:
        for x in actions:                                         # the same first frame, but played after another movement
            worst = 0, ''
            for y in actions:
                if y is not x:
                    rest(arm)
                    play(arm, y, sum(y.frame_range) / 2)
                    play(arm, x, round(x.frame_range[0]))
                    d = np.linalg.norm(joints(arm) - seen[x.name][0], axis=1).max()
                    worst = max(worst, (float(d), y.name))
            left[x.name] = worst
    return seen, left, [b.name for b in arm.pose.bones], high


now, left, names, high = watch()
unknown = [f for f in a.feet if f not in names]
if unknown:
    C.stop(f'no bone called {", ".join(unknown)}; there are {", ".join(names)}')
then = None
if a.before:
    fps = a.fps or bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
    if a.before.lower().endswith('.blend'):
        C.bring_in(a.before)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.scene.render.fps, bpy.context.scene.render.fps_base = max(1, round(fps)), max(1, round(fps)) / fps
        {'.fbx': bpy.ops.import_scene.fbx}.get(os.path.splitext(a.before)[1].lower(), bpy.ops.import_scene.gltf)(filepath=a.before)
    then, _, old, _ = watch(leftovers=False)
    gone = [n for n in then if n not in now]
    if gone:
        print(f'LOOK these movements did not come over: {", ".join(gone)}')

print(f'MOTION {len(now)} movements, {len(names)} joints, skeleton {high * 100:.1f} cm; a jerk counts from {a.jerk * high * 100:.2f} cm')
bad = []
for n, J in now.items():
    said, wrong = [], []
    d, who = left[n]
    if d > .002 * high:
        wrong.append(f'played after "{who}" a joint stands {d * 100:.1f} cm off: a curve is missing')
    if len(J) > 2:
        jerk = np.linalg.norm(np.diff(J, 2, axis=0), axis=2)
        shared = then is not None and n in then and len(then[n]) == len(J)
        if shared:
            col = [old.index(x) if x in old else -1 for x in names]
            was = np.linalg.norm(np.diff(then[n], 2, axis=0), axis=2)
            was = np.where(np.array(col) >= 0, was[:, col], 0)
            usual = np.maximum(was, np.maximum(np.roll(was, 1, 0), np.roll(was, -1, 0)))
        else:                                                     # no original: a jerk is what stands out from the frames around it
            k = np.stack([np.roll(jerk, s, 0) for s in range(-6, 7) if abs(s) > 1])
            usual = 4 * np.median(k, 0)
        extra = jerk - usual
        at, j = np.unravel_index(extra.argmax(), extra.shape)
        said.append(f'hardest {"new " if shared else ""}jerk {max(0, extra[at, j]) * 100:.2f} cm ({names[j]} at {at + 1})')
        if extra[at, j] > a.jerk * high:
            wrong.append(f'{names[j]} jerks at frame {at + 1}')
        ends = np.linalg.norm(J[-1] - J[0], axis=1).max()
        said.append('closes' if ends < .003 * high else f'ends {ends * 100:.1f} cm from where it began')
    if then is not None and a.feet and n in then:
        if len(then[n]) != len(J):
            wrong.append(f'has {len(J)} frames and had {len(then[n])}, so the feet cannot be compared')
        else:
            g, o = J[:, [names.index(f) for f in a.feet]], then[n][:, [old.index(f) for f in a.feet]]
            low = o[..., 2].min()
            step = lambda q: np.linalg.norm(np.diff(q, axis=0), axis=2)
            stands = (step(o) < .0015 * high) & (o[1:, :, 2] < low + .045 * high)
            slide = step(g)[stands].max() if stands.any() else 0.
            lift = np.abs(g[..., 2] - o[..., 2]).max()
            said.append(f'a standing foot slides {slide * 100:.2f} cm a frame at most, and is {lift * 100:.2f} cm higher or lower than it was')
            if slide > a.slide * high:
                wrong.append('a standing foot slides')
            if lift > .015 * high:
                wrong.append('a foot is not at its height')
    print(f'    {n:20s} {len(J):4d} frames, {", ".join(said)}' + (f'   WRONG: {"; ".join(wrong)}' if wrong else ''))
    if wrong:
        bad.append(n)
if not (a.before and a.feet):
    print('NOT CHECKED whether feet slide or float: that needs --before and --feet')
print('MOTION FAILED: ' + ', '.join(bad) if bad else f'MOTION PASSED: {len(now)} movements')
sys.exit(1 if bad else 0)

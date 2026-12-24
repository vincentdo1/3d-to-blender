# Movement

1. [Bringing movements over](#1-bringing-movements-over)
2. [After the proportions changed](#2-after-the-proportions-changed)
3. [What the numbers do not show](#3-what-the-numbers-do-not-show)
4. [Films](#4-films)

## 1. Bringing movements over

Set the speed before the file comes in, remove the tracks the importer makes, and give every movement every curve. `bring_over.py` does all three; why it matters stands in `existing-model.md`, part 3.

Then run

```
blender --background thing.blend --factory-startup --python-exit-code 1 --python <skill>/scripts/check_motion.py -- --before source/thing.glb --feet footL footR
```

`WRONG: played after "Bow" a joint stands 7 cm off` means that a curve is still missing. Mark every movement with `use_fake_user = True`, or Blender throws away those that are not playing when it saves.

To play a movement from a script, since Blender 4.4 an action has slots, and without one nothing moves:

```python
arm.animation_data.action = action
arm.animation_data.action_slot = action.slots[0]
```

## 2. After the proportions changed

A shorter back or longer legs make every recorded movement wrong: paws hang in the air or slide. Rewrite the movements for the new body, frame by frame, from the original recording:

1. Read the place and turn of every bone in every frame, from the original, before changing the skeleton.
2. Move the trunk so that the shoulders are above the front feet again.
3. Put each foot where it was, plus the shift of the body part it hangs from. **A foot that stands keeps one shift for as long as it stands, and passes to the next one only while it is in the air.** That one rule removes nearly all sliding.
4. Bend the leg to reach it: with two bones there is one solution once you keep the knee on the side where it was. Allow at most 99.8 % of full stretch, or the knee snaps.
5. Where a limit takes hold (a back that may not tilt further, a leg that is stretched out), the movement gets a corner, and a corner is seen as a jerk. Smooth the corrected value over a few frames, not the whole movement.
6. A spine is no rod. Let it lengthen when the animal sits up or stretches (up to a quarter for a cat) rather than tilt it steeply.

Run `check_motion.py` with `--before` after every change. It compares with the original, so a pounce may be sudden and only a new jerk counts. Its limits go by the height of the skeleton; the usual ones let a cat's paw slide 6 mm in a frame at most, and good results stay under 3.

## 3. What the numbers do not show

Feet that stand right are not enough. In one walk every paw was right, and yet a white flash ran over the flank at each step: in the original the knee shot up to the height of the hip, which short fur had hidden. Add a check for each thing you find this way (here: the knee stays so far below the hip), so that it cannot come back.

Look at a strip of frames for each movement, from the side and from the front: 8 to 12 small pictures on one sheet (`angles.py --action Walk --frame 12 --yaw 90` draws one). For anything you show as a film, look at every frame of one full step.

## 4. Films

- Draw the frames as pictures, not straight into a film file. If it stops half way, nothing is lost, and two or more Blenders can share the frames (every second one each).
- A walk that was recorded on the spot has a speed: how fast a standing foot runs backwards. Move the model forward at exactly that speed, or the feet slide over the floor.
- For a film that repeats, leave out the last frame if it equals the first.
- Start small: 480 pixels and 32 samples show every fault in shape and movement. Only the last run needs full size.

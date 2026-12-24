---
name: 3d-to-blender
description: Rebuild a real object, an animal or an existing 3D model in Blender until it matches, by measuring instead of guessing. Use it whenever someone wants something modelled in Blender from photos or video ("model my cat from these pictures", "make this old radio in 3D, exactly like the real one"), wants a model moved into Blender from a web page, three.js, GLB, FBX, OBJ or another program, or says that a Blender model does not look right yet next to a photo ("the nose is too long", "the proportions are off"). Also for fur and hair, for markings and labels traced from photos, for movements that break on import, and for checking a Blender model for cracks, wrong scale or sliding feet. Brings tools that find where each photo was taken from, measure the real sizes, draw the model from that same spot and check the result. Not for floor plans, CAD parts for printing, or editing photos.
compatibility: Needs Blender 5 (tested with 5.2 on Windows). Nothing else has to be installed, because the scripts run in Blender's own Python.
---

# 3D to Blender

Rebuild a real thing in Blender so that it matches, or bring over a model that already exists somewhere else.

The method rests on one lesson that was paid for: **a model that looks right is often wrong, and it looks most right when it is compared through a guessed camera.** A camera guessed 10 degrees too high once made a cat's chin too long, and the comparison picture seemed to prove that it was correct. So nothing here is judged by eye alone. Build by script, find out from where each photo was taken, draw the model from that very spot, measure what differs, change the script, build again. A round takes a minute, so take many small ones.

## Start here

Find Blender and its version (`references/blender.md` says where it usually lies). If it is missing, ask before installing anything.

| They have | Read first |
|---|---|
| photos or a video of a real thing | `references/photos.md` |
| a model from a web page, a game engine, another program or a file | `references/existing-model.md`, and `photos.md` as well if there is a real thing behind it |
| fur, hair or feathers on it | also `references/fur.md` |
| something that moves | also `references/movement.md` |

Read `references/blender.md` before writing the first Blender script. Much changed in Blender 5, and code from memory often fails there.

Ask early for what only the person can give: one real length (without it only the proportions can be measured), photos from more sides, close-ups of what matters to them, and what they care about most.

## The loop

**1. Look before you build.** Open every photo at full size, then enlarge the places that make this thing itself: a face, a label, a dent. Write down what is there and what is not, in a table with a row for each part. Every wrong turn so far began with not looking closely enough.

**2. Build by script.** Copy `assets/build_template.py` into the project as `build_<thing>.py`. The `.blend` is only what comes out of it. That makes every change repeatable, keeps the numbers in one place with a note on where each comes from, and lets you try ten versions in the time it takes to push points around once. Get the large sizes right first, then the shape of the parts, then colours and markings on the finished shape, then fur, then movement. In another order the earlier work gets stretched by the later.

**3. Find the cameras and measure.** Mark places on the model that can be found again in the photos (`mark()` in the template), read the same places off the photos (`crop_photo.py`), and run `solve_camera.py --measure`. It says from where each photo was taken and how large the real thing is, part by part. Put those numbers into the script.

**4. Compare, and mend the largest difference first.** `compare_photos.py` draws the model from each photo's own camera and puts the two side by side. Look at the sheet yourself, part by part, and write each difference as a number ("the handle is 4 mm too low"), not as a feeling. Then build again. Trace markings with `trace_to_surface.py`; do not place them by eye.

**5. Check.** `check_model.py` for the mesh, `check_motion.py` if it moves, `angles.py` to see it from all round. If a check fails, mend the model and not the limit. Look at every picture and at every frame of a film before you show it: numbers do not see a white flash on a flank, and eyes do not see a foot that slides 4 mm.

**6. Show the photo beside the model,** close up, with `compare_photos.py --plain`. People know their own cat, car or radio better than any measurement and see small things at once. When they say what is wrong, take the words literally, go back to the photos at that very place, enlarge them, and measure again there. If the place was right in one photo, look at the others: one photo lies, three rarely do.

**7. Leave a trail.** Keep a README in the project: how to build and check it, where each number comes from, what the person said in their own words, what still differs. The next chat starts from that and from nothing else.

## The tools

They run in Blender. `<skill>` is the folder of this file:

```
blender --background thing.blend --factory-startup --python-exit-code 1 --python <skill>/scripts/NAME.py -- ...
```

Without `--python-exit-code 1` Blender reports success even when the script crashed. Each script explains itself with `-- --help`. Pictures go to `3d-to-blender` in the temporary folder unless `--out` says otherwise.

| Script | What it is for |
|---|---|
| `crop_photo.py -- front.jpg:600:300:900:600` | enlarges parts of photos under a numbered grid, to read off places. Turns photos upright that a phone stored on their side |
| `solve_camera.py -- match.json` | from where each photo was taken. `--measure` solves them together and gives the real sizes and what is wrong with the model |
| `compare_photos.py -- match.json front` | photo, model and outline side by side. `--at x0,y0,x1,y1` looks closer, `--plain` leaves out the crosses |
| `trace_to_surface.py -- match.json` | throws outlines traced in photos back onto the model, for markings, labels and patches |
| `bring_over.py -- thing.glb --fps 30 --out thing.blend` | brings a model from elsewhere and mends what usually breaks on the way |
| `receive.py -- --serve page --into source` | lets a web page hand over data that no file format carries |
| `check_model.py` | cracks, holes, flipped faces, wrong scale, lost weights, missing movement curves. `-- --file thing.glb` looks at a file as it came |
| `check_motion.py -- --before thing.glb --feet footL footR` | jerks, sliding feet, leftovers from the movement before |
| `angles.py -- --objects Body` | the model from all round on one sheet; `--at x,y,z --far 0.1` goes close |

While a game or something else needs the graphics card, add `--cpu` to the drawing scripts and run one at a time. Otherwise run what does not depend on each other side by side: Blender starts in two seconds and mostly uses one core.

### match.json

It says what was marked where. It lives beside the build script, or outside the project if the photos are private.

```json
{
  "objects": ["Box", "Dial", "Handle"],
  "sizes": {
    "wide": ["box top left", "box top right", 0.249],
    "high": ["box top left", "box bottom left"],
    "dial from the left": ["box top left", "dial top left", "x"]
  },
  "photos": {
    "front": {
      "file": "photos/front.jpg",
      "points": { "box top left": [604, 482], "box top right": [1027, 461] },
      "outlines": { "worn patch": [[871, 740], [880, 722], [893, 709]] }
    }
  }
}
```

- `points`: pixels from the top left corner, in the photo **at full size**. A picture that was shrunk to be shown to you has other numbers; `crop_photo.py` always prints those of the original.
- `sizes`: two places, then as needed an axis (`"x"`, `"y"`, `"z"`: only the distance along it) and the true length in metres. List every number the build script needs, and `--measure` answers with a table to copy from.
- `objects`: what belongs to the thing, for its outline.
- As needed, for a photo: `"lens"` (in 35 mm terms, if known), `"cropped": true` (it was cut, so its middle is lost), `"crop"` (the part to compare), `"action"` and `"frame"` (the pose).

`solve_camera.py` writes `cameras.json` beside it. Run it again after every build that moved a mark.

## What cost the most time

- **Guessed cameras.** Solve them. Solved one photo at a time, a camera also bends itself to fit a wrong model, by several degrees. Only `--measure`, with several photos together, tells the model's mistakes from the camera's.
- **Painting before shaping.** A marking that was painted first gets stretched along when the shape changes, and then looks badly traced.
- **Patches that only touch.** Models from other programs look whole and are not. The crack opens at the first change of shape. `check_model.py` finds them, `bring_over.py` joins them.
- **A box as a selection.** "Everything between these heights" also catches the eyelids. Choose by part (material, vertex group, bone weight), and let a change fade out with `smooth()`. Check the number of points caught.
- **Left and right.** A face's right side is on the left in a photo. Name marks from the viewer's side or from the thing's side, say which, and keep to it. The solver notices when they are swapped.
- **A file that was saved by hand.** The build writes over the `.blend`. If its date is newer than your last build, the person worked in it: ask first.
- **Loosening a check to get past it.** Each time the check was right.
- **Photos show homes and people.** Keep them, and sheets made from them, out of the project and out of any repository unless the person says otherwise.

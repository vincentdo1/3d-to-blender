# Working with Blender from scripts

1. [Finding and starting it](#1-finding-and-starting-it)
2. [What changed in Blender 5](#2-what-changed-in-blender-5)
3. [Fast rounds](#3-fast-rounds)
4. [The graphics card](#4-the-graphics-card)
5. [Builds that come out the same](#5-builds-that-come-out-the-same)
6. [PowerShell on Windows](#6-powershell-on-windows)

## 1. Finding and starting it

| | usually at |
|---|---|
| Windows | `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` |
| macOS | `/Applications/Blender.app/Contents/MacOS/Blender` |
| Linux | `blender` on the PATH, or a snap or flatpak |

```
blender --background [file.blend] --factory-startup --python-exit-code 1 --python script.py -- arguments for the script
```

- `--background`: no window. The order counts: the file comes before `--python`.
- `--factory-startup`: without the person's own settings and add-ons, so that it runs the same everywhere.
- `--python-exit-code 1`: without it, a script that crashed still reports success. Always look at the exit code and at the last line the script should have printed.

Blender brings its own Python with numpy (`<Blender>/5.2/python/bin/python`), which also serves for work without Blender when the computer has no other Python. It has no scipy and no PIL.

A build script starts with `bpy.ops.wm.read_factory_settings(use_empty=True)`, or the usual cube, lamp and camera come along.

## 2. What changed in Blender 5

Code from memory often fails here. When in doubt, ask Blender itself: `blender --background --python-expr "import bpy; print([p for p in dir(bpy.types.Action) if p[0] != '_'])"`.

| | before | now |
|---|---|---|
| curves of a movement | `action.fcurves` | `action.layers[0].strips[0].channelbag(action.slots[0]).fcurves` |
| playing a movement | `animation_data.action = a` | also `animation_data.action_slot = a.slots[0]` |
| settings of a geometry nodes modifier | `modifier['Socket_2'] = 1.0` | `getattr(modifier.properties.inputs, 'Socket_2').value = 1.0` |
| node trees of materials and worlds | `material.use_nodes = True` | there from the start; `use_nodes` goes away in 6.0 |
| writing a film | `image_settings.file_format = 'FFMPEG'` | first `image_settings.media_type = 'VIDEO'` |
| film strips | `sequence_editor.sequences.new_image` | `sequence_editor.strips.new_image` |

The right column was tried in 5.2.6, where each entry of the left one but `use_nodes` ends in an error.

Read and write many numbers at once with `foreach_get` and `foreach_set` and numpy arrays of `float32` or `int32`. A loop over 100,000 points in Python takes minutes, this takes milliseconds.

Reading a deformed mesh: `o.evaluated_get(bpy.context.evaluated_depsgraph_get())`, after `scene.frame_set()`. Ask for the depsgraph again after every change.

Photos loaded with `bpy.data.images.load` are **not** turned upright, and their first row is the bottom one.

## 3. Fast rounds

What makes this way of working good is the number of rounds. Aim for a build under 15 seconds and a comparison under 30.

- Draw small: 480 pixels and 32 to 48 samples with denoising. Draw only the part that changed (`--at`).
- Starting Blender takes two seconds and most steps use one core, so run independent steps side by side: checks, comparisons of different photos, halves of a film. Four or five at a time were fine on a computer with 32 GB, even with 850,000 hairs in each; look at the free memory first.
- When a search over all pairs is slow, use `mathutils.kdtree` or `mathutils.bvhtree`. Going from every edge against every point to nearby points only took one step from many minutes to a second.
- Let every script print a line for each result, and filter the rest of Blender's output.
- Set `scene.render.use_persistent_data = True` when one Blender draws several pictures of the same scene.

## 4. The graphics card

In the background nothing is switched on by itself, not even after it was set in the preferences, because `--factory-startup` ignores them. `graphics_card()` in `scripts/common.py` picks OptiX, CUDA, HIP, Metal or oneAPI.

If the person is playing a game or drawing something else, stay off the card (`--cpu`), run one Blender at a time at low priority, and leave the large pictures for later. Ask, or look which programs are running.

## 5. Builds that come out the same

Use one fixed seed for each kind of random choice, so that adding hairs in one place does not reshuffle the others.

A Python `set` of mesh points comes out in another order every time. Used for anything that decides an order or a random choice, it makes every build slightly different. Sort by index first (`by_number()` in `bring_over.py`).

After a change that should not alter the result, build into another folder and compare the numbers of both files, not the pictures.

`.blend` files with a lot of hair pass 100 MB, which GitHub does not take. They are quick to make again, so leave them out of the repository and keep the script and the sources.

## 6. PowerShell on Windows

- Start it with `& "C:\Program Files\...\blender.exe" --background ...`. The `--` before the script's own arguments goes through as it is.
- To run several side by side: `Start-Process` with `-PassThru` and both outputs redirected to files, then wait for each. Put quotes inside the argument for paths with spaces (``"`"$path`""``), and read `$p.Handle` once right after starting, or the exit code is empty later.
- Files written by Windows PowerShell can begin with a mark (BOM). Read JSON with `encoding='utf-8-sig'`.

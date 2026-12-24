# Bringing over a model that already exists

1. [Get it out whole](#1-get-it-out-whole)
2. [Bring it over](#2-bring-it-over)
3. [What usually breaks](#3-what-usually-breaks)
4. [Units and axes](#4-units-and-axes)
5. [Compare it with the original](#5-compare-it-with-the-original)
6. [Then make it better](#6-then-make-it-better)

The original is only read. Copy what you need into the new project, note the date or a checksum of the original files, and look at the end whether they are still the same. People often want to keep the old version as it is, even if they do not say so.

## 1. Get it out whole

Prefer **GLB**: it holds mesh, skeleton, movements, materials and textures in one file. FBX does too; OBJ and STL hold only the shape.

What no format carries has to be handed over separately: hairs, anything a shader draws, anything the program works out while it runs. Write it as plain float32 numbers, with a small `about.json` that says how many there are, in what order, in which units and axes. Millions of numbers go over in seconds this way.

**From a web page.** Serve the page with `receive.py` and let the page send its data back:

```
blender --background --factory-startup --python <skill>/scripts/receive.py -- --serve path/to/page --into source
```

Open `http://localhost:8125/` and run a few lines in the page's console. With three.js, `GLTFExporter` from its add-ons turns a scene into a GLB (look up how to call it in the version the page uses). For points:

```js
const points = new Float32Array(count * 6 * 3);   // hair after hair, point after point: x, y, z
// ... fill it with the same formula the page draws with ...
await fetch('/save/hair_points.bin', { method: 'POST', body: points.buffer });
await fetch('/save/about.json', { method: 'POST', body: JSON.stringify({ hairs: count, points: 6, units: 'm', up: 'z' }) });
```

In Blender: `np.fromfile('source/hair_points.bin', np.float32).reshape(-1, 6, 3)`.

Take the formula the program draws with, not a guess at it. Then compare counts on both sides before anything else.

## 2. Bring it over

First look, then bring it over:

```
blender --background --factory-startup --python <skill>/scripts/check_model.py -- --file source/thing.glb
blender --background --factory-startup --python <skill>/scripts/bring_over.py -- source/thing.glb --fps 30 --out blender/thing.blend
```

`check_model.py` says what is wrong with the file as it is. `bring_over.py` mends the three usual faults and saves a `.blend`. For anything beyond a quick look, do the same inside a build script (import `bring_over` from the skill, or copy `join_patches` and `complete` out of it), so that the whole way from the file to the finished model can be run again.

## 3. What usually breaks

**Movements at the wrong speed.** GLB stores seconds, Blender counts frames, and a new scene runs at 24. Movements written down at 30 then have their keys between the frames, and everything read frame by frame is slightly wrong. Set `scene.render.fps` before the file comes in. `check_model.py` notices.

**Movements that leave things out.** Exporters drop whatever does not move. In Blender the bone then stays where the movement before left it. A cat that stood up after lying on his side stood 17 cm beside his place. `complete()` gives every movement every curve.

**Patches that only touch.** Two kinds. Points that lie on top of each other, wherever the texture or the shading has a seam: merging them is enough. And a fine patch set into a coarse surface, whose points lie in the middle of the coarse edges: those edges need the extra points first. Neither can be seen until the shape changes, and then there is a black crack. `join_patches()` handles both. Two parts that belong apart (an eyelid lying on the skin) can be joined by mistake when they share open edges, so look at what was joined and keep such parts in objects of their own.

**Old shading.** A file brings the shading of its own shape along (custom normals). Once the shape has changed, remove it (`mesh.attributes.remove(mesh.attributes['custom_normal'])`), or shadows of the old shape stay on the new one.

**Stand-ins.** Programs that draw in real time fake a lot: hair as flat cards, eyes as painted balls, thickness as a picture. Find out which parts are stand-ins and build them properly rather than bringing them over.

**Points without a bone** stay behind when the model moves. `check_model.py` counts them.

**Extra things.** Blender's GLB import makes a ball to show the bones; `disable_bone_shape=True` keeps it out. Each movement also ends up on a track of its own, and they play over each other until the tracks are removed.

## 4. Units and axes

| | up | ahead | unit |
|---|---|---|---|
| Blender | z | -y | metre |
| GLB / glTF, three.js | y | z | metre (three.js: whatever the author chose) |
| Unity | y | z, left-handed | metre |
| Unreal | z | x, left-handed | centimetre |

Blender's importers turn a file by themselves. Raw numbers have to be turned by you: a place (x, y, z) with y up becomes (x, -z, y) in Blender. Write that once, as a function with a name, and use it everywhere.

Check three things after the first import: the size in centimetres, that it stands on the floor the right way up, and that a marking that is only on one side is on the correct side. A mirrored model looks fine until somebody who knows it sees it.

## 5. Compare it with the original

Here the camera is known. Take a picture in the old program with a camera whose place, direction and field of view you can read, set the same camera in Blender and put the two side by side. Do it before improving anything, so that you know whether a difference came from the move or from you.

Also compare counts: points, triangles, hairs, bones, movements, and the length of each movement in seconds.

## 6. Then make it better

A model made for the browser or a game saves on everything. In Blender there is room for real hair, clear corneas, rounded edges, a finer mesh where it matters. If there is a real thing behind the model, go on with `photos.md`: a model that has been fine for years can still be 20 % too long.

Change shapes with functions that fade out softly. Subdivide only where detail is needed: when cutting triangles into four, cut one side or all three of each triangle, never two, or a seam opens.

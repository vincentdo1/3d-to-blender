# Fur and hair

Real strands on the skin, one curve each. That is slower than cards but looks like fur from every side. 850,000 hairs of 6 points built in about ten seconds, gave a `.blend` of 105 MB, and drew at 1920 x 1200 in one to two minutes a picture on a current graphics card.

1. [Putting hairs on the skin](#1-putting-hairs-on-the-skin)
2. [Markings](#2-markings)
3. [Direction, length, bare places](#3-direction-length-bare-places)
4. [In other poses](#4-in-other-poses)
5. [How it is drawn](#5-how-it-is-drawn)
6. [Checks](#6-checks)

## 1. Putting hairs on the skin

```python
curves = bpy.data.hair_curves.new('Fur')
curves.add_curves([points_each] * count)
curves.attributes['position'].data.foreach_set('vector', points.astype(np.float32).ravel())
curves.surface, curves.surface_uv_map = skin, 'Hair roots'
```

Each hair also needs `surface_uv_coordinate` (a FLOAT2 on CURVE): where on the skin's UV map its root is. The skin needs a point attribute `rest_position`. Then the geometry node Deform Curves on Surface carries the fur along with the skin.

**Give the skin a second UV map for this alone, with a small cell for every triangle.** The usual map has mirrored and overlapping parts, and hairs then follow the wrong side. With n triangles use a square grid with ceil(sqrt(n)) cells a side, and keep the triangle inside its cell (from 0.1 to 0.9), so that neighbours never touch.

**Keep roots just inside their triangle.** Work out where the root lies in its triangle (three weights that add up to 1) and let no weight fall below 0.002. A root exactly on an edge is sometimes not found, and that hair stays behind in the air when the animal moves. It happened to 57 of 854,727.

If the shape of the skin changes later, move each hair by what the skin under its root moved (the same three weights). Do not look for the nearest skin again.

## 2. Markings

Decide the colour of a hair by where it is **seen**, about the middle of its length, and not by where it grows. Long hair reaches a centimetre past its root, so an edge painted by roots lies in the wrong place.

An edge between dark and light fur is a passage in single hairs. Give each hair the chance to be light that belongs to its place, throw the dice once for each hair with a fixed seed, and let a quarter of those in the passage be something in between. Measure how wide the passage is (`photos.md`, 7) and let it change along the edge. Let tufts keep together: one random number for each tuft, added to the place, makes the edge feathered instead of noisy.

The skin shows through where fur is short or fading, so colour the skin to match: pink under white, dark under black, and mixed where the hair is mixed.

## 3. Direction, length, bare places

- Short fur round a nose or an eye lies flat and runs away from it. Comb it by formula: away from the middle, along the skin, with a little lift that falls off toward the tip.
- Nothing may lie across bare leather. Work out the bare outline first, then cut each hair back at the first point that lies inside it. Cut at the dark part at once, and thin out over a softer edge with a random share for each hair.
- Fur needs a finest layer: a few thousand hairs of 1 to 2 mm round nose and eyelids. Without it the edge looks cut with scissors.
- Length decides the outline. Compare the outline with photos (`compare_photos.py`, third column) before anything else.

## 4. In other poses

Fur that was combed on a standing animal points up when it lies on its back. Work out for each hair which way is down now, seen from its skin, and turn the hair toward it, long hair more than short. Lay down on the floor whatever would go through it. All of that can be done in geometry nodes after the hairs have followed the skin.

A joint that rises too high under long fur throws a tuft of the other colour outward. If something flashes in a film, look at the skeleton first and not at the fur.

## 5. How it is drawn

- Cycles, Principled Hair (the Chiang model, coloured directly). White fur is bright because light goes through many hairs before it comes back, so raise the bounces (the cat was drawn with 28, in total and for transmission; Blender starts with 12).
- Black fur is not black: about 0.004 to 0.005 in linear values at the root, a little browner at the tip.
- For pictures, let each hair stand for three finer ones close together, made in the nodes for the render only. While editing show a quarter of the hairs.
- Curves drawn as `THICK` for close-ups. Radius 0.02 to 0.04 mm at the root, thinner toward the tip.
- Look at the skin without the fur now and then. Mistakes in shape hide under fur and come out in the outline.

## 6. Checks

Count the hairs against the source. Then, in every movement and at three moments of each, work out where each root should be from the skin and measure how far the hair's first point is from it: more than 2 mm is a lost hair. A few lost hairs in 800,000 cannot be seen in a test picture and will be seen in the film.

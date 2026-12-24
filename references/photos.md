# Matching a real thing from photos

1. [Which photos help](#1-which-photos-help)
2. [Looking](#2-looking)
3. [Marks: the same place on the model and in the photo](#3-marks)
4. [Solving the cameras and reading the report](#4-solving-the-cameras-and-reading-the-report)
5. [Comparing](#5-comparing)
6. [Markings, labels, patches](#6-markings-labels-patches)
7. [Soft edges and colours](#7-soft-edges-and-colours)
8. [Living things](#8-living-things)
9. [Traps](#9-traps)

## 1. Which photos help

Ask for: front, both sides, back, one from above, and close-ups of whatever makes the thing itself. Three or more that show the same places from well apart (30 degrees or more) are worth more than ten from the same spot, because depth can only be measured from the difference between views. Taken from further away and zoomed in, a photo bends the shape less. One real length, measured with a ruler, sets the size of everything.

Stills from a video are good for proportions and posture: stop where the thing stands still and is seen from the side.

Blender cannot read HEIC (iPhone). Ask for JPG, or for a screenshot of the photo.

## 2. Looking

Open each photo at full size. Then enlarge the parts with `crop_photo.py`, up to where the pixels show. Write a table: part, what the photos show, what the model has. Note the photo each entry comes from. Look for what is missing on the thing as well as for what is there.

Go by at least three photos for anything that matters. One photo has a shadow, a reflection or a bent-back hair that looks like shape.

## 3. Marks

A mark is a place that is the same spot on the thing in every photo: a corner, a screw, the tip of a nostril, the middle of a knob, the end of a printed line. Not a mark: the outline of anything round (it is another spot in every photo), the edge of a shadow, a reflection, the end of a tuft of hair.

- **How many:** 6 are the least that can show a wrong one. 10 to 15 in each photo make the measuring good.
- **Where:** spread over the whole thing and in depth. If all lie on the front, the distance of the camera is a guess.
- **On the model:** `mark('dial top left', place)` in the build script, worked out from the same numbers as the shape, so that the mark moves along when a number changes. For a rounded corner, mark the outermost point of the corner and read that same point off the photo; it lies a little inside the outline.
- **In the photo:** read them off with `crop_photo.py`. An error of 2 or 3 pixels is normal and does no harm, because there are more marks than needed.

Name marks so that nobody can mix up sides: "left as seen from the front" for things, "his left" for faces, and write down which.

## 4. Solving the cameras and reading the report

```
blender --background thing.blend --factory-startup --python-exit-code 1 --python <skill>/scripts/solve_camera.py -- match.json --measure
```

**Without `--measure`** each photo is solved by itself and the model is taken as true. Good for one photo, and for a quick look. The table shows how far each mark is off, and how far it would be off had it not been used; the second number points at a wrong mark best. But the camera bends itself to hide the model's mistakes: with a model whose sizes were 5 to 25 % off, single cameras came out up to 7 degrees wrong, and right to 1 degree when solved together.

**With `--measure`** all photos are solved together and the places may move. That gives:

- `SIZES`: each entry of `"sizes"`, on the model and on the real thing. Copy these into the build script.
- `PLACES`: how far each mark on the model has to move, along x, y and z, and how sure that is.
- `cameras.json`: the cameras, for the other scripts, and the real places.

What to expect: with 15 marks in each of 4 photos of 1600 pixels, read by eye, a radio 25 cm wide was measured to 1.5 mm in the middle and 3 mm at worst. The fit was under 1 mm; a fit is always better than the truth.

Lines that begin with `LOOK` say what to distrust, for example a mark that disagrees with the other photos, left and right mixed up, a distance that is hardly known, or too few marks for a real answer. Take the last one seriously: with 7 marks in 3 photos almost everything fits.

Then build with the new numbers and run it again. The moves should shrink to about what "sure to" says. Below that you are chasing your own reading errors.

If the photos do not agree with each other, the thing changed between them (see 8), or a mark is not the same spot everywhere.

## 5. Comparing

`compare_photos.py -- match.json` draws the model from each camera and sets the two side by side, cut to the same part. The third column lays the model's outline over the photo. That shows what no mark covers: how high a handle arches, how round a belly is.

Read it from large to small: outline, large parts, small parts, markings, colour. Write each difference down as a number and mend the largest one. Use `--at` to look closer at one place with more pixels.

Do not mend by turning the camera.

## 6. Markings, labels, patches

Trace the outline in each photo that shows it well (`crop_photo.py`, 30 to 40 places, in order round the edge), put the pixels under `"outlines"`, and run `trace_to_surface.py`. It throws the outline through the camera onto the model, averages the photos and says how far they lie apart. A few millimetres apart is normal; much more means that a camera or a mark is wrong.

In the build script, `inside(u, w, outline)` says how far a place lies inside, and `smooth(-s, s, inside(...))` paints it with an edge as soft as s. Paint on the finished shape. The surface has to be fine enough: the points about three times closer together than the smallest detail, or the edge turns ragged.

A picture on the thing (a label, a print) can also be cut out of the photo, straightened, and laid on as a texture. Use that when it holds text.

## 7. Soft edges and colours

People notice a hard edge where the real one is soft. Measure how wide the passage is: go straight across the edge in the photo and note where the brightness has fallen to 80 % and to 20 %. Do it every few millimetres along the edge, since it changes along the way.

Photos lie about colour. Compare within one photo (this white against that white, this dark against the shadow beside it), and use something neutral in the picture to judge its tint. Black is hardly ever black: dark fur, rubber and paint still throw back a little light, often with a tint of brown or blue. Set the colours last, under light like that in the photo.

## 8. Living things

They change shape between photos, so solve one stiff part at a time. A head is stiff: eyes, nostrils and the corners of the nose serve as marks, but not the mouth or the ears. For the body use stills from a video in which it stands still, and let the feet be free, because they are never twice in the same place.

Proportions are what people see first and name last. Measure length against height, head against body, eye distance against head, before any detail.

Ask for one real distance as the scale. If there is none, take one that differs little from one animal to the next, such as the distance between the eyes, and say that it is assumed.

## 9. Traps

- **The picture you see is not the photo you measure.** Large photos are shrunk before they are shown to you. Read places only off `crop_photo.py`, whose numbers are those of the original.
- **Photos stored on their side.** Phones note which way up a photo belongs; Blender ignores the note. The scripts here turn the photo upright, your own code has to do it too.
- **A cut photo has lost its middle.** Say `"cropped": true`, or the camera comes out tilted.
- **Mirrors.** Selfies are often mirror images. A mole or a parting on the wrong side gives it away, and `solve_camera.py` says so when the marks would fit in a mirror.
- **Close-ups bend.** From 15 cm away a nose looks far larger than it is. That is no reason to avoid close-ups, since the solver takes the distance into account, but never compare proportions in them by eye.

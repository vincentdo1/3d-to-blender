# 3D to Blender

A skill for [Claude Code](https://code.claude.com/docs) that rebuilds a real thing in Blender from photos, or brings over a 3D model that already exists, and keeps measuring until the two match.

![Photos of a radio on the left, the model built from them in the middle, its outline laid over the photo on the right](docs/radio.jpg)

*Left: photos. Middle: the model that was built from them. Right: the outline of the model, in red, on the photo. The "photos" are of a test radio whose sizes were kept secret. Measured from marks read off by eye, 25 cm wide, it came out right to about 1.5 mm, and to 3 mm at worst.*

## What it does

A model that looks right is often wrong, and it looks most right when it is compared through a guessed camera. So this skill does not guess:

1. Claude builds the thing by script, so every change can be repeated.
2. It marks places on the model and finds the same places in your photos.
3. From those it works out where each photo was taken from, and how large the real thing is, part by part.
4. It draws the model from that very spot, puts it beside your photo, mends the largest difference and starts again.

It also brings models over from web pages, three.js, GLB, FBX and OBJ, and mends what usually breaks on the way: movements at the wrong speed, cracks between patches, poses left over from another movement. And it knows how to put real fur on an animal.

It was learned the hard way, by rebuilding somebody's own cat.

## Install

You need [Blender](https://www.blender.org/download/) 5. Everything else runs in the Python that comes with it.

Put this folder into your Claude skills folder:

```
git clone https://github.com/vincentdo1/3d-to-blender ~/.claude/skills/3d-to-blender
```

On Windows that is `C:\Users\<you>\.claude\skills\3d-to-blender`. Claude finds it in the next chat.

## Use

Just ask, for example:

- "Model my cat in Blender from these photos."
- "Here are four pictures of my radio, it is 25 cm wide. Build it in Blender so that it really looks the same."
- "Bring this GLB from my website into Blender and check that nothing broke."
- "The nose is still too long. Look at the photos again."

What helps most: photos from several sides, close-ups of what matters to you, and one real length.

## What is in here

| | |
|---|---|
| `SKILL.md` | what Claude reads first: the way of working |
| `references/` | more on photos, existing models, fur, movement and Blender itself |
| `scripts/` | the tools: find the camera, measure, compare, trace, bring over, check |
| `assets/build_template.py` | a small finished example to start from, the radio |
| `evals/` | two test cases with their answers |
| `tests/test_tools.py` | tries the tools on cases whose answer is known; run it after changing one |

Every tool can be used without Claude too: `blender --background --python scripts/solve_camera.py -- --help`.

## Good to know

- Tested with Blender 5.2 on Windows. macOS and Linux should work, but have not been tried.
- Your photos stay on your computer. The skill keeps them, and pictures made from them, out of the project folder.

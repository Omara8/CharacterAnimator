# Puppet specification

A puppet is a folder of transparent pictures plus one file, `rig.json`, that says where each picture sits, how the parts move, and which pictures swap in for each expression, hand pose and mouth shape. The renderer and the animation director read only this folder, so the same puppet works on any computer, and nothing in the tool assumes a particular character.

Check a puppet at any time:

```
characteranimator puppet check puppets/<name>
```

It reports **errors** (the puppet cannot be used) and **warnings** (it works, with a caveat), and exits non-zero only when there is an error.

## Folder layout

```
puppets/<name>/
  rig.json
  <any folders you like>/<picture>.png
```

Folder and picture names are free. `rig.json` names every picture by its path inside the folder.

## Pictures

| Rule | Detail |
|---|---|
| Format | Transparent PNG. A picture with no transparency at all is an error: remove its background first (`characteranimator puppet key`) |
| One canvas | Every picture is placed on one shared canvas by its `x` and `y` (the position of its top-left corner). Pictures cut from the same full-body images line up exactly, so swapping one for another never shifts anything |
| Canvas size | A full body: at least 896 x 1200. An upper body (`"body": "upper"`): at least 896 x 896. Smaller is an error unless you check with `--allow-small`, which turns it into a warning |
| Sharpness | The figure's height in the pictures should be at least its drawn height in the video (90% of the frame height by default). If it is not, the renderer stretches the pictures and the result is soft: `puppet check` warns and prints both heights and the scale factor. Twice the drawn height is comfortable for rotation and blending |
| Never resize one picture alone | Any resize applies to the whole set by the same factor |

## rig.json

```json
{
  "canvas": {"width": 896, "height": 1200},
  "roles": {"head": "head", "torso": "torso", "back_layer": "back",
            "arm_upper_L": "arm_upper_L", "arm_lower_L": "arm_lower_L", "hand_L": "hand_L"},
  "nodes": {
    "torso": {"parent": null, "pivot": [447, 1180]},
    "head":  {"parent": "torso", "pivot": [447, 250]}
  },
  "sprites": {
    "torso_legs": {"image": "body/torso_legs.png", "x": 242, "y": 167, "node": "torso", "z": 20},
    "head_smug_closed": {"image": "heads/head_smug_closed.png", "x": 340, "y": 42, "node": "head", "z": 50}
  },
  "fixed": ["torso_legs"],
  "parameters": {
    "head_tilt": {"node": "head", "type": "rotate", "range": [-9, 9]},
    "breath": {"node": "torso", "type": "scale_y", "range": [0.99, 1.02], "default": 1.0}
  },
  "expressions": {
    "smug": {"heads": {"closed": "head_smug_closed", "medium": "head_smug_medium", "wide": "head_smug_wide"}}
  },
  "hand_poses": {"fist": {"L": "hand_fist_L", "R": "hand_fist_R"}},
  "poses": {
    "base":  {"expression": "base", "hand_L": "relaxed", "hand_R": "relaxed"},
    "smug":  {"expression": "smug", "hand_L": "fist", "hand_R": "relaxed", "params": {"head_tilt": 5}}
  },
  "blink_sprite": "eyes_closed",
  "mouth_values": {}
}
```

### Parts of the file

| Key | Meaning |
|---|---|
| `body` | `"full"` (the default) is a whole figure, drawn 90% of the frame high with a 5% gap under it. `"upper"` is a figure cut off at the bottom (shoulders up, or down to the waist). It is drawn the full frame height, sitting on the bottom edge, so the cut is never visible. In `config.yaml`, `output: {character_height, bottom_margin, anchor_x}` override either default for any body, to put a small bust in a corner of the frame, for example |
| `canvas` | The size of the shared canvas the pictures are placed on |
| `nodes` | The skeleton. A node moves as one; its children follow it. `pivot` is the point it turns and scales about, in canvas coordinates. A node with `parent: null` is a root |
| `roles` | Which node plays each role the director understands. **Required: `head` and `torso`.** Optional: `back_layer`, `arm_upper_L/R`, `arm_lower_L/R`, `hand_L/R`. The director binds to roles, never to names, and skips any motion whose role is missing |
| `sprites` | Every picture: its file, its position, the node it is attached to, and `z` (higher draws on top). A sprite may have `"mesh": [columns, rows]` so it can bend, and `"tint"` (0 to 1) to draw it darker, for a layer such as a cape's back that should read as the shaded inside when it shows beside the body |
| `fixed` | Sprites that are always drawn (body, arms, cape) |
| `parameters` | The numbers that move nodes, each with a `range` and a `default`. Types: `rotate` (degrees), `translate_x` and `translate_y` (canvas pixels), `scale_x` and `scale_y` (a factor), `sway` (bends a node's meshed sprites sideways, more toward the bottom; every sprite on that node needs a mesh). `"flip": true` reverses a parameter's direction, so a left and a right limb can share one convention (for example: shoulder positive = outward, elbow and wrist positive = bend toward the body, on both sides). Scales cannot be flipped |
| `expressions` | For each expression, one **full head picture** per mouth state, each with its own mouth. **A `closed` state and at least one open state are required** |
| `hand_poses` | Hand pictures for each side (`L`, `R`) per named hand pose |
| `poses` | Each pose names an expression, optional hand poses and parameter values. **`base` is required.** Pose names are the tags allowed in a script |
| `blink_sprite` | A patch drawn over the eyes while blinking. Optional |
| `mouth_values` | Optional overrides of the openness value of a mouth state |

Every part of the puppet beyond `head` and `torso` is optional. A missing feature is skipped by the director and the director report says so.

## Mouth states and `mouth_open`

The director produces one number per frame, `mouth_open`, from 0 (closed) to 1 (widest). The states of an expression are spread over that range by their order, with `closed` first:

| States | Values |
|---|---|
| closed + one open state | 0, 1 |
| closed, medium, wide | 0, 0.5, 1 |
| closed, small, medium, wide | 0, 0.33, 0.66, 1 |

More states follow in equal steps. A puppet can override any value with `mouth_values`. The renderer shows the **one** head picture whose state is nearest `mouth_open`. It never blends two mouth pictures, because a blend shows two mouths at once. The director holds each state a minimum of two frames and only changes it once the value is clearly past the halfway point, so the mouth does not flicker.

`puppet check` fails a rig if an expression has no `closed` state or no open state.

## Poses and script tags

A script tags words with a pose: `[smug] but honestly? Brilliant.` The tag applies from its first word until the next tag. Text before the first tag uses `base`. A tag that is not one of the puppet's poses stops the run with the list of valid ones.

## A face-only avatar

An upper-body puppet needs no arms, hands or cape: leave those roles, nodes, sprites and `hand_poses` out and the director skips their motion. To keep everything but the face still, turn the life layer off in `config.yaml`:

```yaml
director:
  head_motion: 0    # nods, speech bob, tilt, sway
  torso_motion: 0   # weight shift, breathing
```

Each of `head_motion`, `torso_motion`, `arm_motion` and `cape_motion` is a strength: 1 is the designed amount, 0 holds that part still, above 1 exaggerates it. The mouth, blinks and expressions are never affected. A pose tag still moves whatever its `params` name, so a face-only puppet simply leaves `params` out of its poses.

## Smallest valid puppet

A `torso` node and a `head` node, one `fixed` sprite for the body, and one expression with a `closed` head and one open head. Everything else may be left out.

## Checks `puppet check` makes

- `rig.json` exists and every reference in it points at something that exists.
- Every picture exists and has transparency.
- The canvas is at least the minimum for the puppet's `body` (or `--allow-small`).
- No picture reaches outside the canvas.
- The figure is sharp enough for the output size (warning, with the numbers).
- Every sprite is used by something (warning).

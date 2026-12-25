# What your 3D character needs

CharacterAnimator can use any 3D person saved as **one `.glb` file**. It does not matter which
program made it, how big it is, or which way it faces. This page is a checklist: the more boxes your
character ticks, the better it will move and talk.

Test a file at any time: add it on the Characters screen of the app. It tells you what is missing and how to
fix it. With the app from the source code you can also type:

```
characteranimator character check my_character.glb
```

## Must have

Without these the character cannot be used, or is drawn wrong.

- [ ] **One `.glb` file** (binary glTF 2.0) with the pictures (textures) inside it, not beside it. A
      `.gltf`, `.fbx`, `.obj` or `.blend` file has to be exported as `.glb` first. A `.vrm` file is
      a `.glb` inside: change the end of its name.
- [ ] **No compression.** Turn off "Draco", "Meshopt" and "KTX2 / Basis" when exporting.
- [ ] **Pictures as PNG, JPEG or WebP**, placed with the first UV map.
- [ ] **Surfaces made of triangles**, attached to the bones ("skinned"). Each point follows its four
      strongest bones; more are left out.
- [ ] **A person's body:** one head, two arms, two legs. Animals and robots with other shapes do not
      work.
- [ ] **A skeleton (rig)** that the surface is attached to, with at least these bones:

| Part | Bones |
|---|---|
| Middle | hips, at least one spine bone, head |
| Each arm | upper arm, lower arm, hand |
| Each leg | upper leg, lower leg, foot |

- [ ] **Bone names in a common style.** Mixamo, VRM (VRoid and most VTuber models), Unity, Unreal,
      Blender Rigify, 3ds Max Biped, Character Creator and Daz names are recognised. If you name
      them yourself, use `Hips`, `Spine`, `Head`, `LeftUpperArm`, `LeftLowerArm`, `LeftHand`,
      `LeftUpperLeg`, `LeftLowerLeg`, `LeftFoot`, and the same with `Right`.
- [ ] **Left means the character's own left**, not the viewer's.

What the app uses of a material, and what it leaves out:

| Used | Left out |
|---|---|
| Base colour and its picture, normal map, glow (emissive) picture, "unlit", double-sided, "mask" cut-outs | Metal and roughness, shadow (occlusion) pictures, colours painted on the points, half see-through surfaces |

## For a face that talks

- [ ] **Mouth shapes** (also called shape keys, blend shapes or morph targets). Any one of these
      sets is enough. The first gives the best lip sync:

| Set | Names |
|---|---|
| Made for this app | `mouth_A` to `mouth_H`, described below |
| Speech shapes | `viseme_PP`, `viseme_FF`, `viseme_SS`, `viseme_nn`, `viseme_aa`, `viseme_E`, `viseme_O`, `viseme_U` (or `vrc.v_aa` and so on) |
| Face tracking (ARKit) | `jawOpen`, `mouthClose`, `mouthFunnel`, `mouthPucker`, `mouthStretchLeft`, `mouthStretchRight`, `mouthLowerDownLeft`, `mouthLowerDownRight`, `mouthPressLeft`, `mouthPressRight`, `mouthRollLower` |
| VRM | the presets `aa`, `ih`, `ou`, `ee`, `oh` |

- [ ] If there are no mouth shapes, a **jaw bone** called `Jaw`. The mouth then only opens and
      closes.
- [ ] **Blinking:** `eyeBlinkLeft` and `eyeBlinkRight`.
- [ ] **Feelings:** `mouthSmileLeft/Right`, `mouthFrownLeft/Right`, `browInnerUp`,
      `browDownLeft/Right`, `browOuterUpLeft/Right`, `eyeWideLeft/Right`, `eyeSquintLeft/Right`,
      `cheekSquintLeft/Right`, `noseSneerLeft/Right`.
- [ ] **An inside of the mouth:** teeth, tongue and a dark back wall, so an open mouth is not a hole.
- [ ] **A neutral face** when every shape is at zero: mouth closed, eyes open. Do not paint a smile,
      a frown or open lips into the texture, because it stays there whatever the character feels.

The eight mouth shapes made for this app:

| Name | Sound | What the mouth does |
|---|---|---|
| `mouth_A` | m, b, p | lips pressed together |
| `mouth_B` | s, t, k, ee | slightly open, teeth almost together |
| `mouth_C` | e as in "bed" | open |
| `mouth_D` | a as in "father" | wide open |
| `mouth_E` | er, o as in "off" | a bit rounded |
| `mouth_F` | oo, w | small and puckered |
| `mouth_G` | f, v | upper teeth on the lower lip |
| `mouth_H` | l | open, tongue raised behind the upper teeth |

## For a body that acts

- [ ] **Finger bones:** three per finger (`LeftIndex1`, `LeftIndex2`, `LeftIndex3`, then `Middle`,
      `Ring`, `Little`, `Thumb`). Without them the hands cannot point, count or make a fist.
- [ ] **Eye bones** in the middle of each eye (`LeftEye`, `RightEye`), so the eyes can look around.
- [ ] **Shoulder bones** (`LeftShoulder`, `RightShoulder`), for shrugs and raised arms.
- [ ] **A neck bone** and **three spine bones** (`Spine`, `Chest`, `UpperChest`), for smooth bending.
- [ ] **Toe bones** (`LeftToes`, `RightToes`), for natural steps.
- [ ] **Twist bones** (`LeftUpperArmTwist`, `LeftLowerArmTwist`): optional. They stop sleeves and
      wrists from pinching when the arm turns.

## For cloth and hair that swing

- [ ] **Rows of two or more bones** along each loose part: coat tails, a cape, a skirt, a tie, long
      hair. Attach the first bone to the body part it hangs from (hips, chest or head). Any names
      work. For hair, avoid face words such as "eye" or "lip", and make each row at least 6% of
      the character's height from its first bone to its last: 11 cm on a person of 1.80 m. Shorter
      rows on the head stay still.
- [ ] A coat or skirt needs several rows around the body, at least six, with four bones each.
- [ ] Parts without such bones simply move with the body.

## How to save it

- [ ] **Standing straight**, looking ahead, feet flat and slightly apart, legs straight.
- [ ] **Arms away from the body**, straight out to the sides or halfway down. Fingers straight and
      slightly apart.
- [ ] **Saved in that pose**, not in the middle of a movement.
- [ ] **Clothes and hands do not touch** in that pose, or they will stick together when they move.
- [ ] **Smooth weights** at the shoulders, elbows, hips and knees.

## To look sharp at 1080p

- [ ] A face texture of 2048 x 2048 or larger. The rest can be smaller.
- [ ] 30,000 to 300,000 points in total. More works, but videos take longer to make.
- [ ] Flat, evenly lit textures. Shadows painted into the texture fight with the app's lights.
- [ ] Optional: a "normal map" on the clothes, for stitches and leather grain that catch the light.
- [ ] Hair, feathers and lace with see-through textures: export as "mask" (cut-out). Half
      see-through glass is not supported and is drawn solid.

## Animations of its own (optional)

The app moves any character by itself. Animations saved inside the `.glb` file are used as well:

- [ ] **An idle**: an animation with "idle" or "breath" in its name plays all the time, under
      everything the character does. The app keeps standing and walking on the legs. If it moves the
      chest, the app stops its own breathing.
- [ ] **Anything else**, such as a dance or a bow, becomes a move with the name of the animation:
      `Big_Bow` is `[big bow]` in a script, a card in the lists of moves, and a live move. With the
      same name as a move of the app, the one in the file is used.
- [ ] They play **on the spot**: distance covered on the floor is left out.
- [ ] Face shapes in an animation are used too, together with the talking. An idle leaves the face
      to the app.

## Where people get such a character

You can make the character in any program, have someone make it, or have an AI build it. If a program
or service gives you only the body, these are the usual gaps, in this order: face shapes, finger
bones, eye bones, loose cloth bones. Paste this checklist into your request, so nothing is
forgotten.

**Check the licence** of any character you did not make. Write the maker's name in the character's
credits and the app gives you a line to paste under your video.

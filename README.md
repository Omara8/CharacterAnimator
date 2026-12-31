<p align="center">
  <img src="docs/images/icon.png" width="128" alt="The CharacterAnimator icon: someone behind a mask, with a voice signal">
</p>

<h1 align="center">CharacterAnimator</h1>

<p align="center">
  Give it a 3D character and a script or a recording, and it makes a video in which the character<br>
  says it with matching lips and acts it out with its whole body.
</p>

<h2 id="download" align="center">Download</h2>

<p align="center">
  <a href="https://github.com/Omara8/CharacterAnimator/releases/latest/download/CharacterAnimator-Windows.exe"><img src="docs/images/download-windows.svg" height="64" alt="Download for Windows"></a>
  <a href="https://github.com/Omara8/CharacterAnimator/releases/latest/download/CharacterAnimator-macOS.dmg"><img src="docs/images/download-macos.svg" height="64" alt="Download for macOS (beta)"></a>
  <a href="https://github.com/Omara8/CharacterAnimator/releases/latest/download/CharacterAnimator-Linux.AppImage"><img src="docs/images/download-linux.svg" height="64" alt="Download for Linux (beta)"></a>
</p>

<p align="center"><b>Windows</b> is the full version. <b>macOS and Linux are beta</b>, and do not have the live character yet.</p>

<p align="center">Free and open source. The programs are not signed: <a href="#opening-it-the-first-time">how to open them</a>.</p>

<p align="center">
  <a href="samples/sample_boy_demo.mp4"><img src="docs/images/demo.gif" width="400" alt="The sample character waves and explains something, with matching lips and gestures"></a><br>
  <a href="samples/sample_boy_demo.mp4">Watch it with sound</a>
</p>

## How it works

1. **Add your character.** Any person with a skeleton, saved as a `.glb` file.
   [What your character needs](#what-your-character-needs)
2. **Give it words.** Drop in a recording of your voice, or write a script and let the app speak it in a
   voice copied from a short sound file. A voice preset can turn it into a giant, a robot or an old radio.
3. **Choose how it is filmed.** Full body or torso; from the front or from the side, like a streamer; with a
   still or a moving camera; on a transparent, green or blue background.
4. **Press Make.** The app hears the words, moves the lips, picks gestures that fit the meaning, and films it.

**Several characters can talk to each other.** Write one script with a name before each line, and say who cuts whom
off. Every character becomes a layer of its own, ready to be cut together in your video editor.
[More about it](docs/TECHNICAL.md#several-characters-in-one-video)

**A transparent video is made for editing.** The picture is `avatar.mov`, and the voice is a `.wav` file in the same
folder; start them at the same moment, or let the app put the sound inside the video. Green and blue videos are finished videos with the voice inside.
[More about it](docs/TECHNICAL.md#use-the-character-in-your-own-video)

You can take over any moment by writing a mood or a move into the script: `[smug] But honestly? Brilliant.`

<!-- SCREENSHOTS, with the sample character: the script, the style and a finished video, as
docs/images/script.png, docs/images/style.png and docs/images/finished.png:
| Write | Choose | Watch |
|---|---|---|
| ![The script with moods and moves](docs/images/script.png) | ![The camera and the background](docs/images/style.png) | ![A finished video](docs/images/finished.png) |
-->

**On Windows there is also a live character.** It talks and moves along with your microphone in Streamlabs
or OBS, without any AI. Your voice goes there too, with a voice preset if you like, and hotkeys steer it all
while you play. [More about it](docs/TECHNICAL.md#live)

### Your face from a camera

The live character can also copy you: face, body, arms, hands and legs, whatever the camera sees. On the **Live** screen, under **Your camera**, choose a webcam or an Android phone and press **Start copying me**:

- **Webcam:** choose it from the list. Nothing else is needed.
- **Android phone:** any phone with Android 12 or newer, connected with a USB cable. Nothing is installed on
  it. The app shows step by step how to allow the connection.

The app offers the downloads it needs right there: about 27 MB for the tracking, 1 MB more for a phone, and 8 MB
if this PC cannot talk to Android phones yet. Your picture stays on your PC and is never recorded.
[More about it](docs/TECHNICAL.md#your-face-from-a-camera)

## Try it with the sample character

No character yet? The [samples](samples) folder has one, with a voice and a script. Download
[`sample_boy.glb`](samples/sample_boy.glb), add it on the **Characters** screen, and make your first video.
[Step by step](samples/README.md)

## What your character needs

One `.glb` file of a person. Any 3D program can make it; its size and the way it faces do not matter.

**To load at all:**

| | |
|---|---|
| **File** | Binary glTF 2.0 (`.glb`) with the textures inside, as PNG, JPEG or WebP |
| **Compression** | None: turn off Draco, Meshopt and KTX2 when exporting |
| **Skeleton** | Hips, a spine bone and a head; an upper arm, lower arm and hand on each side; an upper leg, lower leg and foot on each side |
| **Bone names** | Those of Mixamo, VRM, Unity, Unreal, Rigify, 3ds Max Biped, Character Creator or Daz, or `Hips`, `Spine`, `Head`, `LeftUpperArm` and so on |
| **Pose** | Standing straight, arms away from the body, face neutral with the mouth closed |

**To talk and act well:**

| | |
|---|---|
| **Lip sync** | Mouth shapes: `mouth_A` to `mouth_H`, or `viseme_...`, ARKit or VRM names. With only a `Jaw` bone the mouth just opens and closes |
| **Face** | `eyeBlinkLeft` and `eyeBlinkRight`, and the ARKit names for smile, frown and eyebrows |
| **Hands and eyes** | Three bones in each finger, and one bone in the middle of each eye |

Add the file on the **Characters** screen: the app says what is missing and how to fix it.
[The full checklist](docs/3D_CHARACTER_GUIDE.md), which you can also give to whoever makes the character.

## What you need

| | |
|---|---|
| **Computer** | Windows 10 or 11 (64-bit), macOS 14 or newer with an Apple chip, or 64-bit Linux from about 2022 on |
| **Graphics card** | Any with OpenGL 3.3 draws the character. For voices from a script: an NVIDIA card with at least 6 GB of VRAM; with about 8.5 GB it speaks several lines at once |
| **Phone, if you want one as a camera** | Android 12 or newer, with a USB cable |
| **Disk space** | About 2 GB. With voices from a script about 15 GB (8 GB on a Mac) |
| **Internet** | Only for the downloads |

On its first start the app shows what is missing, with its size and licence, and downloads it **when you
agree**: about 0.7 GB to make videos from your own recordings, and about 8 GB more to make voices from a
script. You can skip this: the app offers each download again at the step that needs it. You can also [get everything by hand](REQUIREMENTS.md#by-hand).

> **macOS and Linux are beta.** The app is made and tested on Windows with an NVIDIA card. The versions for
> macOS and Linux are built and checked automatically, but hardly anybody has used them yet. The live
> character is not in them. Please [say what does not work](https://github.com/Omara8/CharacterAnimator/issues).

## Opening it the first time

The programs are not signed, because the certificates for that cost money every year. Your system will warn
you that it does not know who made them. Only go on if you downloaded the file from this page.

- **Windows:** in the blue window, choose **More info**, then **Run anyway**. Smart App Control in Windows 11
  may block it altogether.
- **macOS:** drag the app to Applications and open it. After the warning, go to **System Settings > Privacy &
  Security**, scroll down and choose **Open Anyway**.
- **Linux:** allow the file to run (`chmod +x CharacterAnimator-Linux.AppImage`), then open it.

`SHA256SUMS.txt`, beside the downloads on the
[release page](https://github.com/Omara8/CharacterAnimator/releases/latest), has the fingerprint of each file.

## Your files stay with you

Everything runs on your own computer: your voice, scripts, characters and videos are never sent anywhere.
There is no account and no paid service. The app goes online only to download what you agreed to, or to look
for updates when you ask.

Removing the program leaves your videos, characters, settings and AI models where they are.

## Licences

CharacterAnimator is open source under the [MIT licence](LICENSE). The voice models are made by others and have
their own:

| Voice model | Speaks | Videos that earn money |
|---|---|---|
| **Qwen3-TTS 1.7B**, the standard one | 10 languages: Chinese, English, French, German, Italian, Japanese, Korean, Portuguese, Russian and Spanish | Allowed (Apache 2.0) |
| **OmniVoice**, if you want it | Many more languages | **Not allowed**, and that includes videos with adverts (CC-BY-NC) |

Copy a voice only when it is yours or its owner agrees. Your character has a licence too: check that it
allows what you plan to do.

## More

- [How everything works, in detail](docs/TECHNICAL.md): styles, DaVinci Resolve, typed commands, settings
- [What your 3D character needs](docs/3D_CHARACTER_GUIDE.md), and [2D characters made of pictures](docs/PUPPET_SPEC.md)
- [Requirements, and the licence of every part](REQUIREMENTS.md)
- [Run it from the source code](docs/TECHNICAL.md#from-the-source-code), or [build the downloads](packaging/README.md)

# How CharacterAnimator works, in detail

The short version, with the downloads, is the [README](../README.md).

Give it a 3D character and something to say. It makes a video in which the character speaks with
matching lips, acts out what is said with its whole body, looks at the camera and walks around. It
runs on your own computer, offline, with no paid service, and is open source (MIT). Only the
downloads and the search for their updates, which you start yourself, use the internet.

**What goes in:** a rigged `.glb` character, plus one of these:

- a **recording** of your voice. The words are worked out for you, so no script is needed;
- a **script**, spoken by the app's own voice engine in a voice copied from a short sound file. This
  needs the engine and a voice model in the [folder for AI models](#the-folder-for-ai-models), which the
  app can download for you.

**What comes out** depends on the background you choose:

| Background | Result |
|---|---|
| Transparent | `avatar.mov`: the character with nothing behind it, to lay over your own footage. It has no sound; the voice is `voice.wav` beside it |
| Green screen or blue screen | `video.mp4`: a finished video on that plain colour, with the voice |

**How it is filmed** is a separate choice, the same for videos and [live](#live):

| Choice | Means |
|---|---|
| Body | Full body, or torso only: from the chest up, feet still |
| Camera | Where it stands: straight ahead or round to either side, its height, and how close it is |
| Camera movement | Still; gentle, which floats about slowly; or dynamic. Dynamic cuts between angles in a video and glides between them live |
| Looks at | The camera; or a screen straight ahead, like a streamer whose camera stands at the side, with short looks into the camera |
| Microphone | One on an arm in front of the character, who then stays on the spot |

The character can also stand in a small box in one of the four corners.

Flat 2D characters made of layered pictures work as well, without the choices for the camera, see [PUPPET_SPEC.md](PUPPET_SPEC.md).

**Status:** Windows with an NVIDIA graphics card is the tested system. AMD cards, macOS and Linux are
beta: they have been tried little or not at all.

## Install

Most people take the program from the [README](../README.md#download). It keeps its files here:

| | Windows | macOS | Linux |
|---|---|---|---|
| Settings, characters, FFmpeg, Rhubarb and AI models | `%LOCALAPPDATA%\CharacterAnimator` | `~/Library/Application Support/CharacterAnimator` | `~/.local/share/CharacterAnimator` |
| Videos | `CharacterAnimator` in your videos folder | `CharacterAnimator` in Movies | `CharacterAnimator` in your videos folder |

Updating or removing the program leaves both alone. The folders for videos and for AI models can be
changed in Settings.

### From the source code

Everything is then in the project folder instead: `config.yaml`, `puppets`, `videos`, `bin` and
`AI Models`. The typed commands on this page need this way of installing.

- **Windows:** install [Python 3.13, 64-bit](https://www.python.org/downloads/windows/), then double-click
  `installer/install.cmd`. It asks before it downloads about 230 MB of libraries, and makes shortcuts. No
  administrator rights are needed. More in [installer/README.md](../installer/README.md).
- **Developers, on every system:** with [`uv`](https://docs.astral.sh/uv/), run `uv sync --extra window`,
  then `uv run python -m characteranimator.window` to open the app and `uv run characteranimator doctor` to
  check the computer. On Windows, `uv run python -m characteranimator.programs` makes
  `.venv\program\CharacterAnimator.exe`, which opens the app too and is needed for the live character.

How the three downloads are built and published is in [packaging/README.md](../packaging/README.md).

## What the app downloads

On its first start, at the step of a video that needs it, and in Settings, the app shows what is missing, how large it is and under which
licence. **It downloads only what you agree to**, compares every file with a known fingerprint, and goes on
where it stopped when a download is interrupted.

| Item | For | Needed |
|---|---|---|
| FFmpeg, Rhubarb and a speech model | Making any video | Yes |
| The voice engine and a voice model | A voice from a script | Only without a recording |
| Face tracking, 14 MB | The live character copies your face | Only with a camera |
| Phone camera, 1 MB, and the Android link, 8 MB | An Android phone as that camera | Only with a phone. The link is not needed when Android Studio is there |

You can also [get all of it by hand](../REQUIREMENTS.md#by-hand). 3D characters are always yours to bring.

## The folder for AI models

The voice engine and all speech and voice models are in one folder. Choose it in Settings > "Folder and
size" > "Where the AI models are", or with `ai_folder` in `config.yaml`. It can be anywhere. When none is
chosen, it is `AI Models` beside `config.yaml`, which is also where a relative path starts.

| In it | Holds |
|---|---|
| `engine\` | The voice engine, which all voice models share: a Python 3.11 of its own with PyTorch. It is separate because its packages do not fit the app's |
| `qwen3-tts-1.7b\` | The standard voice model, which speaks your script. `helper\` in it holds the Python packages that only this model needs |
| `omnivoice\` | Another voice model, also with its own `helper\` |
| `faster-whisper-large-v3\` | A speech model for faster-whisper, which hears the words. Any other one also gets a folder of its own |
| `mediapipe-face\` | Face tracking: the model `face_landmarker.task`, and its Python packages in `helper\`. They run in the app's own Python |
| `phone-camera\` | `scrcpy-server`, which runs on the phone while its camera is used |
| `adb\` | Google's link to Android phones, `adb.exe` |
| `cache\` | May be made by the engine's libraries for their own files |

To move it, close the app, move the whole folder yourself, then open the app and choose it in Settings.

The app starts the engine without a window when there is text to speak, and closes it afterwards. The
engine uses no other program and no network port, and never downloads anything: that is only done by the
app itself, when you ask for it. Without the engine your own recordings work as always.

## Temporary files

Work files are in the system's temporary folder, under names that start with `characteranimator-`, and are
removed as soon as they are not needed. If the app or the PC stopped before that, the app removes them the
next time it starts, once they are a day old. The same goes for half-written files (`.tmp-...`,
`.coming-...`) among the characters and videos. Of the checkpoints of each step the last 10 replaced ones
are kept. Nothing in `.trash` is ever deleted by the app, and a stopped download stays so that it can go on.

## The window

| Screen | For |
|---|---|
| Videos | Make, open, play and delete videos |
| One video | Six steps, which can be opened in any order; the first three get a tick when they are complete. **Character**: choose one or add it. **Voice**: drop a recording, or choose the voice that reads the script. **Script**: write it and pick moods and moves from pictures. **Look**: the style, the corner, how much to show, the background, walking, and another take. **Preview**: a small, fast version to look at first. **Make**: what is still missing, with the way to it; then every step with its progress, Stop, and Play |
| Characters | Add a `.glb` and see what it can and cannot do |
| Live | Starts and steers the [live character](#live), which talks and moves along with a recording or a microphone as it is heard |
| Health Check | What this computer needs, what was found, and how to fix the rest |

Also in the window:

- **Settings**: the voice, folders, AI models with their downloads and updates, programs and defaults for
  every video.
- **Carry on after a stop**: filming a 3D character goes on from where it was stopped.
- **Deleted**: bring back deleted videos and characters.
- **Check these words**: correct words that were heard badly in a recording.
- **Make a 2D puppet**: from pictures that each hold one body part, then drag its joints in place.

## Live

**Only on Windows.** The live character is a background service of CharacterAnimator. It opens no window: it hands its
picture, 1920 by 1080 and see-through, to Streamlabs or OBS through [Spout](https://spout.zeal.co). Start
it on the Live screen or from outside; it is the same one, and only one runs at a time. It listens to
your microphone from the start: the Mic/Aux of Streamlabs while that is open, otherwise the one chosen
on the Live screen. It goes on when you leave the screen or close the app, until you press Stop.

On the Live screen you choose the character, no background or a green one, and what it listens to: a
recording, or a microphone from the list. Keys 1 to 9 play nine moves, all other moves can be searched
by picture, and a mood can be picked at any time. The screen also shows what was changed from outside.
Nothing you say is saved.

**Preview:** while the character runs, the Live screen shows it at the top right, so you can try everything
without Streamlabs or OBS. Press the picture for a larger one in a window of its own. The preview is smaller
and less smooth than what other programs receive.

**It understands English.** About a second after a word that means something, the character acts it out:
"no" wags a finger, "hello" waves.
A move you ask for yourself is never interrupted by this. It needs a [speech
model](#what-the-app-downloads) and an NVIDIA graphics card, of which it uses about 2 GB while the
character listens. Without them the character still talks and nods along with your voice.

**In Streamlabs or OBS:**

1. Start the character with no background.
2. Add a source of the kind Spout2 Capture and choose the sender "CharacterAnimator Live".
3. Set the composite mode to "Premultiplied Alpha".

Streamlabs Desktop has this kind of source. OBS Studio needs the free Spout2 plugin.

**The eye in Streamlabs as the switch:** after `CharacterAnimator.exe live follow`, the eye of that source
switches the character on and off, and closing Streamlabs switches it off. It works until you sign out of
Windows or run `CharacterAnimator.exe live unfollow`. A switch on the Live screen does the same and also starts
it each time you sign in to Windows.

**From outside**, for a Stream Deck, a script or other software on this PC:

```
CharacterAnimator.exe live
CharacterAnimator.exe live follow
CharacterAnimator.exe live move wave
curl.exe http://127.0.0.1:39170/move -d "{\"name\": \"wave\"}"
```

CharacterAnimator.exe is in `%LOCALAPPDATA%\Programs\CharacterAnimator`, or in `.venv\program` when
installed from the source code; the Copy buttons on the Live screen give the
whole line. The curl line is for the Command Prompt. Programs that use the address send and get JSON:
`/state` tells what the character does now, `/choices` lists every move, mood, character and microphone.
Two addresses give a picture instead, or status 204 while there is none: `/picture` what the camera sees, as
a JPEG, and `/preview` the character, as rows of red, green, blue and alpha bytes with premultiplied colours.
The headers `Picture-Width` and `Picture-Height` tell its size.
Only programs on this PC can reach it.

### The camera of the live character

The Live screen has the same choices as a video: body, camera, movement, where the character looks, and the
microphone. Changes glide in while you are live.

**Your camera stands at the side?** Choose "At its screen" and the side your camera is on. With your face
followed, look at your screen as usual and press "Use my camera's angle": the character is then shown from
the angle your real camera has.

| Command | Does |
|---|---|
| `CharacterAnimator.exe live view camera_angle 35` | Changes one choice. The names are those of the [settings file](#settings-file) |
| `CharacterAnimator.exe live match` | Takes over the angle of your real camera |
| `CharacterAnimator.exe live ground blue` (or `green`, `clear`) | Changes the background |

### Your face from a camera

The character can copy your face: brows, blinks, where you look, smile and head. Your voice still moves the
mouth and the hands. When the camera does not see you, the character's own face fades back in.

On the Live screen, under "Your face", choose one. What is missing can be downloaded there.

- **Webcam:** choose it from the list. If it stays dark, close other programs that use it.
- **Android phone**, with Android 12 or newer, on a USB cable. No app is installed on it.
  1. Plug it in.
  2. On the phone, open Settings > About phone > Software information (on some phones directly under
     About phone) and tap **Build number** seven times. Go back, open **Developer options** and switch on
     **USB debugging**.
  3. Accept the question that the phone shows.

  If the phone is not found, try another cable, choose file transfer on the phone, or install the USB driver
  of its maker. USB debugging lets a PC you accepted control the phone, so switch it off when you no longer
  need it.

The phone can stand upright or lie on its side; the picture is turned by itself.

Then choose the front or back camera of the phone, whether the character mirrors you, and how strongly it
follows. Look straight ahead with a relaxed face and press "I look straight ahead now" when the character
looks the wrong way.

The camera is on only while the character is shown. Your picture stays on this PC and nothing is recorded.

| Command | Does |
|---|---|
| `CharacterAnimator.exe live watch webcam "Name of the webcam"` | Copies your face from that webcam |
| `CharacterAnimator.exe live watch phone front` (or `back`) | The same from the phone |
| `CharacterAnimator.exe live watch nothing` | Switches the camera off |
| `CharacterAnimator.exe live straight` | You look straight ahead now |

## Use the character in your own video

This is for a transparent background. `avatar.mov` holds only the picture, so it is silent when you play it.
The voice is `voice.wav` in the same folder. The app's own player plays both together, on black. In a
video editor, put them at the same point, or let one of the first three choices below line them up for
DaVinci Resolve.

Under "When it is done", choose one:

| Choice | Result |
|---|---|
| Track in the open DaVinci project (`resolve-open`) | The character and the voice are added on new tracks of the timeline that is open, from its start. Your own clips are not touched |
| New DaVinci project (`resolve-new`) | A new project with the character and the voice |
| Transparent video and a timeline (`file`) | Also writes `timeline.fcpxml`, for File > Import > Timeline |
| Only the transparent video (`video`) | `avatar.mov` and `voice.wav` |

The two DaVinci choices need Resolve to be open and to allow other programs to control it. Its own guide
describes this for the paid Studio version, so **the free version refuses**: tried
with 21.0.3, even with outside control switched on. The app then writes
the timeline file instead and says why. The Studio version has not been
tried, only a stand-in for it.

## Get a character

**[What your 3D character needs](3D_CHARACTER_GUIDE.md)** is a checklist you can follow yourself
or hand to whoever makes the character. Then:

```
uv run characteranimator character check my_character.glb
uv run characteranimator character add   my_character.glb --name "Ada"
```

## Make a video with typed commands

This needs the app [from the source code](#from-the-source-code).

Make a folder for the video and put your recording, your script, or both in it:

```
videos/my-video/recording.wav     your voice (or recording.mp3)
videos/my-video/script.txt        what is said
```

```
uv run characteranimator make my-video --character Ada --background green
```

| Option | Does |
|---|---|
| `--background transparent`, `green` or `blue` | What is behind the character |
| `--body full` or `torso` | How much of the character is shown |
| `--camera-angle 35` | Where the camera stands, in degrees from -70 to 70; above 0 is the character's own left |
| `--camera-moves still`, `gentle` or `dynamic` | How the camera moves |
| `--looks-at camera` or `screen` | Where the character looks |
| `--microphone` | One on an arm in front of the character |
| `--corner "bottom right"` (or `bottom left`, `top right`, `top left`) | A small box in that corner, like a streamer. Works best with `--body torso` |
| `--export video`, `file`, `resolve-new` or `resolve-open` | What to do with a transparent video when it is done |
| `--from <stage>` | Forget that stage and every later one, then run |
| `--only <stage>` | Run one stage again on its own |

The stages are voice, timing, acting, overlay or film, and export. Those already up to date are
skipped. `uv run characteranimator preview my-video` makes a small, quick version.

## How the character decides what to do

The words are read for meaning (numbers, "no", "everyone", a question, big and small, "on the other
hand" ...) and each meaning has several moves. The loudness of the voice sets how big they are. The
same move is not used twice in a row. This works on English; in other languages the character still
moves with the rhythm and loudness of the voice.

You can take over any moment with a tag in the script:

```
[smug] But honestly? Brilliant.
[shrug] Nobody knows why.
[close] And this is the important part.
```

Four tags direct the camera and the eyes. Each holds until the next tag:

| Tag | Does |
|---|---|
| `[camera]` | Looks straight into the camera |
| `[screen]` | Looks at the screen straight ahead |
| `[close]` | The camera cuts to the face |
| `[wide]` | The camera cuts to a wider picture |

A camera can also be asked for by its name: `[camera left]`, `[camera center]`, `[camera right]`, or
one you saved with **Save this place** in the app. It stays until the next `[camera ...]` tag, whatever
moods and moves come in between, so `[camera left] [happy] Hello!` does both.

Animations saved in the character's own file are used too: its idle plays all the time, and every other
one is a move you can ask for by its name, here and live. See the
[3D character guide](3D_CHARACTER_GUIDE.md).

Another `seed` in the settings gives another take.

## Settings file

Settings go in an optional `config.yaml` in the folder with your settings and characters
(see [Install](#install)). Everything has a default.

```yaml
videos_folder: path/to/videos    # where the video folders are
ai_folder: path/to/AI Models     # the voice engine and the models; otherwise AI Models beside this file
puppet: Ada                      # the character used when a video does not name one
output: { width: 1920, height: 1080, fps: 60 }
performance:
  body: full                     # full or torso
  camera_angle: 0                # degrees, -70 to 70; above 0 is the character's own left
  camera_height: 0               # degrees, -20 to 30; above 0 the camera looks down
  camera_zoom: 1.0               # 0.6 to 1.6
  camera_moves: dynamic          # still, gentle or dynamic
  looks_at: camera               # camera or screen
  microphone: false              # one on an arm in front of the character
  background: green              # transparent, green or blue
  corner: none                   # bottom right, bottom left, top right or top left
  corner_size: 0.4               # how high the box is, as a share of the video's height
  roam: 1.0                      # how far a full body walks about; 0 stays on the spot
  walk_in: true                  # a full body walks in before the voice starts; not when transparent
  seed: 7
cameras:                         # places for [camera desk] in a script
  desk: { camera_angle: 50, camera_height: 10, camera_zoom: 1.2 }
live_view: { body: torso, camera_angle: 35, looks_at: screen }   # the same choices for live
voice:                           # only used when there is no recording
  model: qwen3-tts-1.7b          # or omnivoice; without this line, the first one that is ready
  sample: my_voice.wav           # copy the voice from this file, 5 to 20 seconds long
  sample_text: What is said in it.   # leave it out and the app listens to the file itself
speech:
  # model: path/to/speech-model   # any folder; otherwise the largest in the AI folder
  device: auto                   # auto, graphics card or processor
```

There are no saved voices: a voice is always copied from a sound file. One longer than 20 seconds is
refused.

## Voice models

| | Qwen3-TTS 1.7B (standard) | OmniVoice |
|---|---|---|
| Languages | Chinese, English, French, German, Italian, Japanese, Korean, Portuguese, Russian and Spanish | Many more |
| Graphics memory (VRAM) | At least 6 GB for one line at a time, up to about 8.5 GB to speak several at once | About 7 GB |
| Videos that earn money | Allowed (Apache 2.0) | Not allowed (CC-BY-NC) |

**Voice models have their own licences.** Qwen3-TTS (Apache 2.0) may be used in
videos that earn money. OmniVoice (CC-BY-NC) does not allow use that earns money,
which includes videos with adverts. The app says so when you use it.

## Licence

MIT, see [LICENSE](../LICENSE). Characters, voices, the voice engine's packages and all models are not part
of this project and keep their own licences.

# Requirements

Everything this project needs besides its own code. The app checks all of it on its first start and in Health Check, and downloads what is missing once you agree. The only things you always get yourself are the graphics driver and your characters.

With the app from the source code, `uv run characteranimator doctor` does the same check with typed commands: every item is reported as **ready**, **missing** or **not fully ready** (found but not usable), with the exact fix. The command exits non-zero when a *required* item is missing.

| Computer | State |
|---|---|
| Windows 10 or 11, 64-bit, NVIDIA graphics with at least 6 GB of VRAM | Tested |
| Windows with AMD graphics | Beta, not tried. Voices from a script are made on the processor, which is slow |
| macOS 14 or newer with an Apple chip | Beta. No Mac with an Intel processor |
| Linux, 64-bit Intel or AMD, glibc 2.35 or newer (such as Ubuntu 22.04) | Beta |

The live character works only on Windows.

**Disk space:** about 1 GB for the app, 1 GB for what every video needs, and 13 GB more for voices made from a script (6 GB on a Mac). The downloads are about 0.7 GB and 8 GB (5 GB on a Mac). The large speech model is another 3 GB.

## How a tool is found

For each external program the search order is:

1. the path set in `config.yaml` under `tools:` (for example `tools: { ffmpeg: path/to/ffmpeg }`),
2. the folder `bin` beside `config.yaml` (and `bin/<name>/`), where the app puts its downloads,
3. `PATH`.

Health Check and `doctor` show where each one was found. The Browse button in Health Check fills in the first of these for you. The current directory is never searched.

The voice engine and the models are not looked for this way. They are in one folder, `ai_folder` in `config.yaml` or Settings > "Folder and size" > "Where the AI models are". A relative path starts at the folder with `config.yaml`. When it is not set, it is `AI Models` there. To move it, move the whole folder and then choose it.

## Required

| Item | Why | Minimum | How to get it | Licence |
|---|---|---|---|---|
| Python, 64-bit | Runs the source code. The downloads for Windows, macOS and Linux have it inside | 3.13 (the only version tested) | <https://www.python.org/downloads/windows/>. `installer/install.cmd` looks for it, but does not install it | PSF |
| Graphics driver with OpenGL 3.3 | Draws the character on the GPU | OpenGL 3.3 | Current NVIDIA or AMD driver; macOS has it built in. `doctor` draws a test frame and reads it back | Vendor (proprietary, not bundled) |
| FFmpeg | Encodes ProRes 4444 with transparency | A build that includes the `prores_ks` encoder | The app downloads it. By hand: the gyan.dev "essentials" build works on Windows. Put `ffmpeg` in `bin/` or on `PATH` | The program is under the GPL-3.0. It is called as a separate program and never bundled |
| ffprobe | Checks the finished video | Same download as FFmpeg | The app downloads it. By hand: put it next to `ffmpeg` | Same as FFmpeg |
| Rhubarb Lip Sync | Finds mouth shapes in speech | 1.14.0 | The app downloads it. By hand: download from its GitHub releases and extract the **whole zip** into `bin/rhubarb/` (the `res` folder must stay next to the program) | MIT |
| Speech model for faster-whisper | Finds the words and their times in the voice | Any size | The app downloads the small or the large one. By hand: get one, for example `Systran/faster-whisper-small` or `Systran/faster-whisper-large-v3` from Hugging Face, and put all its files in a folder of its own in the folder for AI models. A model anywhere else works too: choose its folder in Health Check (`speech.model` in `config.yaml`). No other place is searched, not even the Hugging Face cache | MIT for the Systran models (check any other) |

## Python libraries

The downloads for the three systems have these inside. For the source code they are installed by `installer/install.cmd`, about 230 MB to download with the window included, or by `uv sync --extra window` for developers.

| Library | Used for | Licence |
|---|---|---|
| moderngl | GPU rendering | MIT |
| numpy | Image and animation maths | BSD-3-Clause (and others, see the package) |
| Pillow | Loading and saving images | MIT-CMU |
| soundfile | Reading audio files | BSD-3-Clause |
| pydantic | Validating settings and files | MIT |
| PyYAML | Reading `config.yaml` | MIT |
| jsonschema | Validating puppet files | MIT |
| typer | The command line | MIT |
| faster-whisper | Word timing for the speech | MIT |
| ctranslate2 | The engine under faster-whisper | MIT |
| truststore | Secure downloads: uses the certificates of the system | MIT |
| psutil | Reporting memory and processor cores | BSD-3-Clause |
| PySide6 (Essentials and Addons) | The window. Typed commands work without it | LGPL-3.0 |

Development only: `pytest` and `pytest-xdist` (MIT), `ruff` (MIT) and [`uv`](https://docs.astral.sh/uv/) 0.12 or newer (MIT / Apache-2.0). Building the downloads needs PyInstaller (GPL-2.0 with an exception for the programs it makes) and, on Windows, Inno Setup (its own free licence); see [packaging/README.md](packaging/README.md).

Licences above come from each package's own metadata. Libraries pulled in underneath these are not listed here; the folder `licences` in each download has the texts of all of them. PyAV, which faster-whisper names as a need, is left out of the downloads because its libraries are partly GPL. The app does not use it.

## Optional

| Item | Used for | Without it | How to get it | Licence |
|---|---|---|---|---|
| ffplay | Playing previews made with typed commands | Videos can still be made | Normally in the full FFmpeg download. Put it next to `ffmpeg` | Same as FFmpeg |
| CUDA 12 cuBLAS and cuDNN 9 | Runs speech timing on an NVIDIA card, about five times faster | Timing runs on the processor (slower, works) | Taken from the voice engine (`torch\lib` in its packages) if that has them, otherwise from `PATH`. See the faster-whisper README to install them yourself | NVIDIA (proprietary, not bundled) |
| DaVinci Resolve | Adding the character to an open or new project, or importing the timeline file | The video and the timeline file are still made | Install it yourself. Sending to it needs Resolve open and its external scripting allowed. Its guide describes that for the paid Studio version, so the free one may refuse; the timeline file is then written instead. Not tried with a real Resolve yet | Blackmagic (proprietary, not bundled) |
| Voice engine | Making a voice from the script | Your own `recording.wav` or `recording.mp3` always works | The app downloads it. By hand: see [The voice engine](#the-voice-engine) | PyTorch is BSD-3-Clause. NVIDIA's CUDA files in it have NVIDIA's own licence. Not bundled |
| Voice model (Qwen3-TTS 1.7B) | The voice engine speaks with it. This is the standard one | Same as for the voice engine | The app downloads it. By hand: get [Qwen/Qwen3-TTS-12Hz-1.7B-Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base) and put all its files in `qwen3-tts-1.7b\` in the folder for AI models, and its Python packages in `helper\` in there. It speaks Chinese, English, French, German, Italian, Japanese, Korean, Portuguese, Russian and Spanish | Apache-2.0. Not bundled |
| Voice model (OmniVoice) | Another voice model, for more languages | Same as for the voice engine | The app downloads it after you agree to its licence. By hand: get [k2-fsa/OmniVoice](https://huggingface.co/k2-fsa/OmniVoice) and put all its files in `omnivoice\` in the folder for AI models, and its Python packages in `helper\` in there | CC-BY-NC: not for videos that earn money. Not bundled |
| Camera tracking (MediaPipe 0.10.33 and its models for face, body and hands) | The live character copies you from a camera. Only on Windows | The character makes its own face | The app downloads it, 14 MB. By hand: put [face_landmarker.task](https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task) in `mediapipe-face\` in the folder for AI models, and the Python packages `mediapipe` 0.10.33 and `absl-py` in `helper\` in there. Pictures stay on this PC | Apache-2.0. Not bundled |
| Phone camera (scrcpy server 5.2) | An Android phone, version 12 or newer, on USB as that camera | A webcam works | The app downloads it, 1 MB. By hand: put `scrcpy-server-v5.2` from [its releases](https://github.com/Genymobile/scrcpy/releases/tag/v5.2) in `phone-camera\` and name it `scrcpy-server`. Another version does not work | Apache-2.0. Not bundled |
| Android link (adb) | Talks to that phone | A webcam works | Found by itself when Android Studio is there. Otherwise the app downloads it, 8 MB. By hand: put `adb.exe` and the two `AdbWin` files of Google's [platform tools](https://developer.android.com/tools/releases/platform-tools) in `adb\` | Google's Android SDK terms. Not bundled |

## The voice engine

The app has its own voice engine. It starts without a window when there is text to speak and is closed afterwards. It uses no port and no other program, and it never downloads anything itself.

It has its own Python because its packages do not fit the app's. This is what has to be in the folder for AI models:

| Folder | What must be in it |
|---|---|
| `engine\` | Python 3.11 and PyTorch. On Windows `python.exe` is directly in this folder and PyTorch in `Lib\site-packages`; on macOS and Linux they are in `bin/python3.11` and `lib/python3.11/site-packages` |
| `qwen3-tts-1.7b\` | The Qwen3-TTS model with its `speech_tokenizer` folder, and in `helper\` the `qwen-tts` package with the versions it needs |
| `omnivoice\` | The OmniVoice model with its `audio_tokenizer` folder, and in `helper\` the `omnivoice` package with the versions it needs |
| One folder for each speech model | See [Required](#required) |
| `cache\` | Nothing to give: the engine's libraries may use it |

The models' pages linked above say how to install PyTorch and their packages by hand. Health Check shows whether the engine and the voice model were found; it does not make a test voice.

The voice is copied from a sound file of 5 to 20 seconds with one person speaking clearly; a longer one is refused. If you do not type what is said in it (`sample_text`), the app listens to it with the speech model. There are no saved voices.

## By hand

Nothing has to be downloaded by the app. To do it yourself:

- Install the graphics driver and, for the source code, Python.
- Put FFmpeg and ffprobe in `bin/`, or anywhere on `PATH`, and Rhubarb in `bin/rhubarb/`.
- Put the files of a speech model in a folder of its own in the folder for AI models.
- Put the voice engine and a voice model in that folder too, if you want voices made from a script.

`bin` is beside `config.yaml`; [docs/TECHNICAL.md](docs/TECHNICAL.md#install) says where that is. Then press the check button in Health Check.

## What only you can give

- Your 3D characters: rigged `.glb` files, see [docs/3D_CHARACTER_GUIDE.md](docs/3D_CHARACTER_GUIDE.md). Add them in the Characters screen, or with `characteranimator character add`. Characters are never part of the repository or of a download.
- Resolve, if you want it.

## Never required

Node.js, npm, Blender, OpenCV and SciPy are never required, and nothing in this project should ask you to install them.

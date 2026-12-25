# Building and publishing the downloads

GitHub builds the three downloads by itself. Nothing has to be installed for that, and no password or key is
needed.

## Before the first time

1. Add the pictures: the place is marked with SCREENSHOTS in README.md.
2. Run `python packaging/check_private.py`. It must say "Nothing private was found".

## A new version

1. Change `version` in `pyproject.toml`, and run `uv lock`.
2. Run `python packaging/check_private.py` again, then commit and push to `master`.
3. On the Actions page of GitHub, choose **Release**, then **Run workflow**. A push alone starts nothing.

The pipeline does the rest:

1. It fails at once when the version already has a tag or a release, also when it would only build. Otherwise
   it runs all tests on the three systems.
2. It builds, checks and packs the three programs.
3. Only when all three are ready, it uploads them with their fingerprints and publishes the release. That also
   makes the tag, for example `v0.2.0`. If anything fails, there is no release and no tag.

Do not make the tag yourself: the pipeline would take the version for one that is already published. After a
passing failure, such as a download that broke off, choose **Re-run failed jobs**. The buttons in README.md
always lead to the newest release.

To try the build without a release, turn off **Publish the release** when you start it. The files are then at
the bottom of the finished run.

## What is in this folder

| File | For |
|---|---|
| `characteranimator.spec` | The PyInstaller recipe: one folder with the program and its libraries |
| `start.py` | What the program runs |
| `prepare.py` | Runs inside the program before that: certificates for downloads, and a stand-in for PyAV |
| `self_check.py` | Lets a finished program try itself out. Set `CHARACTERANIMATOR_CHECK_PACKAGE` to a file for the results and start the program |
| `windows.iss`, `macos.sh`, `linux.sh` | Make the `.exe`, `.dmg` and `.AppImage` from that folder |
| `licences.py`, `licences/` | Collect the licence texts of everything inside. The build stops when one is missing |
| `icons.py` | Makes the other icon files from `installer/characteranimator.ico` |
| `check_private.py` | Fails when something private would be published |
| `refresh_downloads.py` | Renews the list of files that the app can download |

## By hand

On the system that the program is for, in the project folder:

```
uv sync --locked --no-dev --extra window
uv pip install --requirement packaging/requirements.txt
uv run --no-sync python -m PyInstaller --noconfirm packaging/characteranimator.spec
```

| System | Then | Needs |
|---|---|---|
| Windows | `ISCC.exe /DAppVersion=0.1.0 packaging\windows.iss` | [Inno Setup](https://jrsoftware.org/isinfo.php) 6.3 or newer |
| macOS | `bash packaging/macos.sh` | |
| Linux | `uv run --no-sync bash packaging/linux.sh` | The packages listed in `.github/workflows/release.yml` |

The result is in `dist/release`. After a build by hand, `build` and the rest of `dist` can be deleted. A Linux program runs only on systems as new as the one that built it, or newer.

## What is never inside

Characters, videos, settings, AI models, FFmpeg, Rhubarb, and what the camera needs: MediaPipe, the scrcpy
server and adb. The user downloads those in the app. MediaPipe then runs in the program's own Python, so
`FACE_TRACKING_NEEDS` in `self_check.py` lists the standard modules that must be packed for it. PyAV is left out as well: faster-whisper names it
as a need, but its libraries are partly GPL and the app does not use it. Qt and PySide6 are there under the
LGPL, so their libraries stay separate files that can be replaced.

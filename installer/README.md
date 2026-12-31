# Installing CharacterAnimator from its source code on Windows

Most people do not need this: the [README](../README.md#download) has a finished program. This way is for
those who want to run or change the source code.

1. Download or clone the project and put its folder where it can stay.
2. Install [Python 3.13, 64-bit](https://www.python.org/downloads/windows/) if you do not have it.
   Setup looks for it and tells you when it is missing.
3. Double-click `install.cmd` in this folder. It says what it will do and asks before it starts.

It downloads up to about 230 MB of open-source libraries, uses about 900 MB of disk, and puts a
shortcut in the Start menu and on the desktop. Administrator rights are not needed. It never
downloads a voice, speech or 3D model, FFmpeg or Rhubarb: on its first start the app shows which of them
this PC still needs, and downloads them if you agree. [REQUIREMENTS.md](../REQUIREMENTS.md#by-hand) says how to
get them by hand.

| To | Do |
|---|---|
| Repair or update | Run `install.cmd` again. What is already there is kept |
| See what it would do | Run `install.cmd -DryRun` in a terminal. Nothing is changed |
| Move the folder | Run `uninstall.cmd`, move the folder, run `install.cmd` |
| Start the live character without the app | Run `CharacterAnimator.exe live`, see below |
| Remove the app | Run `uninstall.cmd`. Videos, characters, settings, downloaded programs and the folder for AI models stay |

Close the app and its live character, and turn its hotkeys off, before you repair, update or remove. If one of them is open, setup
says so and changes nothing.

## CharacterAnimator.exe

Setup makes this program on your PC, in `.venv\program`. It is a copy of the small windowless starter of
your own Python, with the app's name, icon and description, so that Windows, Streamlabs and other
programs show CharacterAnimator and not Python. Python's licence is next to it.

| Command | Does |
|---|---|
| `CharacterAnimator.exe` | Opens the app |
| `CharacterAnimator.exe live` | Starts the live character, without the app's window |
| `CharacterAnimator.exe live move wave` | Tells the live character something |

**It is not signed.** Python's own starter carries the signature of the Python makers; a changed copy
cannot. Windows' "unknown publisher" warning is for downloaded files, so it is not expected for a program
made on your own PC. A virus scanner, Smart App Control in Windows 11 or a company's rules can still
block it. Setup tries the program out and says so if it does not start. In that case allow this one file
yourself, or ask whoever looks after the PC.

After you install a newer Python 3.13, run `install.cmd` again, so that the program matches it.

The program is tested with Python from python.org. Python from the Microsoft Store and the one that `uv`
downloads have not been tried; if one does not work, setup says so and Python from python.org will.

## Building one setup file

The setup program that people download is made with [packaging/](../packaging/README.md) instead. The one
here installs the source code.

`build_setup.cmd` makes `dist\CharacterAnimator-setup.exe` from `setup.nsi`. This needs
[NSIS](https://nsis.sourceforge.io) (open source, zlib licence) on the PC that builds it, not on the
PC that installs. The setup file unpacks the program to `%LOCALAPPDATA%\Programs\CharacterAnimator`
and runs the same `install.ps1`, so it still needs Python and an internet connection.

**This recipe has not been built or tried yet.** The setup file is also not signed, so Windows will
probably warn that it does not know who made it.

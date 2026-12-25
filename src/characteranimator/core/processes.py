"""How the app starts other programs."""

import subprocess

# Windows opens a black window for every program a windowed app starts, unless told not to.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# A packaged program takes a second one that it starts for a helper of its own, unless told not to.
NEW_START = {"PYINSTALLER_RESET_ENVIRONMENT": "1"}

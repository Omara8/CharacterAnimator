"""Lets `python -m characteranimator.programs` make CharacterAnimator.exe."""

import sys

from characteranimator.app.errors import AppError
from characteranimator.programs.make import make_program

if __name__ == "__main__":
    try:
        print(f"Made {make_program()}")
    except AppError as error:
        sys.exit(f"{error} {error.fix}.")

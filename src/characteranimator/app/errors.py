"""The one error the window shows to people: what went wrong, and what to do about it."""


class AppError(Exception):
    def __init__(self, message: str, fix: str = ""):
        super().__init__(message)
        self.fix = fix

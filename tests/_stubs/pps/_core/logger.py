"""Minimal local stand-in for pps._core.logger; CI uses the real package."""


class Logger:
    def __init__(self, no_stdout=False, no_log=False, **kwargs):
        self.no_stdout = no_stdout
        self.no_log = no_log

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *args, **kwargs: None

"""Stand-in for lib3mf in the headless image (no Linux arm64 wheel). build123d reads names from it at load time (enums
such as Lib3MF.ModelUnit); the journeys never write 3MF through it. Any name resolves to a placeholder, so import
succeeds; calling one says lib3mf is missing."""


class _Missing:
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Missing()

    def __call__(self, *a, **k):
        raise RuntimeError("lib3mf is not installed in the headless test image")


Lib3MF = _Missing()


def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError(name)
    return _Missing()

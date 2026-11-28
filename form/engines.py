"""The module environments under their old name: form/modules/envs.py is the code; this name stays so imports and
references keep working (`from form import engines`, mock.patch("form.engines.python"))."""
import sys

from .modules import envs as _envs

sys.modules[__name__] = _envs

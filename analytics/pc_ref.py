"""Read-only imports of the code under test (models/pc_core.py) and Shaw's reference (analytics/ref)."""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REF = os.path.join(HERE, "ref")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


pc_core = _load("pc_core", os.path.join(ROOT, "models", "pc_core.py"))
shaw_pc = _load("Metrica_PitchControl", os.path.join(REF, "Metrica_PitchControl.py"))
shaw_io = _load("Metrica_IO", os.path.join(REF, "Metrica_IO.py"))
shaw_vel = _load("Metrica_Velocities", os.path.join(REF, "Metrica_Velocities.py"))

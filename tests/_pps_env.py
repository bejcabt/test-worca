import importlib.util
import os
import sys
from pathlib import Path

STUB_DIR = Path(__file__).resolve().parent / "_stubs"


def real_pps_available() -> bool:
    """True when a real (non-stub) pps package is importable."""
    spec = importlib.util.find_spec("pps")
    if spec is None:
        return False
    locations = list(spec.submodule_search_locations or [])
    return not any(Path(loc).resolve().is_relative_to(STUB_DIR) for loc in locations)


def pps_env(env: dict) -> dict:
    """Copy of env with the stub on PYTHONPATH only when real PPS is absent."""
    out = dict(env)
    if not real_pps_available():
        parts = [str(STUB_DIR)]
        if out.get("PYTHONPATH"):
            parts.append(out["PYTHONPATH"])
        out["PYTHONPATH"] = os.pathsep.join(parts)
    return out


def ensure_pps_importable() -> None:
    if not real_pps_available() and str(STUB_DIR) not in sys.path:
        sys.path.insert(0, str(STUB_DIR))

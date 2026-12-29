"""Example models shipped with the package. Each is a complete model file that runs as it is."""
from pathlib import Path

from ..yamlio import load as _yload

_HERE = Path(__file__).parent


def _scan():
    out = {}
    for f in sorted(_HERE.glob("*.yaml")):
        spec = _yload(f.read_text(encoding="utf-8"))
        out[f.stem] = {"title": spec.get("name", f.stem), "notes": spec.get("notes", ""),
                       "physics": [p["type"] for p in spec.get("physics", [])], "file": f}
    return out


EXAMPLES = _scan()


def example(name) -> dict:
    return _yload(EXAMPLES[name]["file"].read_text(encoding="utf-8"))

"""Where the material that is not in this repository lives: a folder next to it, or "workspace" in build-config.json."""
from pathlib import Path

from build import CONFIG, ROOT

WORKSPACE = Path(CONFIG.get('workspace', ROOT.parents[1])).expanduser()


def material(name, default):
    """A file or folder of the user's own: its entry in build-config.json, else that place in the workspace."""
    return Path(CONFIG.get(name, WORKSPACE / default)).expanduser()

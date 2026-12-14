"""The server's clock. SAVEPOINTS_DEV_NOW='2026-12-14T07:20' shifts it, for demos and screenshots only."""
from __future__ import annotations

import os
from datetime import datetime

_offset = None
if os.environ.get("SAVEPOINTS_DEV_NOW"):
    _offset = datetime.fromisoformat(os.environ["SAVEPOINTS_DEV_NOW"]) - datetime.now()


def now() -> datetime:
    n = datetime.now()
    return (n + _offset if _offset else n).replace(microsecond=0)

from __future__ import annotations

from pathlib import Path
from typing import Any


APPROVAL_FILE = "LIVE_TRADING_APPROVAL_REQUIRED.txt"


def live_trading_allowed(config: Any, *, approval_dir: str | Path = ".") -> tuple[bool, str]:
    if getattr(config, "dry_run", True):
        return False, "dry_run_enabled"
    if not getattr(config, "allow_live_trading", False):
        return False, "allow_live_trading_false"
    path = Path(approval_dir) / APPROVAL_FILE
    if not path.exists():
        return False, "live_approval_file_missing"
    text = path.read_text(encoding="utf-8")
    required = ["approved_account", "products", "max_size", "approval_date"]
    if not all(item in text for item in required):
        return False, "live_approval_file_incomplete"
    return True, ""

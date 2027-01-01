"""Launch Chromium through Playwright, using the system browser when configured."""

from __future__ import annotations

import os
from typing import Any


def launch_chromium(playwright: Any, **kwargs: Any) -> Any:
    options = {"headless": True, **kwargs}
    if os.getenv("CHROMIUM_SANDBOX") == "1":
        options["chromium_sandbox"] = True
    executable = os.getenv("CHROMIUM_PATH", "").strip()
    if executable:
        options["executable_path"] = executable
    return playwright.chromium.launch(**options)

from __future__ import annotations

import os
import subprocess
from pathlib import Path

MAX_AVATAR_BYTES = 2 * 1024 * 1024


def detect_image_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp"
    return None


def _sharp_module() -> str:
    candidates = [
        Path("/app/node_modules/sharp"),
        Path(__file__).resolve().parents[3] / "frontend" / "node_modules" / "sharp",
    ]
    for path in candidates:
        if path.exists():
            return str(path)
    raise RuntimeError("sharp is not installed")


def reencode_avatar(data: bytes) -> bytes:
    if len(data) > MAX_AVATAR_BYTES:
        raise ValueError("Image is larger than 2 MB")
    if detect_image_type(data) is None:
        raise ValueError("Upload a JPEG, PNG, or WebP image")
    script = Path(__file__).resolve().parents[2] / "scripts" / "reencode-avatar.mjs"
    env = os.environ.copy()
    env["SHARP_MODULE"] = _sharp_module()
    proc = subprocess.run(
        ["node", str(script)],
        input=data,
        capture_output=True,
        env=env,
        timeout=15,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.startswith(b"\xff\xd8\xff"):
        raise ValueError("Image could not be re-encoded")
    return proc.stdout

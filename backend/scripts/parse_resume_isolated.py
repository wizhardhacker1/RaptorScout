#!/usr/bin/env python3
"""Parse one resume file. Intended to run as a short-lived subprocess."""

from __future__ import annotations

import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.resume_parse import ResumeParseError, parse_resume_bytes


def _block_network() -> None:
    def _blocked(*_args, **_kwargs):
        raise OSError("network disabled in resume parser")

    socket.socket = _blocked  # type: ignore[assignment]
    socket.create_connection = _blocked  # type: ignore[assignment]


def main() -> int:
    _block_network()
    if len(sys.argv) != 3:
        sys.stderr.write("usage: parse_resume_isolated.py FILENAME PATH\n")
        return 2
    filename, path = sys.argv[1], sys.argv[2]
    data = Path(path).read_bytes()
    try:
        text = parse_resume_bytes(filename, data)
    except ResumeParseError as exc:
        sys.stderr.write(str(exc))
        return 1
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

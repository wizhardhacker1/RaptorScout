"""OpenAI-compatible mock used only by the CI live-path check."""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

HITS = 0


def _content(prompt: str) -> str:
    lower = prompt.lower()
    if "parse this resume" in lower:
        from app.services.resume_parse import profile_from_text

        marker = "RESUME_TEXT:"
        text = prompt.split(marker, 1)[1] if marker in prompt else prompt
        profile = profile_from_text(text)
        profile["summary"] = profile.get("summary") or "Clinic Operations Lead at Northline Health."
        return json.dumps(profile)
    if "write a resume summary" in lower:
        return "Clinic Operations Lead at Northline Health. Scheduling Analyst at Brightpath Clinics."
    if "tailor this resume" in lower:
        summary = ""
        if "SUMMARY:" in prompt:
            summary = prompt.split("SUMMARY:", 1)[1].strip().split("\n", 1)[0][:400]
        return json.dumps({"summary": summary or "Clinic Operations Lead at Northline Health."})
    if "extract skills" in lower:
        return json.dumps({"skills": ["scheduling", "intake"]})
    if "career profiles" in lower or "best-fit career profiles" in lower:
        return json.dumps(
            {
                "profiles": [
                    {"profile": "Healthcare", "reason": "Clinic operations and intake work appear in the resume."},
                    {"profile": "Operations", "reason": "Scheduling and coordinator work appear in the resume."},
                ]
            }
        )
    if "critique this resume" in lower:
        return json.dumps({"critique": "Keep the existing clinic facts.", "proposals": []})
    return json.dumps({"text": "ok"})


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A003
        return

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path.endswith("/hits"):
            self._send(200, {"hits": HITS})
            return
        if self.path.endswith("/health") or self.path.endswith("/models"):
            self._send(200, {"data": [{"id": "mock-model"}]})
            return
        self._send(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        global HITS
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode() or "{}")
        except json.JSONDecodeError:
            payload = {}
        prompt = ""
        for message in payload.get("messages") or []:
            prompt += str(message.get("content") or "") + "\n"
        HITS += 1
        print(f"mock llm hit {HITS}", flush=True)
        self._send(200, {"choices": [{"message": {"content": _content(prompt)}}]})


def main() -> None:
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()  # nosec B104


if __name__ == "__main__":
    main()

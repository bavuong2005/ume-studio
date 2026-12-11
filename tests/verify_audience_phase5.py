"""Current Gate 5: complete offline units, AppTest regressions and local browser QA.

Historical phase runners assert milestones that are no longer current (for
example Gate 4 asserts the UI does not exist), so this gate discovers every
current test_*.py once and invokes the reusable UI/browser regressions instead.
Only loopback test fixtures are permitted; Twitch and Modal egress fail closed.
"""
from __future__ import annotations
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
ARTIFACT = ROOT / "artifacts/checks/AUDIENCE_PHASE_5_CHECKS.json"


def _loopback(value):
    if value == "localhost":
        return True
    try:
        return ipaddress.ip_address(value).is_loopback
    except (ValueError, TypeError):
        return False


@contextmanager
def offline_egress_guard():
    """Keep legacy local callback fixtures working while blocking real egress."""
    lookup, connect, connect_ex = socket.getaddrinfo, socket.socket.connect, socket.socket.connect_ex
    attempts = []
    def dns(host, *args, **kwargs):
        if not _loopback(host):
            attempts.append("dns")
            raise AssertionError("External DNS forbidden by offline verification")
        return lookup(host, *args, **kwargs)
    def check(address):
        if isinstance(address, tuple) and address and not _loopback(address[0]):
            attempts.append("connect")
            raise AssertionError("External sockets forbidden by offline verification")
    def guarded_connect(sock, address):
        check(address)
        return connect(sock, address)
    def guarded_connect_ex(sock, address):
        check(address)
        return connect_ex(sock, address)
    with patch.object(socket, "getaddrinfo", side_effect=dns), \
         patch.object(socket.socket, "connect", guarded_connect), \
         patch.object(socket.socket, "connect_ex", guarded_connect_ex):
        yield attempts


def _cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _cases(item)
        else:
            yield item


def _units():
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py")
    ids = [case.id() for case in _cases(suite)]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Expected a nonempty suite of unique test cases")
    with offline_egress_guard() as blocked:
        result = unittest.TextTestRunner(verbosity=1).run(suite)
    return {"pattern": "test_*.py", "tests_run": result.testsRun,
            "by_module": dict(Counter(name.split(".")[0] for name in ids)),
            "failures": len(result.failures), "errors": len(result.errors),
            "skipped": len(result.skipped), "unexpected_egress_attempts": len(blocked),
            "passed": result.wasSuccessful() and not result.skipped and not blocked}


def _source_audit():
    paths = list((ROOT / "twitch_audience").glob("*.py"))
    paths += list((ROOT / "local_app").glob("*.py"))
    paths += [ROOT / "tests/test_audience_ui.py", ROOT / "tests/verify_ui_browser.py", Path(__file__).resolve()]
    paths += [ROOT / "tests/audience_browser_app.py", ROOT / "tests/verify_audience_ui_browser.py"]
    for path in paths:
        compile(path.read_text(encoding="utf-8-sig"), str(path), "exec")
    previous = json.loads((ROOT / "artifacts/checks/AUDIENCE_PHASE_4_CHECKS.json").read_text(encoding="utf-8"))
    unchanged = all(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
                    for name, digest in previous["source_sha256"].items()
                    if name.startswith("twitch_audience/"))
    patterns = set((ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())
    from twitch_audience.config import load_config
    sample = load_config(ROOT / "config/twitch_audience.example.json").validated()
    checks = {"sources_compile": True, "phase_4_backend_unchanged": unchanged,
              "canonical_sample_dry_run": sample.dry_run and not sample.live_confirmed,
              "runtime_and_secrets_ignored": {".secrets/", "artifacts/audience/", "config/twitch_audience.json"} <= patterns}
    fingerprints = {str(path.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    return checks, fingerprints


def _ui_regression(script, artifact, *, browser=False):
    if browser:
        # A completed visual check can be reused only when its evidence covers
        # exactly the current app, UI, fixture and verifier source fingerprints.
        target = ROOT / "artifacts/checks" / artifact
        try:
            previous = json.loads(target.read_text(encoding="utf-8"))
            fingerprints = previous.get("source_sha256", {})
            required = {"local_app/app.py", "local_app/audience_ui.py",
                        "tests/audience_browser_app.py", "tests/verify_audience_ui_browser.py"}
            if (previous.get("passed") is True and previous.get("checks")
                    and all(previous["checks"].values()) and required <= set(fingerprints)
                    and all(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
                            for name, digest in fingerprints.items())):
                return {"command": f".venv/Scripts/python.exe tests/{script}",
                        "exit_code": 0, "passed": True, "checks": previous["checks"],
                        "reused_verified_fingerprints": True, "artifact": str(target.relative_to(ROOT))}
        except (OSError, ValueError, TypeError, KeyError):
            pass
    if browser:
        args = [sys.executable, str(ROOT / "tests" / script)]
    else:
        # Isolate Streamlit caches and legacy test globals in a fresh process.
        code = (
            "import runpy, sys\n"
            f"sys.path.insert(0, {str(ROOT / 'tests')!r})\n"
            "from verify_audience_phase5 import offline_egress_guard\n"
            "with offline_egress_guard():\n"
            f"    runpy.run_path({str(ROOT / 'tests' / script)!r}, run_name='__main__')\n"
        )
        args = [sys.executable, "-c", code]
    process = subprocess.run(args, cwd=ROOT)
    entry = {"command": f".venv/Scripts/python.exe tests/{script}", "exit_code": process.returncode}
    if process.returncode == 0:
        try:
            payload = json.loads((ROOT / "artifacts/checks" / artifact).read_text(encoding="utf-8"))
            entry["checks"] = payload["checks"]
        except (OSError, ValueError, KeyError):
            entry["artifact_error"] = True
    entry["passed"] = process.returncode == 0 and bool(entry.get("checks")) and all(entry["checks"].values())
    return entry


def run():
    started = time.monotonic()
    result = {"feature": "Twitch 3-Account AI Orchestrator / Twitch Dark Studio",
              "phase": 5, "gate": 5, "mode": "offline_mock",
              "checked_at": datetime.now(timezone.utc).isoformat(),
              "units": {}, "ui_regressions": {}, "checks": {},
              "real_oauth_or_twitch_send": "not_run", "modal_requests": 0,
              "worker_started_with_real_dependencies": False,
              "stop_at": "Verification Gate 5"}
    result["units"] = _units()
    result["checks"]["complete_unit_suite"] = result["units"]["passed"]
    try:
        checks, hashes = _source_audit()
        result["checks"].update(checks)
        result["source_sha256"] = hashes
    except (OSError, ValueError, SyntaxError, KeyError):
        result["checks"]["source_audit"] = False
    for name, script, artifact, browser in (
        ("chatbot", "verify_ui.py", "UI_CHECKS.json", False),
        ("twitch_v1", "verify_twitch_ui.py", "TWITCH_UI_CHECKS.json", False),
        ("chatbot_browser", "verify_ui_browser.py", "UI_BROWSER_CHECKS.json", True),
        ("audience_browser", "verify_audience_ui_browser.py", "AUDIENCE_UI_BROWSER_CHECKS.json", True),
    ):
        entry = _ui_regression(script, artifact, browser=browser)
        result["ui_regressions"][name] = entry
        result["checks"][name] = entry["passed"]
    result["duration_s"] = round(time.monotonic() - started, 3)
    result["passed"] = all(result["checks"].values())
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": result["passed"], "unit_tests": result["units"]["tests_run"],
                      "ui_checks": {name: len(data.get("checks", {})) for name, data in result["ui_regressions"].items()},
                      "checks": result["checks"], "artifact": str(ARTIFACT.relative_to(ROOT))}, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(run())

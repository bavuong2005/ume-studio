"""Offline Phase 4 gate plus affected engine and existing UI regressions."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
ARTIFACT = ROOT / "artifacts/checks/AUDIENCE_PHASE_4_CHECKS.json"


def _cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _cases(item)
        else:
            yield item


def _unit_group(pattern):
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern=pattern)
    ids = [case.id() for case in _cases(suite)]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate verification cases")
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    return {"pattern": pattern, "tests_run": result.testsRun,
            "by_class": dict(Counter(name.rsplit(".", 1)[0] for name in ids)),
            "failures": len(result.failures), "errors": len(result.errors),
            "skipped": len(result.skipped), "passed": result.wasSuccessful()}


def run():
    started = time.monotonic()
    result = {"feature": "Twitch 3-Account AI Orchestrator", "phase": 4, "gate": 4,
              "mode": "offline_mock", "checked_at": datetime.now(timezone.utc).isoformat(),
              "unit_groups": {}, "ui_regressions": {}, "checks": {},
              "real_oauth_or_twitch_send": "not_run", "modal_requests": 0,
              "worker_started_with_real_dependencies": False,
              "stop_at": "Verification Gate 4", "phase_5_started": False}
    for name, pattern in (("gate_4", "test_audience_service_ui.py"),
                          ("engine_regression", "test_audience_orchestrator.py")):
        result["unit_groups"][name] = _unit_group(pattern)
        result["checks"][name] = result["unit_groups"][name]["passed"]
    # The engine regression is required because Phase 4 adds a context-update API.
    source_paths = list((ROOT / "twitch_audience").glob("*.py"))
    source_paths += [ROOT / "tests/test_audience_service_ui.py", Path(__file__).resolve()]
    try:
        for path in source_paths:
            compile(path.read_text(encoding="utf-8-sig"), str(path), "exec")
        result["checks"]["sources_compile"] = True
        previous = json.loads((ROOT / "artifacts/checks/AUDIENCE_PHASE_2_CHECKS.json").read_text(encoding="utf-8"))
        result["checks"]["phase_2_inputs_unchanged"] = previous["passed"] and all(
            hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
            for name, digest in previous["source_sha256"].items())
        result["checks"]["no_studio_ui_implemented"] = not (ROOT / "local_app/audience_ui.py").exists()
        patterns = set((ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())
        result["checks"]["runtime_and_secrets_ignored"] = {".secrets/", "artifacts/audience/", "config/twitch_audience.json"} <= patterns
        result["source_sha256"] = {str(path.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(path.read_bytes()).hexdigest() for path in source_paths}
    except (OSError, ValueError, SyntaxError):
        result["checks"]["source_audit"] = False
    for name, script, artifact in (("chatbot", "verify_ui.py", "UI_CHECKS.json"),
                                    ("twitch_v1", "verify_twitch_ui.py", "TWITCH_UI_CHECKS.json")):
        process = subprocess.run([sys.executable, str(ROOT / "tests" / script)], cwd=ROOT)
        entry = {"command": f".venv/Scripts/python.exe tests/{script}", "exit_code": process.returncode}
        if process.returncode == 0:
            try:
                entry["checks"] = json.loads((ROOT / "artifacts/checks" / artifact).read_text(encoding="utf-8"))["checks"]
            except (OSError, ValueError, KeyError):
                entry["artifact_error"] = True
        result["ui_regressions"][name] = entry
        result["checks"][name] = process.returncode == 0 and bool(entry.get("checks")) and all(entry["checks"].values())
    result["duration_s"] = round(time.monotonic() - started, 3)
    result["passed"] = all(result["checks"].values())
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": result["passed"],
                      "unit_tests": {name: data["tests_run"] for name, data in result["unit_groups"].items()},
                      "ui_checks": {name: len(data.get("checks", {})) for name, data in result["ui_regressions"].items()},
                      "checks": result["checks"], "artifact": str(ARTIFACT.relative_to(ROOT))}, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(run())

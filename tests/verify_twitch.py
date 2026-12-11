"""Run the complete offline Twitch handoff gate. Never starts a real bot."""
from __future__ import annotations
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUTPUT = ROOT / "artifacts/checks/TWITCH_CHECKS.json"

def cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from cases(item)
        else:
            yield item

def audit_sources_and_docs():
    checks = {}
    sources = list((ROOT / "twitch_bot").glob("*.py")) + list((ROOT / "local_app").glob("*.py"))
    sources += list((ROOT / "tests").glob("*twitch*.py"))
    for source in sources:
        compile(source.read_text(encoding="utf-8-sig"), str(source), "exec")
    checks["sources_compile"] = True
    from twitch_bot.config import load_config
    checks["canonical_sample_valid_and_dry"] = load_config(ROOT / "config/twitch_bot.example.json").validated().dry_run
    patterns = set((ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())
    checks["secret_and_runtime_ignore_patterns"] = {".env", ".secrets/", ".logs/", "config/twitch_bot.json", "artifacts/twitch/", "*.gguf"} <= patterns
    required_docs = ["README.md", "TWITCH_ASSISTANT_SPEC.md", "TWITCH_ASSISTANT_PLAN.md", "USER_GUIDE.md", "TWITCH_ASSISTANT_REPORT.md"]
    checks["utf8_docs_present"] = all((ROOT / "docs" / name).read_text(encoding="utf-8").strip() and "\ufffd" not in (ROOT / "docs" / name).read_text(encoding="utf-8") for name in required_docs)
    return checks

def run():
    started = time.monotonic()
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_twitch_*.py")
    counts = dict(Counter(case.id().split(".")[0] for case in cases(suite)))
    unit = unittest.TextTestRunner(verbosity=1).run(suite)
    result = {"mode": "offline_mock", "checked_at": datetime.now(timezone.utc).isoformat(),
              "units": {"run": unit.testsRun, "by_module": counts,
                        "failures": len(unit.failures), "errors": len(unit.errors),
                        "skipped": len(unit.skipped), "passed": unit.wasSuccessful()},
              "ui": {}, "checks": {}, "manual_live_gate": "not_run"}
    checks = result["checks"]
    checks["unit_suite_passed"] = unit.wasSuccessful()
    try:
        checks.update(audit_sources_and_docs())
    except (OSError, ValueError, SyntaxError):
        checks["source_and_document_audit"] = False
    scripts = [("twitch", "verify_twitch_ui.py", "TWITCH_UI_CHECKS.json"),
               ("chatbot", "verify_ui.py", "UI_CHECKS.json"),
               ("browser", "verify_ui_browser.py", "UI_BROWSER_CHECKS.json")]
    for name, script, artifact in scripts:
        process = subprocess.run([sys.executable, str(ROOT / "tests" / script)], cwd=ROOT)
        entry = {"command": f".venv/Scripts/python.exe tests/{script}", "exit_code": process.returncode}
        if process.returncode == 0:
            target = ROOT / "artifacts/checks" / artifact
            try:
                payload = json.loads(target.read_text(encoding="utf-8"))
                entry["artifact"] = str(target.relative_to(ROOT)).replace("\\", "/")
                entry["checks"] = payload["checks"]
            except (OSError, ValueError, KeyError):
                entry["artifact_error"] = True
        result["ui"][name] = entry
        checks[f"{name}_ui_passed"] = process.returncode == 0 and "artifact_error" not in entry and all(entry.get("checks", {}).values())
    result["passed"] = all(checks.values())
    result["duration_s"] = round(time.monotonic() - started, 2)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": result["passed"], "units": result["units"], "checks": checks, "artifact": str(OUTPUT.relative_to(ROOT))}, ensure_ascii=False))
    return 0 if result["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(run())

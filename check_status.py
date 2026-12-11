"""Read Modal control-plane state once; never call the GPU HTTP endpoint."""
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import modal


def main() -> None:
    stats = modal.Function.from_name("gemma4-crack-chatbot", "serve").get_current_stats()
    result = {
        "checked_at": datetime.now(ZoneInfo("Asia/Bangkok")).isoformat(),
        "app": "gemma4-crack-chatbot",
        "function": "serve",
        "containers": stats.num_total_runners,
        "running_inputs": stats.num_running_inputs,
        "backlog": stats.backlog,
        "gpu_compute_active": stats.num_total_runners > 0,
        "note": "Control-plane snapshot, not a usage invoice; no health/inference request sent.",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

"""CLI entrypoint. No connections until the explicit run action."""
import argparse
import json
from .service import run_worker, snapshot, stop_worker

def main():
    parser=argparse.ArgumentParser(description="Twitch assistant local worker")
    parser.add_argument("action",choices=["run","status","stop"])
    action=parser.parse_args().action
    if action=="run":return run_worker()
    if action=="stop":print(stop_worker())
    else:print(json.dumps(snapshot(),ensure_ascii=True,indent=2))
    return 0

if __name__=="__main__":raise SystemExit(main())

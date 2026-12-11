"""Verification Gate 2: independent OAuth slots and mocked Helix/EventSub."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
# Case modules deliberately lack the test_ prefix: full discovery runs each once.
from audience_auth_cases import *  # noqa: F403
from audience_transport_cases import *  # noqa: F403

if __name__ == "__main__":
    unittest.main(verbosity=2)

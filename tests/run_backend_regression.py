"""Current Python regression suite; archived Streamlit UI has its own history."""
from pathlib import Path
import sys,unittest
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root),str(root/'tests')]
suite=unittest.TestSuite()
for path in sorted((root/'tests').glob('test_*.py')):
    if path.name=='test_audience_ui.py':continue
    suite.addTests(unittest.defaultTestLoader.loadTestsFromName(path.stem))
result=unittest.TextTestRunner(verbosity=1).run(suite)
raise SystemExit(not result.wasSuccessful())

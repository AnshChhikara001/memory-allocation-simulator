import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
# Keep test logs out of the real log file.
os.environ.setdefault("MEMSIM_LOG_DIR", os.path.join(tempfile.gettempdir(), "memsim_test_logs"))

FIXTURES = os.path.join(ROOT, "tests", "fixtures")
DATA = os.path.join(ROOT, "data")


def fixture(name):
    return os.path.join(FIXTURES, name)


def data(name):
    return os.path.join(DATA, name)

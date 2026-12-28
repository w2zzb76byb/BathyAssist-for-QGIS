"""The parent test process removes workspaces after GDAL releases files."""

import os
import tempfile
from contextlib import contextmanager


@contextmanager
def test_dir():
    root = os.environ.get("BA_PARENT_WORK")
    if root:
        yield tempfile.mkdtemp(dir=root)
    else:
        with tempfile.TemporaryDirectory() as folder:
            yield folder


@contextmanager
def prepare_source(filename):
    from pathlib import Path
    import sys

    here = Path(filename).resolve().parent
    root = here.parent if here.name == "tests" else here
    old = sys.path[:]
    sys.path.insert(0, str(root))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    try:
        yield
    finally:
        sys.path[:] = old

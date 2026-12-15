"""EE19: no marker of the project in the branch. The markers file is the project's own and stays outside this public
repository; its path is given by `PROJECT_MARKERS`. The test is skipped without it."""
import os
import subprocess
from pathlib import Path

import pytest

MARKERS = os.environ.get("PROJECT_MARKERS")


@pytest.mark.skipif(not MARKERS or not Path(MARKERS).is_file(), reason="PROJECT_MARKERS not set")
def test_no_project_marker_in_the_repository():
    root = Path(__file__).resolve().parents[2]
    r = subprocess.run(["git", "grep", "-n", "-E", "-f", MARKERS], cwd=root, capture_output=True, text=True)
    assert r.stdout == "", r.stdout[:2000]

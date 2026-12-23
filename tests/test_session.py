"""Run locale-specific assertions, including the historical Japanese tests."""

import runpy
import sys
from bathyassist_qgis import i18n

i18n.LANGUAGE = sys.argv[1]
assert i18n.LANGUAGE in ("ja", "en")
del sys.argv[:2]
runpy.run_path(sys.argv[0], run_name="__main__")

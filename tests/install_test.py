from test_dirs import test_dir
import sys
import runpy
from pathlib import Path
from unittest.mock import Mock
from qgis.core import QgsApplication
from qgis.PyQt.QtWidgets import QMainWindow
from qgis import utils

with test_dir() as d:
    app = QgsApplication([], False, d)
    app.initQgis()
    folder = Path(d) / "python/plugins"
    relative = "pyplugin_installer/unzip.py"
    installer = Path(utils.__file__).resolve().parents[1] / relative
    if not installer.is_file():
        installer = Path(QgsApplication.pkgDataPath()) / "python" / relative
    runpy.run_path(str(installer))["unzip"](sys.argv[1], str(folder))
    sys.path.insert(0, str(folder))
    utils.plugin_paths = [str(folder)]
    utils.iface = Mock()
    utils.iface.mainWindow.return_value = QMainWindow()
    utils.updateAvailablePlugins()
    name = "bathyassist_qgis"
    assert name in utils.available_plugins, utils.available_plugins
    for i in range(2):
        assert utils.loadPlugin(name)
        assert utils.startPlugin(name)
        assert Path(sys.modules[name].__file__).is_relative_to(folder)
        print(
            "clean profile, QGIS unzip, plugin manager, cycle",
            i + 1,
            len(utils.plugins[name].actions),
            "actions",
        )
        assert utils.unloadPlugin(name)

    app.exitQgis()

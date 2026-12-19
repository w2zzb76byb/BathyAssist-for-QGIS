# External software and provenance / 由来と確認範囲

No third-party runtime is redistributed here. Check the exact installed versions, optional components and their notices before redistribution. Do not bundle wheels, Qt, GIS data or native libraries.

|Runtime|Upstream and usual license family to verify|
|---|---|
|QGIS / PyQGIS|QGIS contributors, GPL-2.0-or-later|
|Qt / PyQt via qgis.PyQt|Qt contributors, LGPL/GPL or commercial depending on module. Riverbank PyQt, GPL or commercial|
|defusedxml (only when QGIS Qt is unavailable for XLSX)|Christian Heimes and contributors, PSF license. Tested with 0.7.1. No bundled copy.|
|Python|PSF and contributors, PSF license|
|NumPy / SciPy| respective developers, BSD-3-Clause, separate bundled component notices|
|ContourPy (contours)|ContourPy contributors, BSD-3-Clause|
|Matplotlib|Matplotlib Development Team, Matplotlib license|
|GDAL/OGR / PROJ|OSGeo contributors, MIT-style with component and data exceptions|

Ryuna Abe reports the RiverXS 0.2.9-beta and depth correction 3.1.16/3.1.19 project code was developed with assistance from ChatGPT (OpenAI). Check institution and partner agreements, icon.svg, synthetic fixtures and any adapted snippets independently. Retain upstream notices. See LICENSE for the licence of this plugin.

# BathyAssist for QGIS 0.11.0

> **0.11.0 · Experimental** — Separate plugin ID. Use a fresh QGIS profile, a new project and an empty output folder. Keep the original project, source observations and previous installer. Re-import data for this release. Existing layers, settings and saved runs are not automatically migrated.
>
> **独立した実験版** — 新しいQGISプロファイル・プロジェクト・空の出力先を使ってください。旧プロジェクト、観測原本、旧インストーラーは保管し、原本から再登録します。旧レイヤや設定、解析結果の自動移行には対応していません。


Author: Ryuna Abe  
Development assistance: ChatGPT (OpenAI)

**Experimental · GPL-3.0-or-later** · [Issues](https://github.com/w2zzb76byb/BathyAssist-for-QGIS/issues) OpenAI does not endorse or warrant this plugin.

[日本語](README_JA.md) · [Known issues](FAQ.md) · [Dependencies](THIRD_PARTY.md)

BathyAssist compares repeated sonar surveys. It corrects depths using recorded water levels, samples bed surfaces along fixed transects and estimates changes on shared, supported cells. Check positioning, vertical datum, datum evidence and coverage before reporting a result.

## First run

Use QGIS 3.40–3.x or 4.x with Python 3.10 or newer. The declared version range is broader than our test environment. QGIS Python needs NumPy, SciPy, Matplotlib, GDAL/OGR and PROJ. Contours use ContourPy. Install any missing dependencies through the provider of your QGIS environment. BathyAssist does not install dependencies.

1. Save a copy of the project and keep the old ZIP. In **Plugins → Manage and Install Plugins → Install from ZIP**, select **BathyAssist_for_QGIS_v0.11.0.zip** without unpacking it. A separate QGIS profile can keep an older version available.
2. Restart QGIS. Open **BathyAssist → About BathyAssist**. A Japanese QGIS interface selects Japanese. All other interface languages select English. Restart QGIS after changing the application language. User names, source fields, existing layers and saved figures retain their original text.
3. Select **Synthetic demo** and a writable working folder. Inspect the bed change raster. A typical common area is 678.25 m². Use the [FAQ](FAQ.md) for known differences in volume. Demo coordinates and dates are artificial.
4. Under **06 Create outputs → Four-panel map, PNG and PDF**, select the change layer. The layout opens and both files are saved automatically. The folder and file names include dates and the output type. Repeated exports get a numeric suffix.

## Reading water workbooks

Use a standard XLSX with the first worksheet stored inside the workbook. QGIS supplies the Qt XML reader. DTDs, external worksheet targets, ambiguous parts, encrypted parts and unreadable XML cause the import to stop. Work on a copy if the file needs to be saved again. Keep the original timestamps and vertical datum unchanged.

The limits are 4,096 ZIP entries, 64 MiB per XML part and 128 MiB total across the parts read. Each XML part may have up to 1,000,000 elements and 64 levels. The correction scripts require defusedxml when run without QGIS Qt. The plugin installs no libraries.

## From soundings to a comparison

| Menu | Action and checks |
| --- | --- |
| 01 Import data | Import one headerless WGS84 CSV per survey, with latitude, longitude, depth in m, temperature in °C and Unix milliseconds in that order. Choose area or transect survey. Change any file before importing. Closing the dialog cancels it. |
| 02 Water-level correction | Supply an XLSX file with date, time, water level and optional water surface elevation in columns A–D of the first sheet. A combined timestamp in C and elevation in D is also supported. Verify the UTC offset for the survey. The initial offset is +09:00. Use linear interpolation or previous observations. No extrapolation outside coverage. Without a workbook this step formats timestamps only. |
| 03 Build bed surface | Inspect a single date if useful. Use area surveys for surfaces. |
| 04 Analyse bed change | Choose the earlier baseline and later target. Use two corrected point sets, or two compatible saved surfaces. Point selection does not filter the survey. With saved surfaces only the integration threshold, destination and display settings can change. Incompatible grids require the original corrected points. |
| 05 Cross-sections | Draw lines or detect candidates from transect surveys. Inspect each line, direction and position. Confirm and name lines, then open Research profiles. |
| 06 Create outputs | Change display settings, export maps, generate contours or review derived components. |
| 07 Batch analysis | Combine correction and surface comparison for two raw surveys and a water record containing elevations. |

All inputs in 04 start empty unless you continue from a completion dialog. To reuse data, select the manifest in **01 → Reopen analysis folder**. Keep run folders intact. Filtered, modified or unlinked datasets may be rejected. Previously corrected full CSV data and mapped point layers can also be imported in 01.

## Datum and comparison safeguards

- **No datum name** means no datum was supplied. **Named, unverified** records a label. **Datum verified** reflects evidence recorded by the user. The software cannot validate the truth of that evidence.
- Use **02 → Register vertical datum later** to save an unverified name or supply station, source, verifier and a check against the original record. The new version preserves the numeric CSV. A change in vertical reference, water level or time offset requires a new correction. A shared name alone cannot establish comparability.
- Matching names can populate the shared field. Confirm the dates, datum and common reference water level. Different known datums block comparison. A provisional cross-section can save reference plots only. Quantitative comparison requires verified inputs and shared support.
- For an area comparison without an outer ring, inspect observed support. Acceptance uses the observed domain, which may cover only part of the channel. Unsupported cells remain missing. Deposition is positive and erosion is negative in the difference grid. Erosion volume is shown as a positive magnitude. Net volume equals deposition minus erosion.
- The change map displays target minus baseline before thresholding. Only cells with an absolute change strictly greater than the volume threshold contribute. Shared area includes cells within the threshold.

## Drawing and boundaries

BathyAssist boundaries are hollow even when selected. Exclusions use dashed lines. Grid lines are limited to the applicable cells. The centre rule still counts whole cells and a boundary cell may extend beyond the polygon. Changing layer style does not alter area or volume.

A supported cell contributes its whole square area. The local EN intersection audit records counted area beyond the perimeter, counted area inside exclusions and uncounted interior including gaps. See boundary_audit in area/metadata.json and the dated boundary_cells.csv. With no outer polygon, there is no estimate of missing interior area. Changing the appearance cannot correct the integral. Outside volumes are estimates from the same centre values and threshold. Missing locations have no assigned elevations.

Input winding can affect legacy on-edge tests. New surface computations can opt into counterclockwise orientation for all rings, with a 5 nm contact tolerance for segment crossing. The intended convention includes outer points and excludes points on hole boundaries. The original setting remains the default. Both modes retain full cell area and require interpolation support. Independent research profiles retain their original boundary treatment. Saved surfaces inherit their edge policy. Windows desktop focus and Qt 6 still require interactive verification.

Save the project to retain the work root. Both zero coordinates default to missing. Registered inputs inherit the policy. Reprocess from the original if this changes. In 03/04/07 set the root, draw an outer ring or a hole, right-click vertices, Backspace to undo, Enter to save or Esc to cancel. Edit a copy by clicking a vertex then its destination. Optional inside-only isolation changes the neighbour population. Unsupported areas stay missing.

In 06 choose the original bed layer. Native orthographic WGS84 GeoTIFFs use metres and north-up rows. Float64 NaN means missing. Support codes are −1 outside, 0 unsupported, 1 first or single, 2 second, 3 common. Four-connected islands are retained by default. Review IDs before excluding single or common cells in derived copies only. Clear the list to restore. Original totals and layouts remain unchanged. ContourPy uses fully supported quads and no smoothing. Depth is reference minus bed. Change is later minus earlier. Keep diagnostic comparisons local. This version needs interactive testing on Windows, Linux and macOS.

## Transects and plots

Manual lines require two different endpoints. Select candidates and choose **Confirm selected candidates and save as**. Each name must be unique in this set, with 1–64 characters. Avoid a leading =, +, - or @. Renaming a confirmed layer creates a new file and retains section identities. Each exported section uses a sequence number and a sanitised name.

* In 03/04/07 drag left to pan, right-click to add/select, Enter to save, Esc to cancel. Ctrl+Z/Y undo and redo. The alternative mode uses left-click to add, middle drag to pan and right-click to finish.
* Open the first item in 05. Detect one survey at a time, select matching lines with Ctrl or use the map picker. Check the locations independently of the IDs. The editable thresholds are suggestions only. The default normalizes weights by day and then candidate. The principal axis of the weighted direction outer products is independent of endpoint reversal. Projected overlap uses intersection length divided by total span. RMSE is based on perpendicular midpoint residuals. This does not estimate GPS accuracy. Check the result, edit or reverse, select lines explicitly and confirm to a new GeoPackage.
* In the next item in 05, choose a target, optional earlier layer and saved sections. Area TIN/IDW uses corrected points. Choose a boundary for comparisons. Direct projection also accepts raw points for single-day relative profiles. Reproduce the origin and support settings explicitly. Display controls reuse calculated profiles. IQR shows the middle half of coordinate medians in each bin and is not an uncertainty interval. Red indicates deposition, blue erosion. Areas in square metres use supported calculation intervals only. Export writes PNG, PDF, original and simplified CSV and local JSON including provenance. Hiding comparison does not remove source information.
* 06 can restyle a run without recalculation. Select cells on the source bed before opening GIS export to omit entire connected components. Verify the IDs and request a separate derived layout. The source run and sections remain unchanged. Clear IDs to restore. Do not distribute survey outputs or local diagnostics.

In **Display and save**, show either date or both. Hiding one date changes the figure only. View **Axes and quality** to adjust the scale and resolution. The full computed profile determines areas. The simplified display polyline and vertical exaggeration do not affect integration. The output spacing alone does not indicate survey accuracy.

## Files, support and privacy

The machine-readable folders, schema keys, support codes and identifiers stay stable across languages. The descriptive grid CSV column class follows the UI language for new runs. For automated comparisons, read the numeric support and delta_m fields with the recorded threshold. Some internal quality keys, earlier run records and legacy correction logs retain Japanese text.

Use synthetic data when reporting an issue. Share only the reviewed RX diagnostic line, versions, steps and expected behaviour. Avoid actual coordinates, maps, file paths, personal names, survey data and full logs. This experimental tool has no promised support schedule. Verify results independently before use.

### Survey times in 0.11.0
Same-day surveys automatically show local time ranges in layer names and figures. For other dates and single surveys, use the survey time menu to enable each separately. Confirm settings to refresh recognised automatic names. Re-export existing figures. Same-day comparisons require complete, strictly ordered time ranges. Sample filenames use ASCII.

# BathyAssist for QGIS 0.22.0-dev6

## Combine soundings and water observations in dev6

- Use 01 to register a single file, or open **Multiple…** in 02 or 07. Merge parts of one survey only. Use separate slots for two surveys in 07. Both inputs accept CSV, TSV, TXT and XLSX in any combination. Legacy XLS is unsupported. Soundings can also use a supported ZIP containing exactly one bathymetry.csv or depth_map_data.csv. Text may use UTF-8 or CP932 with comma, tab, semicolon or whitespace separators.
- Standard sounding CSV and water XLSX keep the native parsers. For other column layouts or units, enable mapping for those formats in the advanced settings. Other formats prompt for review before processing. Check sheet, delimiter, rows, units (m, cm or mm), clock, dates and offset. Raw positions must be WGS84 decimal degrees. Sounding timestamps can use UNIX seconds or milliseconds, one datetime or separate date and time columns.
- Choose one station and vertical datum. Keep exact matching for split records. Use weighting only with a defensible observation model. Review the gap limit and survey coverage.
- After a merge, **BathyAssist / Merged inputs** contains a non-spatial water table and/or raw points. Open the attribute table to inspect observations. Raw points start hidden if corrected points were also created. Select these entries in 02 or 07 without picking the files again. The gauge weights, tolerance and gap limit are restored. Check correction settings and sounding uncertainty on each run.
- Keep the entire run directory and original files. To restore a run in another project use 01. Re-run older merges once from the original data to create the new layers. The merged_inputs folder may contain unmodified native files, including additional sheets and coordinates, or normalized copies. Check before sharing. The first conversion is recorded under input_conversions in manifest.json. Broken links, modifications and subset filters block reuse.

## Compose multiple backgrounds

Load the project layers first. In 03 depth prints, 05 plan previews and PNGs or 06 standard and derived four-panel maps, enable backgrounds and select one layer. Another row appears if candidates remain. The topmost selected layer in the QGIS Layers panel draws in front. For example, put a GeoTIFF at 40% above aerial imagery at 100%. Fill the required combined credit last. Backgrounds are only for display and do not supply elevations or affect calculations.

## Import corrected XYZ and transform coordinates

Use **01 → Full corrected CSV / XYZ** to register points or export them in another CRS. Use the XYZ button in **03** to grid one bed or in **04** to compare two surveys, optionally including storage. Choose the area survey method. No sonar time alignment or transect detection is needed.

1. Choose XYZ… beside each input. Select a CSV, TSV, TXT, XYZ or XLSX table. Choose the sheet or text separator (comma, tab, semicolon or whitespace) and check the header setting. Text accepts UTF-8 or CP932. Use finite decimal numbers with a decimal point. Remove formulas and thousands separators from selected columns.
2. Map east/longitude, north/latitude and Z separately. For Japanese surveying X=north and Y=east, assign Y to east and X to north. Verify the axes and the source horizontal CRS against the original survey.
3. Select the actual source CRS. Geographic coordinates use decimal degrees. Projected values use the CRS native units, including US survey feet where defined. Optionally select a second CRS for an extra point CSV. Analysis uses WGS84 longitude and latitude. The project CRS and local analysis grid do not change.
4. Select bed elevation (positive up), positive depth or negative depth. Z units are independent of XY units. Choose m, cm, mm, international ft (0.3048 m) or US survey ft (1200/3937 m). For depths enter a constant reference water elevation in metres. Positive depth is subtracted and negative depth is added to this reference. Elevations need no water reference.
5. Supply the vertical datum and an optional survey date (YYYY-MM-DD). Preview the first point before accepting. Review the mapped columns, extent, units, elevations and warnings in the final summary. Each survey can use its own mapping and CRS, including separate sheets of one workbook. Compare only elevations on the same verified vertical datum.
6. Open the result folder. See the normalized CSV and point GeoPackage for the WGS84 points and bed elevations in metres. Each xyz_1 or xyz_2 folder includes conversion.json with the source hash, mapping (zero-based columns), units and operation record. Optional converted.csv preserves the original record number. source_x_east and source_y_north are in mapped east/north order. target_x and target_y use the destination CRS in GIS order.

Only registered terrestrial 2D horizontal systems with usable QGIS operations are supported. Check projection zones, units and surveyed control points. Missing operations, unsupported grids or detected ballpark fallback can prevent conversion. Reported operation accuracy is separate from observation uncertainty. No vertical datum or geoid conversion, gauge error budget, observation time inference or tidal correction is performed. Bed analysis retains the existing local EN constraints including origin latitude −80 to 84° and longitude −179.8 to 179.8°. Exclude polar, antimeridian or very extensive surveys.

## Storage and water surface area

Use the bed elevation map in **03** for one survey. For two dates select corrected points or compatible saved beds in **04**, or raw soundings and water data in **07**. Storage is optional and off by default.

1. Check the vertical datum, evidence, order of surveys, outer boundary, exclusions, grid and support. Enter the same datum name for the bed and stages. For comparisons, both surfaces are restricted to the intersection of supported cells.
2. Select **Calculate storage and H–V / H–A curves**. Use horizontal water elevations H in metres in that datum. Set lower and upper levels and a positive step. The target defaults to the upper level. Both bounds and the target are evaluated exactly even between steps. A target outside the interval extends the table. At most 2,001 levels are allowed.
3. Check the default seed, the lowest supported cell of A. If a separate depression is deeper, specify WGS84 latitude and longitude within the intended pool. The same cell is used for both dates. Inspect seed_cell_lat_lon and the polygon. A dry seed gives zero connected capacity even if another pool is wet. Check this before interpreting a 100% loss.
4. An optional vertical offset shifts the entire bed up and down, re-evaluating connectivity. These scenarios show sensitivity and do not supply confidence bounds. Optional grid tests change one factor at a time, switching TIN and IDW, doubling cell width or shifting half a cell east and north. Review changes in support as well as volume. The physical seed stays fixed. Unavailable alternatives carry a reason. Regridding requires original corrected points.
5. Open the PDF from the result window and enable the initially hidden inundation layer in QGIS. A dry result has an empty layer.

Eligibility is decided at cell centres. Use full local EN cell areas even at boundaries and for TIN samples. At each H count only cells strictly below H connected to the seed via shared edges. Diagonal neighbours, missing cells, exclusions and cells exactly at H do not pass water. Sum cell areas for A(H) and depth times cell area for V(H). Connection across a sill adds the newly accessible depths in full. Plot lines join samples. Evaluate levels of interest directly, especially near jumps.

Active storage is V(upper) − V(lower). Loss at a common level is V(A) − V(B), positive for a decrease. Divide by V(A) and multiply by 100 for percentage loss, left blank if V(A) is zero. At target level, loss equals net bed rise over cells wet in both surveys plus water in A-only cells minus water in B-only cells. This can differ from net sediment volume over the full domain. Thresholds and minLoD affect sediment summaries only.

The model assumes a level pool in instantaneous equilibrium. It does not simulate trapped water after drawdown, sloping stages, hydraulic routing or operations. Check missing terrain, banks above measured water and contact with support edges. No capacity is inferred outside supported terrain. Results are provisional if the boundary, datum evidence or observed water range is missing, or if support is insufficient for the requested range.

Outputs under **area/storage** include curves.csv, summary.csv and storage.json with settings, seed, support, hashes and numeric results. See the parent metadata.json for boundary coordinates. For paired inputs target_change.csv reconciles storage loss with changes in the wet footprint. Optional outputs are curves.png, curves.pdf, inundation.gpkg (EPSG:4326) and sensitivity.csv. Inspect location data, dates and identifiers before sharing.

## Automatic weighting of independent water gauges

1. In 02 or 07 open **Multiple…** beside the water file input. **Keep exact matching for parts of a single instrument log.** Enable **Weight simultaneous readings** only for independent instruments observing the same water level at one site and datum. Supply one workbook per device.
2. Confirm time alignment, datum and independence. Supply a justified positive tolerance in metres for the full spread of simultaneous readings. This check precedes averaging and is separate from uncertainty.
3. **From instrument standard uncertainty** uses a positive standard uncertainty u in metres per instrument. Values of 0.005 and 0.010 give a weight ratio of 4 to 1. Check the meaning of any manufacturer ± specification before use. A tolerance or expanded uncertainty is not itself a standard uncertainty.
4. **Estimate from simultaneous readings** uses elevations at the exact milliseconds shared by all instruments. It requires at least three independent instruments and 30 common times. Differences between two instruments alone cannot separate their variances. An unstable fit stops the run. Equal and manual weights do not estimate u.
5. Preview weights and inspect offset and anomaly flags before proceeding. Flags neither correct biases nor discard readings. Review sources and diagnostics in water_merge.json.
6. Enter the independent standard uncertainty of corrected depth in metres. A blank means unknown and explicit zero allows a water-only trial. Retain the all-row corrected CSVs. Select **Use corrected point uncertainties** in 04 or 07, or in the minLoD tab after a comparison in 05. Do not enter depth a second time in additional u.

[Model and limitations](MINLOD.md)　One uniform threshold is applied to the comparison. Check shared bias and vertical datum separately.

## Multiple sounding CSVs

Select **Multiple…** beside the first sounding input in 02, then **Add files…**. Originals are preserved.

- **Individual surveys (shared reference)** in 02 saves each file as a separate survey, including sets of three or more. Leave the second slot empty. Check the shared gauge, time offset, settings and water coverage for every survey. Without water, 02 only aligns time.
- **Merge as one survey** joins parts of the same acquisition. Check the survey, instrument, UTC offset and correction settings. In 07 select parts independently for each side. Keep separate sites and campaigns apart.
- Parts are sorted by time. Matching sets of positions, depths, temperatures and counts at the same millisecond across files are retained once. Conflicting or unverifiable overlaps stop processing. Repeated pings within a file are preserved. Tracks break at file boundaries.
- Review survey_merge.json and the row maps such as merged_01_rows.csv. Use input_slot for selection order and survey_index for the chronological ID in the combined points CSV. The all-row correction CSV and point layer include survey_source_id, source_csv_row and track_segment_id. Protect filenames and observation details when sharing.

## Manual relative weighting of simultaneous levels

Exact matching is the default. Only enable **Weight simultaneous readings** in the multiple water file dialog for justified small differences on the same gauge and datum. Enter a positive **Tolerance (m)** and a positive **Relative weight** per workbook.

- At each exact millisecond, the full range of each measured field must fit the tolerance before averaging. Larger differences, conflicting values in a single workbook or inconsistent datums stop the run. Weights do not combine observations at different times.
- The mean is the sum of the weighted readings divided by the sum of their weights. With a tolerance of 0.020 m and weights of 1 and 3, readings of 11.100 m and 11.120 m give 11.115 m. Equal weights give the arithmetic mean. Identical readings count once at the highest weight. Where an elevation-only sheet contributes to differing elevations, the relative level is left blank.
- Weights control influence. They do not estimate accuracy or correct systematic bias. The example values are for testing only. Use water_merge_id in the water CSV to look up the original readings, weights, inclusion flags and result in weighted_observations in water_merge.json.

## Working with multiple water files

**0.22.0-dev6 · Experimental local test build**　Contact ryuna.abe.dev@gmail.com

1. Keep your earlier installer and use an empty project, a separate profile and a fresh output folder. In tool 02 or 07 (batch analysis) choose **Multiple…** beside the water file input, then **Add…**. Select two or more files from one gauge. You can add files from other folders. There is no fixed file count cap. Reading and sorting observations requires time and memory.
2. Check the selected sheet of each workbook. Use A date, B time, C relative level and optional D elevation, or C timestamp and D elevation. Enable water column mapping for nonstandard workbooks. Use metres, a single gauge, UTC offset and known vertical datum. These are user declarations. Do not mix elevation data and relative-only series.
3. Enter the same datum for every file and the correction form. You can fill blanks from row 1. Keep evidence of the datum separately. Enter the maximum permitted interval in seconds, e.g. 300 for a five-minute series. Confirm the conditions, press OK and review the summary. Remove all rows and press OK to clear, or choose a single file.
4. Merged timestamps are compared in milliseconds. The legacy single-file A/B format rounds to whole seconds, so subsecond data can yield different times. At least two distinct times are required. By default, shared numeric fields at equal times must match exactly. Gauge zeros inferred from paired levels and elevations may span up to 0.01 m for rounded sheets. Conflicts or incomplete readings stop the run.
5. Intervals up to the limit are eligible. Both linear and previous-value correction skip the interior of longer gaps. Endpoints remain eligible. Rows marked gap or outside_range have no corrected depth or bed elevation. A single workbook retains the previous warning and interpolation policy. Without water, 02 only aligns time.
6. Review water_merge.json, the manifest and water_source_id plus source_excel_row in the water CSV. The local log includes input names, hashes, ranges, counts, duplicates, datum and gaps. You can save the first conflict locally if a merge fails. Review identifiers before sharing.


Open About BathyAssist for the user guide and GitHub Issues. Copy environment copies only the OS family and software versions. Nothing is submitted automatically. Keep field data, locations and personal information out of public issues.

## 0.22.0-dev6　Sharing section comparisons

In 05, calculate a confirmed or repeat comparison. Choose **Report ZIP** on the display and export tab. The default is **Off**. Save one, selected or all sections. Standard reports are saved first. Review the ZIP path and expand the file list before confirming. Declining or cancelling keeps the reports. No automatic upload takes place.

|Option|Contents and limits|
|---|---|
|Summary without locations or dates|Only summary.csv and settings.json. Section numbers start at 1 for this export. No names, positions, dates, free text, figures or source IDs. Values can still identify a survey. Share only the summary ZIP.|
|Full reports|Only this run's plots, tables, analysis.json and applicable comparison and minLoD files. These may contain dates, positions, paths and notes.|

**Include AI analysis guide** adds a bilingual README.txt to either ZIP by default. With minLoD, use factor 1 for the chosen limit and 0 for the baseline. The five rows per section are sensitivity scenarios. Never add them together. With minLoD off, a single row reports unfiltered length and areas with blank threshold fields. Select only sections with shared support for summary export. Single surveys allow full reports only. Previews retain their reference plots. Area results in 04 keep the standard folder output.

Use 090113, 09:0113, 0901:13 or 09:01:13 for the same time. Full-width forms and up to three fractional digits are accepted. End A before starting B. Check the chosen section, windows, exclusions and half-width when a count is zero. Check gaps and station ranges if both counts are positive without shared support. Differences use B − A. Use CSV precision for calculations.

### Minimum level of detection

Open minLoD after a confirmed comparison or a repeat in 05. For bed surfaces use the integration threshold in 04. Choose a manual limit in metres or propagate standard uncertainties. Compare five thresholds on fixed support. See [method and exports](MINLOD.md). Repeat windows accept 090113 or 09:01:13 and include both ends.

### Repeat / differences

Calculate a confirmed comparison or choose two non-overlapping time windows on one corrected day. Open Repeat / differences for length-weighted elevation statistics and direct sounding offsets. See the [comparison guide](COMPARISON.md) for definitions, output units and limitations.

### Saving sections and checking sampling

Select Common span to intersect the source projections on each final axis, or Shortest common to centre the shortest such length within each span. Both operate at 100%. Red dashes mark extensions beyond the intersection. Check observed support after calculation. Automatic width can use a separate maximum per group. Lower and upper limits (0.1 to 5 m by default) also apply after blending.

Choose sounding layers and a survey date. Daily estimates use positions per layer, even outside the view. Set the margin to the analysis max gap. Blue points are inside, orange points are beyond the ends and grey points are outside. The selected row limits colouring to one line. With no selection the union is shown. Imbalance is the absolute difference in side counts divided by all candidates including on-axis points. Review one-sided samples, empty bands and overlap including margins. Elevation, boundary, isolation and track filters can change actual membership. Layers are counted separately. Above 200,000 points or 12 million point-line pairs per layer in the query, estimates are withheld. Verify actual sampling CSVs.

Check usage rights and enter the background credit before PNG export. The save dialog identifies matching confirmed layers in the current project by names, oriented endpoints and widths, including hidden layers. It does not search disk. Check the receipt and open the folder or Profiles. Direct mode shows the saved widths. Turn off planned widths to restore manual input. For mixed widths read context.band_half_by_id or profiles[].metadata.settings.band_half_m in analysis.json. The global band_half_m is null.

### Interactive plan preview

Open **05 → Survey plan demo** or select original candidates and open **Compare plans**. In the second tab, enable **Background** (off by default) and choose a project layer. If another layer is available, **+ Add background (optional)** appears. The top entry in the QGIS Layers panel draws in front. The transparency slider affects the entire stack (0% original, 100% hidden). With multiple layers the bottom starts at 100% opacity and upper layers at 70% so the lower image shows through. Each manual opacity setting stays with its layer until you close the dialog. Credit all backgrounds in the PNG credit field (160 characters total). Choose sounding layers separately. Online maps can disclose the viewed area to providers. Check usage and attribution terms. The artificial survey does not depict a real site.

New detections can select matching candidate points by survey hash. Recheck point layers after reopening or upgrading. Overlay points are unfiltered, not the profile sample. Dimensions in metres show perpendicular spacing between parallel proposals and endpoint length. Turning off Plan hides dimensions and bands. Use the table when labels cannot fit. Select a row to highlight the corresponding line in magenta. Scroll to zoom, drag to pan and use Fit all to reset. Display controls affect the preview only and reset on reopening. Recalculate after editing planning constraints.

### Compare both synthetic transect surveys

Keep the two original plan demo raw layers and the confirmed lines. In 05 open the profile dialog, choose confirmed comparison and click **Add corrected points for both demo days**. Choose a working folder. A new plan_pair_… folder holds the synthetic workbook and results. If already registered, select SYNTH-100 on January 1 and 2 in that order. Select direct line mode and the saved lines, calculate and save all. Raw soundings remain available for single-day direct profiles.

Both demo days sample the same bed with an assumed water elevation of 100 m. This reference applies only to these fixtures. Sampling positions and aggregation can produce apparent changes even with full support. Use verified water observations and a common vertical datum for field surveys.



Choose **05 → Survey plan demo** to compare spacing, length and sampling half-width against the existing transect workflow. See [methods and outputs](PLAN.md).


Raw area survey → 03 for an uncorrected depth map. Choose a site when prompted. Changing water levels affect raw depths. Use 02 first for corrected maps.

> **0.22.0-dev6 · Experimental** — Same plugin ID as BathyAssist 0.15.3 and 0.11.0. Use a fresh QGIS profile, a new project and an empty output folder. Keep the original project, source observations and previous installer. Re-import data for this release. Existing layers, settings and saved runs are not automatically migrated.
>

## Which map in 03?

- Choose depth for distance down from the water surface. Raw soundings use the observed water surface. Corrected soundings use the reference surface.
- Choose bed elevation for the height of the bed. Use one corrected area survey with water surface elevations. A reference surface at 10 m and corrected depth of 2 m give a bed elevation of 8 m. Add contours in 06 by selecting bed elevation and enabling contours.
- For changes, supply two corrected surveys directly in 04. Check the vertical datum and common support.

### Multi-day times and the support panel

- In Survey time display, enable Always show times in layer names and select OK. Both endpoints of multi-day records include the date. Check for gaps separately. Custom names are preserved. Continue registering one day per sounding survey for comparisons.
- In four-panel basemap copies, the lower-right panel shows the map outside the perimeter and inside exclusions. Grey means neither survey supports the cell within the domain. Standard copies retain white outside. Generate a new map in 06 to update previously exported figures.

### Reading the scale and starting another task

- In new four-panel layouts from 06, the bottom-right scale applies to all four maps on that page. The basemap copy has a wider view and its own scale. The bar follows the top-left baseline map. Recheck all four scales after manually editing a layout.
- If a task is running, wait for it to finish and retry the action. Blocked requests are not queued. The cancel command remains available.

## Optional basemap in 06

Add georeferenced rasters to QGIS. Select “Also save with basemap” on the four-panel form. For derived maps, enable four panels first. Choose a raster. Another row appears if more are available. Layers higher in the QGIS Layers panel draw in front. For example, place an elevation GeoTIFF at 50% opacity above an aerial photo at 100%. Each raster starts at 70%. Changing the selection clears the credit field. Enter the combined credit last (110 characters total). Check reuse terms. Existing online layers may make requests when rendered. The default is off.

Standard files are saved first. Additional PNG and PDF copies ending in _basemap use the same centre across all four panels, with the width and height of the view enlarged by 20% for context. Results and analysis extent stay unchanged. Choose a version from the notification. Check the credit and coverage in the exported files.


Author: Ryuna Abe  
Development assistance: ChatGPT (OpenAI)

**Experimental · GPL-3.0-or-later** · [Issues](https://github.com/w2zzb76byb/BathyAssist-for-QGIS/issues) OpenAI does not endorse or warrant this plugin.

[日本語](README_JA.md) · [Known issues](FAQ.md) · [Dependencies](THIRD_PARTY.md)

BathyAssist compares repeated sonar surveys. It corrects depths using recorded water levels, samples bed surfaces along fixed transects and estimates changes on shared, supported cells. Check positioning, vertical datum, datum evidence and coverage before reporting a result.

## Area maps from 01 to 03, with optional correction in 02

1. Choose **01 → Import with column mapping** for CSV, TSV, TXT, XLSX or a supported sounding ZIP. Confirm the first row, columns A–Z, units and UTC offset. For a ZIP, include one bathymetry.csv or depth_map_data.csv. The mapping dialog accepts UTF-8 and CP932 CSV up to 64 MiB after decompression. The original and mapping are retained. For uncorrected soundings, skip to step 5. A device header spelled longtitude is recognized. Resolve ambiguous fields manually. Invalid coordinate reasons refer to the original import. Further correction uses blank cells for unusable coordinates. Check units when normalized timestamps are ambiguous or height headers mention cm or mm.
2. For water workbooks select the worksheet, row interval, date column or starting date, time, stage and optional elevation. Heights share one unit. Check any date suggested from the sheet name. Only enable rollover for verified midnight crossings. An ambiguous timestamp needs the original export.
3. In 02, turn sound speed correction off if temperature is unavailable. Missing or invalid positions retain usable time and depth in the full table. They have no geometry. With no valid locations there is no corrected map layer. Stage alone supplies no bed elevation.
4. Use **02 → Review, exclude or restore points** to drag across a graph, refine inclusive local times or use an earlier map selection. Inspect red marks, enter a reason and save a copy. Undo with Ctrl+Z. Restore the previous snapshot from the filtered layer. This preserves the reference and recalculates coordinate counts. Recreate maps from the copy.
5. Use **03 → Map raw or corrected depths** on an area survey. For raw points, choose the site if prompted. Positive depth_raw_m with valid coordinates includes water level changes. The zoom in 01 and the current selection do not limit processing. For corrected points, only valid, unflagged, in-range positive depth_ref_m values contribute. Coincident WGS84 coordinates use the median. A linear TIN in local orthographic metres uses a default maximum edge of 10 m, nearest distance of 5 m and a 4 million cell limit. Review those limits for each site. Cell spacing and contour interval both start at 0.10 m. Check banks and gaps with an outline and holes. Cell centres determine coverage.
6. Save the QGIS project to retain styles and the optional A4 layout. Each new map folder contains depth_m.tif, optional isobaths.gpkg, depth_map.json and optional print/depth.pdf and print/depth.png. Compare bed changes in 04 only after checking the vertical reference and shared coverage.

## First run

Use QGIS 3.40–3.x or 4.x with Python 3.10 or newer. The declared version range is broader than our test environment. QGIS Python needs NumPy, SciPy, Matplotlib, GDAL/OGR and PROJ. Contours use ContourPy. Install any missing dependencies through the provider of your QGIS environment. BathyAssist does not install dependencies.

1. Save a copy of the project and keep the old ZIP. In **Plugins → Manage and Install Plugins → Install from ZIP**, select **BathyAssist_for_QGIS_v0.22.0-dev6.zip** without unpacking it. A separate QGIS profile can keep an older version available.
2. Restart QGIS. Open **BathyAssist → About BathyAssist**. A Japanese QGIS interface selects Japanese. All other interface languages select English. Restart QGIS after changing the application language. User names, source fields, existing layers and saved figures retain their original text.
3. Select **Synthetic demo** and a writable working folder. Inspect the bed change raster. A typical common area is 678.25 m². Use the [FAQ](FAQ.md) for known differences in volume. Demo coordinates and dates are artificial.
4. Under **06 Create outputs → Four-panel map, PNG and PDF**, select the change layer. The layout opens and both files are saved automatically. The folder and file names include dates and the output type. Repeated exports get a numeric suffix.

For 05 profiles, corrected inputs now omit heights marked for review or missing clearance in a supplied quality flag column. Time, geometry and original files are preserved. If affected, recompute old profiles using the same lines and settings before reporting cross-sectional changes. Previous outputs are never rewritten automatically.

## Reading water workbooks

Use a standard XLSX with the first worksheet stored inside the workbook. QGIS supplies the Qt XML reader. DTDs, external worksheet targets, ambiguous parts, encrypted parts and unreadable XML cause the import to stop. Work on a copy if the file needs to be saved again. Keep the original timestamps and vertical datum unchanged.

The limits are 4,096 ZIP entries, 64 MiB per XML part and 128 MiB total across the parts read. Each XML part may have up to 1,000,000 elements and 64 levels. The correction scripts require defusedxml when run without QGIS Qt. The plugin installs no libraries.

## From soundings to a comparison

| Menu | Action and checks |
| --- | --- |
| 01 Import data | Use one WGS84 CSV per survey with latitude, longitude, depth in m, optional temperature in °C and Unix seconds or milliseconds. Map fields when in doubt. Choose area or transect survey. Change any file before importing. Closing the dialog cancels it. |
| 02 Water-level correction | Supply an XLSX file with date, time, water level and optional water surface elevation in columns A–D of the first sheet. A combined timestamp in C and elevation in D is also supported. Verify the UTC offset for the survey. The initial offset is +09:00. Use linear interpolation or previous observations. No extrapolation outside coverage. Without a workbook this step formats timestamps only. |
| 03 Build bed surface | Choose the depth map or bed surface for a single area survey. Stage alone allows a depth map. |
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

### Survey times in 0.22.0-dev6
Same-day surveys automatically show local time ranges in layer names and figures. For other dates and single surveys, use the survey time menu to enable each separately. Confirm settings to refresh recognised automatic names. Re-export existing figures. Same-day comparisons require complete, strictly ordered time ranges. Sample filenames use ASCII.

### Working with sites

Column hints show common integer parts from up to 4096 rows, skipping zero, missing values and -9999. Verify assignments. Zoom alone retains all sites. In 01 choose a single-site copy and destination to use only located rows at that site. The hidden original retains all rows. Reopen zoom to restore all sites. Saved files remain. In 03 set a destination before drawing the boundary.

### Working with 0.22.0-dev6

- In 01 choose one timestamp column and leave Date empty or select the same column. Check bounds, date, units and time zone. Times alone still require a start date. EL.m headings suggest using the level as elevation. Verify this before importing. EL keeps milliseconds. Combined timestamps for relative levels must be within 1 ms of a whole second. The 1904 date system remains unsupported.
- In 03 enable A4 and the optional basemap. Select one or more project rasters as in 06. The top layer in the QGIS Layers panel draws in front. Set opacity for each, then enter the combined credit (110 characters total). Ordinary files are saved first, followed by print/depth_basemap.pdf and the corresponding PNG. Online layers can request tiles from their provider. Check reuse permissions, credits and missing tiles.
- Area calculations show stage, approximate progress and elapsed time. Indexing may delay cancellation.
- In 05 turn on preview shading with both dates visible. Datum offsets may mimic changes. Preview figures remain for review only, without area totals.

### Open a saved figure

- For A4 exports in 03, use **Open PDF**, **Open image (PNG)** or **Open output folder**. Select the standard or basemap copy when both are available. If only the basemap export fails, the standard copy remains available with a warning.
- In 05 choose a saved section. Preview figures retain their datum warning and cannot be used for formal quantities. In 06 the section images are PNG only. Use the existing notification at the top of the layout to open a four-panel export.
- A button opens one file in its default application. Close or press Esc to continue without opening anything. The layout notification also disappears on its own. If opening fails, check the displayed folder, file and default application.

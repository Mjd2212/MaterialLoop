# MaterialLoop

MaterialLoop is a local-first business-to-business construction byproduct planner. Import a housing development's material schedule, see input quantities beside estimated byproducts, review possible applications in construction and other industries, and inspect potential buyer/supplier relationships. A structured supplier-offer register is secondary to the project report.

Preparing a hackathon entry? See [HACKATHON_SUBMISSION.md](HACKATHON_SUBMISSION.md) for a paste-ready description, Theme Track paragraph, naming ideas, and a timed 2:30 demo-video outline.

## Run it (Windows)

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). During setup, tick **Add Python to PATH**.
2. Open this project folder and double-click **`run.bat`**. The app starts in a separate command window and a browser tab opens; keep the **MaterialLoop server** window running while you use the demo.
3. If the browser does not open, visit **http://127.0.0.1:8000**.
4. Close the **MaterialLoop server** window (or press Ctrl+C) to stop the app.

No packages, account, API key, database server, or internet connection are required to run it. The optional Google Fonts connection only changes the typeface; the app has local fallbacks.

## Project planner demo

The app opens on the **Dashboard** for a ready-to-explore 50-home estate. Its quantities are illustrative, not a standard bill of materials. Use the tabs to keep the project workflow focused:

1. **Dashboard** ranks possible on-site reuse opportunities and estimated purchase/disposal value, shows potential buyer leads, and summarizes indicative reuse carbon. These are planning estimates, not measured savings.
2. **Material report** shows each scheduled input, its quantity and estimated byproduct, and conditional construction or cross-industry applications. Expand the saved-project selector or download the report as CSV.
3. **Outcomes tracker** records completed on-site reuse, redistribution, or recycling actions. Choose a mapped material line, enter the quantity and (if known) costs supported by company records, then save. The form checks the estimated remaining byproduct and requires a matched partner for off-site transfers. New entries persist locally in `data/project_outcomes.json`.
4. The tracker graph separates company-reported entries from the clearly labelled sample scenarios. Financial values are only the amounts entered by the company; carbon is an illustrative virgin-material estimate for reuse/redistribution only, not a verified LCA or carbon credit. Recycling is not assigned carbon savings. Different material units are never added together.
5. In **Historical estimating data** under the tracker, enter the measured waste quantity for a completed real project line, plus its project-record source or a report citation and URL. Actual-waste observations are stored separately in `data/material_observations.json`; recovery outcomes are not treated as waste measurements. The fictional sample project cannot contribute training data.
6. **Business network** demonstrates symbiotic buyer/supplier leads between fictional organizations. **Supplier register** is a separate structured list of business offers. **Import schedule** accepts your own CSV or the built-in estate example.
7. To use your own project, export the materials spreadsheet as **CSV**. Use one material per row and include headers for `material`, `quantity`, and `unit`. Optional columns are `phase` and `waste_factor_percent`. The template can be downloaded from the planner. Names like `product`, `item`, or `material_name` can be used in place of `material`; `qty` can be used in place of `quantity`.
8. Upload the CSV or paste its contents into the box. Add the project name, number of homes, and location, then select **Analyze schedule**. An analysis is saved locally and appears in the saved-project selector.
9. Unknown material names are flagged and receive **no guessed factor or route**. Add a factor in the optional `waste_factor_percent` column for a project-specific estimate, or review the material name and rules before relying on it.

This prototype imports CSV exports, not scanned photographs, PDFs, or native Excel workbooks. A true scan/OCR step would need a separate document-reading feature.

## What the engine does (and does not do)

- Matches schedule names against explicit, editable construction material rules in `data/waste_rules.json`. More specific names (for example, *recycled aggregate*) take precedence over broader names (*aggregate*).
- Connects opportunities with explicit compatibility tags, not word similarity: a route's input tag must match a business's declared material-acceptance tag. For processing routes, an output tag must also match both the processor's listed output and a downstream business's accepted input before the report shows the next step. For example, clean plasterboard can match a gypsum recovery processor first; only recovered gypsum is then linked to the agricultural or mushroom-substrate businesses.
- Shows the business that can receive the material as a processor separately from a business that may use its processed output. Each link carries its own material, process, and acceptance caveats. A route without a compatible business remains a conditional application idea, not an invented buyer.
- Treats material names conservatively. The most-specific unique rule wins; if equally specific aliases point to different rules, the row is left unmatched for review. Flat-glass offcuts are distinct from composite window units, PET film is distinct from unspecified packaging film, and ceramic floor tiles are not assumed to be roof tiles.
- Match quantities are gross planning estimates in the schedule's original unit, not confirmed available stock, processor yield, or buyer-accepted quantity. A potential match still requires a specification, condition, contamination, legal-status, transport, and recipient check.
- Estimates a byproduct as `schedule quantity x applied waste factor`. The report shows the calculation, the default planning factor, and whether a project override was used. Quantities use the same units as the source schedule.
- Lists example routes: reuse on this project, reuse elsewhere, recycling, or other-industry applications. Each cross-industry route states its processing, quality, and acceptance caveats.
- Demonstrates B2B matching among fictional **Willow Grove Developments Ltd**, **Field & Furrow Agricultural Cooperative**, **Northbank Timber Recovery Ltd**, **Avon Circular Aggregates Ltd**, **RePoly Circular Works Ltd**, and **West Country Metals Recovery Ltd**. Partners can be both buyers and suppliers. Matches use explicit material tags and stated requirements, not general word similarity. A match means "potential lead to verify", not an order or confirmed acceptance.
- The dashboard's internal-reuse values and carbon figures use editable, illustrative benchmarks in `data/impact_factors.json`. They are not project quotations or verified life-cycle assessments. The tracker keeps these opportunities separate from company-reported outcomes. Sample tracker scenarios are clearly labelled and do not count as actual company activity.
- The optional historical estimator is an experimental, transparent non-negative linear regression: actual waste is modelled from the scheduled material quantity and project home count. It pools rows by material rule, unit, and project, and only activates with at least five distinct comparable projects, five project-level observations, and three different home counts. Otherwise the familiar rule-based factor remains in use. Data from the project being estimated is excluded to avoid training on its own result.
- Only enter measured, sourceable waste quantities. External report figures require a citation and URL; incompatible units or unmatched material names are not mixed. Data is kept on this computer and is not sent to a service. The experimental model is a hackathon starting point, not a validated forecasting system; it does not yet include construction method, design, weather, procurement, or other project drivers.
- The original planning-factor fallback does **not** infer a standard quantity per home or multiply schedule quantities by the home count. The experimental model uses home count as a separate feature only after enough sourced history exists. The app does not measure site waste automatically or verify material condition; actual quantities must be entered from records.
- Labels unmatched materials for review instead of inventing a result. Factors and recommendations are planning assumptions and require project-specific validation.

The organizations and offers are fictional demonstrations. A match does not establish that the material is clean, legally transferable, commercially available, safe, or accepted. In particular, plasterboard gypsum needs specialist recovery before any soil or agricultural use; construction timber must be sorted and untreated for proposed bedding or biomass routes; plastic film, pipe, and textile feedstocks must not be mixed; and soil and glass uses require testing and an accepting processor or receiving project. Confirm permits, waste/product status, specifications, contamination, transport, and acceptance with qualified professionals before acting.

## For a quick local check

With Python installed, run `py -3 -m unittest discover -s tests` from this folder. To start the app from a terminal instead of `run.bat`, run `py -3 server.py`.

## Where data lives

- `server.py` - dependency-free HTTP API and local web server.
- `public/` - app interface and styles.
- `data/demo_schedule.csv` - example 50-home estate material schedule.
- `data/waste_rules.json` - name matching, default factors, byproduct labels, and ranked example routes.
- `data/industry_routes.json` - cross-industry uses and the checks required for each proposed route.
- `data/b2b_partners.json` - fictional buyer/supplier organizations, accepted material tags, and stated needs.
- `data/impact_factors.json` - illustrative planning benchmarks for dashboard opportunity estimates and reuse carbon indicators.
- `data/project_outcomes.json` - illustrative tracker scenarios. Company-reported outcomes are saved separately in the ignored local file `data/project_outcomes_store.json`.
- `data/material_observations.json` - locally saved measured material-waste observations with their project and source provenance; this file is excluded from version control.
- `data/projects.json` - saved project analyses, created the first time a project is analyzed.
- `data/materials.json` - seeded supplier register. New offers are saved separately in the ignored local file `data/materials_store.json`.

Local project data is kept out of the public code repository. The server binds to `127.0.0.1` only, so the demo is available on this computer and is not published to the internet.

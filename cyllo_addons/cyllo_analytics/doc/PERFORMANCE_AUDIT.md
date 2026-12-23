# cyllo_analytics — Performance Audit

**Scope:** `cyllo/cyllo_analytics` (Python models, controller, wizard, hooks, data/security XML, asset bundle, JS/OWL front end).
**Method:** the findings (Parts A-C) come from a static code review, with Odoo 19 core behaviour checked in `odoo/` (read only). Line numbers in those parts are against the tree **as it was before the fixes**. The fixes were applied afterwards and verified: see **Part D** for what changed, what was measured, and what was deliberately left alone.
**Severity:** **High** = visible slowdown or resource blow-up on normal use, or affects every user. **Medium** = hurts at realistic data volumes or on a specific feature. **Low** = small, config-time, or only bites at scale.

---

## 0. Priorities at a glance

Fix these first; they give the most for the least work.

| # | Item | Where | Why first |
|---|------|-------|-----------|
| 1 | Remove the debug file write and INFO logging in `sql_execute` | `models/dashboard_config.py:321-330` | Runs on **every chart query**; blocking disk I/O to one shared `/tmp` file |
| 2 | Alert watchers run the full SQL inside every create/write of the watched model | `models/dashboard_alert.py:161-247` | Slows core business models (sale.order, account.move, ...) for all users |
| 3 | Heavy libraries and CDN scripts sit in the global `web.assets_backend` bundle | `__manifest__.py:87-99` | Costs **every backend page for every Odoo user**, not just analytics users |
| 4 | Cap rows and add a statement timeout in `sql_execute` | `models/dashboard_config.py:256-336` | Unbounded result sets are serialised and shipped to the browser |
| 5 | Public share endpoint recomputes everything per hit | `controllers/dashboard_public_share.py:660-721` | Unauthenticated, uncached, runs all sheet queries serially |
| 6 | Batch field creation in the XLSX import wizard | `wizard/import_xlsx_wizard.py:344-368` | One full registry rebuild **per column** |
| 7 | Cache / slim `get_data(model_id)` (`fields_get()` of the whole model) | `models/dashboard_sheet.py:330-344` | Called once per joined table and again from several dialogs |
| 8 | Replace `ir.model` N+1 in `dashboard.sheet.table.model_id` | `models/dashboard_sheet.py:1677-1684` | One extra query per table per sheet on every dashboard load |

Front-end priorities (details in Part B):

| # | Item | Where | Why first |
|---|------|-------|-----------|
| 9 | Heavy libraries and CDN scripts in the global backend bundle (B1.1-B1.3) | `__manifest__.py:91-99` | About 3.7 MB of JS plus blocking third-party requests on every backend page |
| 10 | ECharts instances and sub-apps never disposed (B8.1, B10.1, B11.1) | `graph_tile.js`, `edit_dashboard.js`, `presentation_editor.js` | Memory leak on every navigation |
| 11 | Dashboard listeners never removed (B6.1) | `js/mixin/cy_dashboard_mixin.js:29,49-51` | Each visit keeps the whole dashboard alive |
| 12 | Hidden-tab heartbeat and double refetch on filter change (B8.2, B8.3) | `cyllo_dashboard.js`, `graph_tile.js` | N tiles × SQL RPCs every 2 min and twice per filter |
| 13 | Sheet editor RPC waterfall and duplicates (B2.1) | `js/cyllo_sheet.js:822-841,476-487` | 4× presets, 3× global filters, 2× SQL per load |
| 14 | KPI icon picker (2,535 hidden items) and reactive row sums (B3.1, B3.2) | `KpiSheet.js`, `kpi_sheet.xml` | Re-patched on every keystroke |
| 15 | World-map chart re-downloads 5.5 MB per render, and 17.6 MB help GIF (B4.1, B1.5) | `charts/world_map.js`, `presentation.xml:28` | Multi-MB transfers on normal screens |

---

# Part A — Backend (Python / ORM / SQL)

## A1. The chart query path (`dashboard.config.sql_execute`)

Every tile on every dashboard load goes through this method, so small costs here are multiplied by the number of tiles and users.

### A1.1 Debug file write and INFO logging on every query — **High**
- **Where:** `models/dashboard_config.py:321-330`
- **What:** each call logs the full SQL at INFO, writes `new_query` and `params` to `/tmp/dashboard_sql_debug.txt` (mode `'w'`, synchronous), then logs the result length.
- **Impact:** a dashboard with N tiles does N file writes per load. All workers write the same path, so they contend and overwrite each other. The query text and its parameters also end up in a world-readable temp file. Log volume is 2-3 lines per query.
- **Fix:** delete the file write. Use `_logger.debug` for the SQL and drop the "====" banner lines.

### A1.2 No row cap and no statement timeout — **High**
- **Where:** `models/dashboard_config.py:328-329` (`cr.execute` then `dictfetchall()`); `models/dashboard_sheet.py:104` (`limit` defaults to `0` = unlimited); `get_config_data` (`:166-186`) only applies a limit when the global setting is switched on.
- **Impact:** a raw (per-row) chart or table over a large table fetches every row into Python, serialises it to JSON and sends it to the browser, which then has to render it. Custom SQL from the query editor has no timeout, so one bad query can hold a worker and a DB connection until `limit_time_real`.
- **Fix:** enforce a server-side maximum (append/replace `LIMIT`, or `fetchmany`), and `SET LOCAL statement_timeout` around the query.

### A1.3 `cr.rollback()` inside an RPC — **Medium**
- **Where:** `models/dashboard_config.py:335`
- **Impact:** a failing query rolls back the **whole request transaction**, not just the query. Use a savepoint (`with self.env.cr.savepoint():`) so a bad chart cannot undo other work in the same request. `process_query` (`:509-515`) has the opposite problem: no rollback at all after an error.

### A1.4 Per-query model lookup and rule compilation — **Medium**
- **Where:** `models/dashboard_config.py:271-294`
- **What:** every call does `ir.model.search([('table_name','in',tables)])`, then `model._search([])` for each model to compile record rules, then several regex rewrites.
- **Impact:** repeated identical work for every tile on every load. `ir.model.table_name` (`models/ir_model.py`) has no index.
- **Fix:** cache the `tables -> models` mapping (`ormcache`) and index `table_name`.

### A1.5 `sql_execute_multi` / `execute_query_d` — **Medium** (dead code, but the subscription is live)
- **Where:** `models/dashboard_config.py:496-522`; client side `static/src/js/mixin/cy_dashboard_mixin.js:49,134`
- **What:** named "asynchronously" but runs all queries one after another inside the single RPC, then publishes **full result rows** to one shared bus channel `"CY:ANALYTICS"` (`:507`). No current JS call site uses it (grep found none), but every dashboard session still subscribes to the channel and filters by `payload.channel`.
- **Impact:** if used, result sets are written into `bus_bus`, and every open dashboard receives every user's results. The listener cost is paid even though nothing sends.
- **Fix:** remove it, or use a per-user channel and batch the results.

## A2. Public share endpoint

### A2.1 Full recompute on every unauthenticated request — **High**
- **Where:** `controllers/dashboard_public_share.py:660-721`
- **What:** each hit runs `dashboard.get_data()` and then **each sheet's SQL serially** under `sudo()`, with no caching and no throttling.
- **Impact:** anyone holding the link can hammer it and fan out into N queries per request. `res[:limit]` (`:696`) trims **after** fetching the full result.
- **Fix:** cache the payload per token for a short TTL, put `LIMIT` into the SQL rather than slicing, and rate-limit.

### A2.2 Token lookup is unindexed — **Low**
- **Where:** `models/dashboard_share_link.py:31`; search at `controllers/dashboard_public_share.py:662,727`
- **Fix:** `access_token = fields.Char(index=True)` (or a unique constraint).

(The share *page* front-end problems are in Part B, section B5.)

## A3. Alerts and automations

### A3.1 Watchers evaluate the full alert query inline on every create/write — **High**
- **Where:** `models/dashboard_alert.py:161-226` (`_update_automation`), `:234-247` (`_evaluate_alert`)
- **What:** for every model touched by the sheet it creates a `base.automation` (`on_create_or_write`) whose server action runs `browse(id)._evaluate_alert()`. That executes the sheet's whole aggregate query (`cr.execute(query)`, `dictfetchall()`), may send notifications, does a `dashboard.config.search` and a bus message, then writes `last_run`.
- **Impact:** it runs **synchronously inside the transaction of whoever wrote the record**. One alert on `sale.order` adds a full aggregation query to every sale-order create/write by every user, including imports and scheduled jobs. A failing query leaves the PG transaction aborted (no savepoint, `:246`), which can break the user's own save.
- **Fix:** mark the alert dirty and evaluate it from a cron or a queued trigger (`ir.cron._trigger()`), deduplicated per sheet. Wrap evaluation in a savepoint.

### A3.2 Hourly cron is sequential, un-deduplicated and always notifies the UI — **Medium**
- **Where:** `models/dashboard_alert.py:229-232`, `:355-366`; `data/ir_cron_data.xml`
- **What:** `search([])` over all alerts; one query per alert (the same sheet query is repeated for each user's alert, because uniqueness is on `(sheet_id, user_id)`); everything in one transaction; then a `refresh_graph` bus message is sent to the owner on **every run, even when nothing changed**.
- **Impact:** open dashboards re-query every hour for nothing. One failing query poisons the transaction for the alerts after it.
- **Fix:** group alerts by sheet and run each query once, use a savepoint per alert, only notify on state change, process in batches.

### A3.3 Rebuilding automations on each alert edit — **Medium**
- **Where:** `models/dashboard_alert.py:161-226`, plus `write` (`:146-159`)
- **What:** each relevant write unlinks all automations and creates a new server action plus automation per model. In core, every `base.automation` create/unlink calls `_unregister_hook()`/`_register_hook()` and sets `registry_invalidated = True` (`odoo/addons/base_automation/models/base_automation.py:690-696`), which makes **every worker reload its registry**. There is also an `ir.model.fields.search` per measure inside a loop (`:197`).
- **Fix:** update in place and only rebuild when the watched model set actually changes; resolve fields with one query.

### A3.4 Synchronous SMTP and per-recipient fan-out — **Medium**
- **Where:** `models/dashboard_alert.py:454-460` (`mail.mail.create(...).send()`), `:412-442`
- **Impact:** `.send()` connects to SMTP inside the transaction that triggered the alert, so the user's write waits on the mail server. Per recipient it also creates a `mail.notification` and sends three bus messages.
- **Fix:** drop `.send()` (let the mail queue cron deliver), and batch notifications/bus messages.

## A4. Sheet model (`dashboard.sheet`)

### A4.1 `get_data(model_id)` returns `fields_get()` of the whole model — **High**
- **Where:** `models/dashboard_sheet.py:330-344`; called per joined table in `get_sheet_data` (`:1471`), and from `FieldTraversalDialog.js:35,42` and `model_viewer.js:99`.
- **What:** `model_obj.fields_get()` builds metadata (labels, selections, translations) for every field, then the code filters to stored fields in Python. No caching.
- **Impact:** for large models (sale.order, account.move, product.template) this is hundreds of fields per call, repeated for each joined table and each dialog open.
- **Fix:** `fields_get(attributes=[...])` with only the keys the UI uses, and cache per `(model, lang)`.

### A4.2 `dashboard.sheet.table.model_id` is an N+1 — **High**
- **Where:** `models/dashboard_sheet.py:1677-1684`
- **What:** a **non-stored** compute that runs `ir.model.search(...)` once per record. It is pulled in whenever tables are read without a field list: `dashboard_config.py:197` (`get_data` on every dashboard load), `dashboard_sheet.py:1456` and `:1637`.
- **Impact:** a dashboard with 20 sheets and 2 tables each issues about 40 extra queries per load.
- **Fix:** store it, or compute it in a batch with `ir.model._get_id` (cached), or read the tables with an explicit field list that excludes it.

### A4.3 `_compute_query` writes inside a stored compute — **Medium**
- **Where:** `models/dashboard_sheet.py:209-286` (write at `:232`, `self.env.company` at `:215`)
- **What:** the stored compute assigns `col.query = ...` on the axis records, which writes inside a compute and can re-trigger recomputation. It also reads `self.env.company` without `@api.depends_context('company')`, so the stored value is whichever company triggered the first compute.
- **Fix:** move axis query building out of the compute (or compute it on the axis), and add the context dependency.

### A4.4 `update_data` (save sheet) does one-at-a-time ORM work — **Medium**
- **Where:** `models/dashboard_sheet.py:347-573`
- **Specifics:** a `search` per global option (`:531`); a `create` per new filter (`:443`); colour mappings and annotations are **deleted and recreated on every save** even if unchanged (`:543-565`); `config.sheet_ids.ids` loaded per config (`:427`); a write per option record (`:410`).
- **Also:** the screenshot (`vals["image_1920"]`, `:352`) is written on each save, which makes `image.mixin` regenerate the 1024/512/256/128 variants (PIL work plus 5 attachments).
- **Fix:** diff against existing rows and batch; only send/write the image when it changed.

### A4.5 Reads that over-fetch — **Medium**
- `get_data` in `dashboard_config.py:194-198` reads `table_ids.read()` and `axis_ids.read()` with **all** fields (including large Text fields like `monetaryInBase` and `variable_configs`). Pass explicit field lists.
- `get_dashboard_sheet` (`dashboard_sheet.py:1546`) does `self.read()[0]`, which includes `image_1920` and its derivatives. `create_duplicate` searches `ir.model` per table (`:1601`).
- `fetch_data` (`:1623-1645`) reads all fields of tables and axes for one sheet.

### A4.6 `fetch_sheet_data` — **Low-Medium**
- **Where:** `models/dashboard_sheet.py:1349-1440`
- Runs sheet queries serially, calls `_global_filter_where` (a `search` per sheet, `:1293`), loads all sheets of matching configs (`:1384`). No row cap (see A1.2).

### A4.7 AI helpers — **Medium** (AI feature only)
- **`base_prompt_generator`** (`:660-679`) tokenises the whole prompt **up to 26 times** (one per cut percentage). Tokenise once and slice the token list instead.
- **`count_gpt_tokens`** (`:611-628`) calls `tiktoken.encoding_for_model` on every call and is called again on each response (`:1171,1223,1252`). The first call can download the vocabulary from the network. Keep one cached encoder and set a local cache dir.
- **`_gather_anomaly_evidence`** (`:788-941`): `sudo().search(domain, limit=500)` on a possibly unindexed `=` domain, then reads `display_name` for each record.
- **`_holiday_check`** (`:944-983`) builds a full country holiday calendar on each click.
- **`anomaly_utils.score_series`** (`models/anomaly_utils.py:246`): in the weekday branch, for each point it rebuilds a list of the other points in that weekday group and takes two medians, which is roughly O(n²/7). `_parse_date` (`:64-82`) tries several `strptime` formats per label, twice. Both scale with unbounded chart rows.

## A5. Dashboard config model

### A5.1 `_compute_users_ids` and `write` — **Medium**
- **Where:** `models/dashboard_config.py:126-140` and `:552-569`
- **What:** the stored compute loads every user of every selected group (`group_ids.mapped('user_ids')`, so a group like Internal User means all employees) and rewrites the whole m2m with `Command.set`. It also writes its own dependencies (`user_ids`, `group_ids`, `:139-140`) from inside the compute. `write` then loops over all users and calls `user.write({'group_ids': ...})` **per user** (`:566`).
- **Impact:** each `res.users.write` with `group_ids` calls `ir.model.access.call_cache_clearing_methods()` (core `res_users.py:634-636`), i.e. a registry cache invalidation per user.
- **Fix:** link all missing users to the group in one write on the group, and keep the compute free of side effects.

### A5.2 `save_position` / presentation `save_layout` / `reorder_slides` — **Low-Medium**
- **Where:** `dashboard_config.py:359-361`; `presentation_deck.py:468` and `:485-488`
- One `write` per item on every drag or resize, and one `deck_id` read per slide in `reorder_slides`. Combine with client-side debounce (Part B).

### A5.3 Menu tree helpers — **Low-Medium**
- `get_app_menus` (`dashboard_config.py:611-621`): one `search` per menu node (N+1). Do one `search_read` for the whole app and build the tree in Python.
- `create_menu_with_sequence` (`:660-662`): rewrites every sibling's `sequence` with its own write; each `ir.ui.menu` write clears the menu cache for all users.

### A5.4 `create` — **Low**
- `dashboard_config.py:525-546`: four `env.ref` calls and four separate `res.update` writes per record; build the four `Command.create` values and write once.

### A5.5 `import_data` — **Low**
- `dashboard_config.py:408-487`: `ir.model.search` per table (`:462`) and `_resolve_preset` search per axis. Cache the lookups per import.

### A5.6 Theme colours N+1 — **Low**
- `models/dashboard_theme.py:62-64`: `browse(val).name` per colour gives one query each, on every `get_sheets` and every share view. Use `self.theme_color_ids.mapped('name')`.

## A6. Presentations and notes

### A6.1 `get_presentation_slides` loads full image binaries to produce a boolean — **Medium**
- **Where:** `models/presentation_deck.py:246` (`"has_image": bool(item.image)`)
- **Impact:** reading `item.image` fetches the attachment from the filestore. Because records are prefetched, **all images of all items** are loaded into memory just to compute `has_image`.
- **Fix:** check attachment existence (`search_count` on `ir.attachment`) or add a stored boolean.
- **Related:** `fields.Image` at `:401` has no `max_width`/`max_height`, so originals are stored unscaled.

### A6.2 `presentation_sources` is unbounded — **Medium**
- **Where:** `models/presentation_deck.py:130-200`
- With no config it returns **every** sheet and **every** note including full `note_html` (`:149-150`). Even with configs it returns every note body. Page it, or return note ids/summaries and fetch bodies on demand.

### A6.3 `notes_history` — **Low**
- `models/dashboard_sheet_note.py:233`: unbounded search returning full HTML for every note of the sheet.

## A7. Import wizard (`import.xlsx.wizard`)

### A7.1 One registry rebuild per imported column — **High**
- **Where:** `wizard/import_xlsx_wizard.py:344-368` (`IrModelField.create(field_vals)` inside a loop, plus a `search` per column at `:346`)
- **What:** `ir.model.fields.create` re-initialises the model in the registry and updates the schema on every call (core `ir_model.py:1043-1081`: `_setup_models__` plus `init_models`). A 30-column file triggers 30 of them.
- **Fix:** collect the values and create all fields in a single `create([...])`; resolve existing fields with one search.

### A7.2 Whole workbook in memory, several times — **High** for large files
- **Where:** `:184` (`load_workbook` **without** `read_only=True`, just to preview about 100 rows — the earlier call at `:112` does use `read_only=True`), `:415` (again non-read-only), `:438` (`list(sheet.iter_rows(...))`), `:409` (`list(reader)`); the file is base64-decoded three times (`:107,149,396`).
- **Impact:** memory spikes and possible worker kill on big spreadsheets.
- **Fix:** `read_only=True` everywhere and stream rows.

### A7.3 Single giant create and per-cell overhead — **Medium**
- `:516`: one `DynamicModel.create(vals_list)` for all rows (one huge batch, no chunking).
- `:453`: `self.column_lines[index]` inside the per-cell loop builds a recordset for every cell (rows × columns). Precompute `types = [l.field_type for l in self.column_lines]` once.
- `:489-496`: one `search`/`name_search` per distinct many2one value.

## A8. Other model-level items

| ID | Item | Where | Sev |
|----|------|-------|-----|
| A8.1 | `record_count` is a non-stored compute running `search_count([])` per row on the list view (N full `COUNT(*)` scans) | `models/custom_imported_table.py:41-49` | Low-Med |
| A8.2 | `post_init_hook` writes `table_name` one `ir.model` record at a time (about 1-2k writes) plus a trigger that issues an extra `UPDATE` per insert | `hooks.py:36-38`, `:43-81` | Low (install only) |
| A8.3 | `get_sheets` reads `banner_id.image_1920` on every dashboard open | `models/dashboard_config.py:167-168` | Low |
| A8.4 | `get_config_data` returns `sheet_types.search_read([])` with all fields on every sheet-editor open | `models/dashboard_sheet.py:180` | Low |

## A9. Missing indexes — **Low now, grows with data**

Core Odoo 19 does **not** index Many2one columns by default (checked in `odoo/orm/fields.py`: only `company_dependent` fields get an automatic index), and none of these declare `index=True`. They are used as `WHERE ... IN` in One2many reads and as FK targets on cascade delete:

- `dashboard.sheet.filter.sheet_id`, `dashboard.sheet.table.sheet_id`, `dashboard.sheet.axis.sheet_id`, `dashboard.sheet.axis.preset_id`
- `dashboard.sheet.global.sheet_id` / `.global_filter_id`
- `dashboard.sheet.option.dashboard_sheet_id` / `.dashboard_config_id`
- `dashboard.global.filter.dashboard_config_id`
- `dashboard.sheet.color.mapping.sheet_id`, `dashboard.sheet.annotation.sheet_id`
- `dashboard.alert.sheet_id` / `.user_id`, `calculation.preset.sheet_id`, `dashboard.theme.color.theme_id`
- `dashboard.share.link.dashboard_id` and `.access_token`
- `ir.model.table_name` (see A1.4)

(`dashboard.sheet.note`, `presentation.slide` and `presentation.item` already index theirs.)

---

# Part B — Front end (JS / OWL / XML / assets)

Paths in this part are relative to `static/src/` unless they start with `__manifest__` or `controllers/`. Items marked "(checked)" were re-read against the code after the first review pass.

## B1. Asset bundle and static weight

### B1.1 Heavy vendored libraries are in the global backend bundle — **High**
- **Where:** `__manifest__.py:91-99` (`web.assets_backend`)
- **What:** `static/lib/*` and its sub-folders are added to the bundle every backend page loads: `echart.min.js` (1.0 MB), `eChart/ecStat.min.js` (1.3 MB), `moment.js` (0.6 MB, **unminified**), `jsPdf.min.js` (0.3 MB), `html2canvas.min.js` (0.2 MB), plus CodeMirror (about 0.2 MB) and GridStack.
- **Impact:** about 3.7 MB of vendored JS is downloaded, parsed and evaluated for **every Odoo user on every backend page**, including people who never open analytics. Most of it is only needed when a chart, sheet editor or export is actually used.
- **Fix:** move these into a separate bundle (for example `cyllo_analytics.assets_lazy`) and load it with `loadBundle`/`loadJS` when the analytics action mounts, or on first export click for `jsPDF`/`html2canvas`. `moment` is only used in `js/cyllo_dashboard.js` and `js/mixin/cy_dashboard_mixin.js`; Odoo 19 already ships luxon.

### B1.2 External CDN scripts inside the bundle — **High**
- **Where:** `__manifest__.py:93-96, 98` (reveal.js + two reveal CSS files from jsDelivr, markdown-it from unpkg, ecStat from jsDelivr)
- **Impact:** Odoo cannot concatenate external URLs, so these become separate third-party requests on every backend page load (extra DNS/TLS, blocking). If a CDN is slow or blocked, the whole backend suffers, and air-gapped installs fail.
- **Fix:** vendor them under `static/lib/` and lazy-load them with the rest of B1.1. `static/lib/reveal/` is already vendored but is not what the bundle uses.

### B1.3 Two full ECharts builds are loaded, and the "ecStat" file is not ecStat — **Medium** (checked)
- **Where:** `__manifest__.py:97` (`static/lib/*` includes `echart.min.js`, ECharts **5.4.4**) and `:99` (`static/lib/eChart/ecStat.min.js`, 1.3 MB). The second file is misnamed: it is ECharts **6.0.0**, not ecStat.
- Both define `window.echarts` and the later one (6.0.0) wins, so about 1 MB is parsed and executed for nothing, and the app is in practice running on ECharts 6.0.0. The real ecStat (`chart_maker.js:945`) only comes from the CDN line at `:98`.
- **Fix:** drop the superseded 5.4.4 build, rename the 6.0.0 file to what it is, and vendor the real ecStat locally (B1.2). Other modules (`cyllo_sale_analytics`, `cyllo_ai`) use the global `echarts` from this bundle, so ECharts itself must stay eagerly available or move behind a shared loader.

### B1.3a Other facts about the CDN assets
- `web.assets_web` includes `web.assets_backend` and its template calls the assets without `defer_load`, so the external URLs are emitted as plain blocking `<script src>`/`<link rel=stylesheet>` in `<head>`, ahead of the Odoo bundle.
- Where each is used: reveal.js only in `js/presentation_maker.js:20,120`; markdown-it only in the AI modals (`chatThread.js:56`, `explain_with_ai_modal.js:169`, `explain_anomaly_modal.js:56`); ecStat only in `chart_maker.js:945`. All three are only needed on specific screens, so they can be lazy-loaded.
- Usage of the other eager libraries: `moment.js` at `js/cyllo_dashboard.js:274` and `js/mixin/cy_dashboard_mixin.js:146-155` (unminified build with all locales, while Odoo 19 ships luxon); `jsPdf` at `cyllo_dashboard.js:736` and `explain_with_ai_modal.js:379`; `html2canvas` at `cyllo_dashboard.js:741`, `explain_with_ai_modal.js:374` and `cyllo_sheet.js:1731` (export only); CodeMirror only in `editor/SQLEditor.js:15`; GridStack in `edit_dashboard.js:98` and `presentation_editor.js:633`.

### B1.4 Test tour in the production bundle — **Low**
- **Where:** `__manifest__.py:166` adds `static/src/tests/tours/dashboard_onboarding.js` to `web.assets_backend`. Tours belong in `web.assets_tests`.

### B1.5 Very large media files — **High** (one of them is loaded eagerly)
- `js/presentation/presentation.xml:28` renders `img/presentation_help.gif` (**17.6 MB**) inside the hidden tooltip of the presentation view. A hidden `<img>` still downloads, so opening the presentation view pulls 17.6 MB.
- No reference was found (grep over `js`, `xml`, `scss`, `views`, `data`) for: `img/sheet_help.gif` (13.8 MB), `video/presentation_help.mp4` (5.5 MB), `video/sheet_helper.mp4` (7.8 MB), `img/banner/banner_6.svg` (3.2 MB), `img/banner/banner_3.svg` (1.5 MB), `img/world_map.png` (1.4 MB). They are dead weight in every install; `static/src` is 56 MB, of which img/video/assets are about 55 MB.
- **Fix:** replace the GIF with a short compressed mp4/webm, render it only when the tooltip opens (`t-if`), and delete unreferenced media.

## B2. Sheet editor (`js/cyllo_sheet.js`, `xml/cyllo_sheet.xml`)

### B2.1 Serial RPC waterfall with duplicate calls on every load — **High** (checked)
- **Where:** `_loadConfig` (`js/cyllo_sheet.js:822-841`), `updateData`/`get_sheet_data` (`:1859-1943`), effects at `:476-487`.
- **Chain before the first chart paint:** `orm.search('dashboard.sheet', [])`, then `get_config_data`, then `get_all_presets`, then `get_sheet_data`, then `get_all_presets` again, then `sql_execute`. The first four are independent and can run in `Promise.all`.
- **Duplicates on every load, Discard and pager move:**
  - `get_all_presets` runs **4 times** (`:840`, `:1938`, and the effect at `:483` on mount and again after the models load). The effect is keyed on `models.length`, so it also fires once per table added.
  - `get_templates` runs 2 times from the same effect.
  - The `dashboard.global.filter` `searchRead` (`:1821`) runs **3 times** (via `setTableSave`, via the effect at `:479-481`, and in `_refreshSheet`). That effect also depends on `state.limit`, so every limit edit re-fires it.
  - `sql_execute` runs twice: `_refreshSheet` calls `genQuery()`, which changes `previewQuery` and fires the effect at `:476-478` (`generateChart`), and `:848` then calls `generateChart()` again.
- **Fix:** run the independent loads together, load presets/templates/global filters once, and drop the redundant `generateChart()` call.

### B2.2 Result rows live in deep reactive state — **High on large results**
- **Where:** `:1368-1385` (`this.ChartData.data = { data, ... }`)
- **Impact:** GraphTile, Table and KpiSheet read every row through Owl's reactive proxy. `ChartMaker` makes about 6 passes over the rows, `TableMaker` writes N×M proxied values (B5.1), `KpiSheet` sums them about 9 times per render (B3.2). It starts to hurt at a few thousand rows.
- **Fix:** wrap the result in `markRaw(data)` (replace the object instead of mutating it).

### B2.3 Unstable props re-render every `FieldList` on every sheet render — **Medium-High**
- **Where:** template `xml/cyllo_sheet.xml:239-242, 265-267, 291-295`; getters `dimensions`, `measures`, `presetItems` (`:1482`, `:1697`, `:1581`; `presets` at `:1490`, `presetTemplates` at `:1513`); `get style()` (`:2203`, passed to GraphTile at xml `:657`).
- **What:** these getters return a fresh array/object each render, so Owl's shallow props comparison never skips `FieldList` or its `DragItem` children. A title keystroke (`t-model="state.name"`, xml `:100`), each `ChartData.data` replacement, or a dirty-flag flip re-renders every field of every joined model.
- **Side effect:** `FieldList`'s effect on `[this.props.data]` (`js/cyllo_sheet.js` FieldList, about `:73-76`) reassigns `state.data`, which causes a second render and resets `state.search = ""`.
- **Fix:** memoise the getters (compute when inputs change) or pass stable references.

### B2.4 Field list search and rendering do not scale — **Medium**
- **Where:** FieldList `:66-88`; `xml/cyllo_sheet.xml:839-847`
- **What:** `t-foreach="state.data" t-key="field_index"` renders one `DragItem` component (about 16 props) per field with no virtualisation, no cap, and no debounce on `t-model="state.search"`. Each keystroke renders the full list with stale data, then the effect swaps in the filtered list and renders again (two full patches per keystroke, index keys).
- **Impact:** joins of 3-5 models give hundreds to thousands of items.
- **Fix:** filter in a getter instead of an effect-plus-copy, key by field name, debounce, and cap or virtualise the list.

### B2.5 `generateChart` re-runs SQL for small changes, with no stale-response guard — **Medium**
- **Where:** `:984-988` (saving an annotation patches `ChartData.data` and then calls `generateChart()` again), `:1020` and `:1034` (anomaly toggle / sensitivity re-run the SQL), `:1339-1342` (`score_anomaly_points` sends the **whole result set** back to the server), `:2119-2120` (`onClickSheetType` calls `genQuery` and `generateChart` while the effect also fires).
- **Impact:** an extra `sql_execute` plus a second chart rebuild per such action, and a payload that grows with row count. No request token, so rapid edits give overlapping calls that resolve out of order and rebuild the chart each time.
- **Fix:** cache the last rows and re-score/re-render from them, and add a request counter to discard stale responses.

### B2.6 `isDirty`/`configSignature` is evaluated 3 times per render — **Low-Medium**
- **Where:** template `:41, 46, 51`, js `:1837`, `:2067`; definition `:2030-2062`.
- Each evaluation runs `JSON.stringify` over dimension, measure, groupBy, orderBy, where, joinData, colour mappings and annotations. A few KB each, but it multiplies by renders and is the hot path for the title keystroke. Memoise it.

### B2.7 `onSave` reloads everything sequentially — **Low-Medium**
- **Where:** `:1790-1797`: `orm.search`, then `updateData(true)` (`get_sheet_data` + `get_all_presets`), then `globalFilters()`, all in sequence, then every `query_data` array is replaced.

### B2.8 Repeated O(fields) work — **Low**
- `setFields()` (`:1441-1476`) rebuilds the whole field list and reassigns `state.fields` for each model added; `setModelFromTable` (`:2719`) calls it inside the join loop (`:2378-2393`), giving O(joins × total fields).
- `getGlobalFilters` (`:2262-2267`) filters all fields per global filter, runs up to 3 times on load, and again per render in the filter modal (xml `:440-443`).

### B2.9 SQL editor resets on every update — **Low** (checked)
- **Where:** `js/editor/SQLEditor.js:26-28`. `onWillUpdateProps` calls `doc.setValue(nextProps.value)` on every parent re-render even when the text is unchanged. That resets the CodeMirror document, cursor and undo history and forces a relayout on each sheet render while the query view is open. Guard with `if (nextProps.value !== this.code.doc.getValue())`.

### B2.10 Field autocomplete — **Low**
- `js/sheet_filter/field_auto_complete.js:59-68` and `fieldAutoComplete.xml`: `onInput` filters all options per keystroke with no debounce, and `t-on-focus="onInput"` opens the full unfiltered list with index keys and no cap.

## B3. KPI builder and KPI tiles

### B3.1 Icon picker renders 2,535 hidden `<li>` and re-patches them on every render — **High** (checked)
- **Where:** `xml/kpi_sheet.xml:104-111`; `js/KpiSheet.js:528, 540-543`.
- `t-foreach="IconClass" t-key="icons_index"` with one new click closure per item sits permanently in the DOM; the popup is only hidden by a CSS class toggled with `classList`. It is re-patched on every KpiSheet render: each digit typed in the target (`t-model="state.target"`, xml `:126`), each icon-search keystroke (xml `:98`), and the title cascade (B3.3).
- **Fix:** render it behind a state flag (`t-if`) and cap or virtualise it.

### B3.2 `kpiData` / `kpiTarget` are O(N) per access and read about 9 times per render — **Medium**
- **Where:** `js/KpiSheet.js:420-442, 466-484, 582-587`, effect dependency `:388`; template uses `xml/kpi_sheet.xml:177, 194, 197, 245`; `js/kpi_sheet_chart.js:37-59` repeats this for every dashboard KPI tile.
- Every access loops over all rows through the reactive proxy; `kpiTarget` also writes `state.kpiTarget` from inside the getter (`:439`).
- **Why N is large:** a dropped measure has no aggregate, so `_applyMeasureAggregates` returns the raw column (`js/cyllo_sheet.js:1235`). The KPI query then returns every row (up to the limit) and the browser sums them.
- **Fix:** compute once per data change, or push `SUM` into the SQL so a KPI returns one row.

### B3.3 KPI changes ping-pong with the parent — **Low**
- `js/KpiSheet.js:392-397`: `onSaveData` pushes to `CylloSheet.onUpdate` (`js/cyllo_sheet.js:2724`), which sets `state.kpiValue`: an extra full parent render per name/target change, and a title keystroke re-enters the child through `onWillUpdateProps`.

## B4. Charts (`js/chart_maker.js`, `js/charts/*`)

### B4.1 Map charts re-download and re-parse 5.5 MB on every render — **High**
- **Where:** `js/charts/world_map.js:32-38, 84`; called from `mapChart` in `js/chart_maker.js:788-793`.
- Each render does `$.get(.../assets/world.json)` (5,585,389 bytes), two `$.getScript` calls (jQuery sets `cache:false` for scripts, so both are cache-busted and re-evaluated; the first is awaited inside the `$.when(...)` arguments so the two are serialised), then `echarts.registerMap('World', worldJson)` re-ingests the 5.5 MB. GraphTile triggers this on every `props.value` or theme change.
- **Fix:** load once at module level (promise cache) and call `registerMap` once.
- **Related bug:** the script URLs point at `static/src/lib/map/...`, but the files only exist at `static/lib/map/...` (`static/src/lib` does not exist), so the map likely fails before drawing.

### B4.2 O(rows × unique labels) lookups and spread-max — **Medium**
- **Where:** `js/chart_maker.js:850-856` (`yAxis.findIndex` inside `validData.map`, heatmap) and `:953` (`axisData.findIndex` inside `this.data.map`, regression scatter) (both checked).
- With about 5k rows and many unique labels that is tens of millions of comparisons per render. Build a `Map` from label to index once.
- `Math.max(...bigArray)` at `:754` and `:898` throws `RangeError` at roughly 100k or more elements.

### B4.3 Per-point linear `find` in colour callbacks — **Low-Medium**
- **Where:** `js/chart_maker.js:131-135, 141-152, 315-319, 702-703`
- `isAnomalyPoint` (a `.find` over `anomaly_points`) and `getPointColor` (a `.find` over `color_mappings`) run in the `itemStyle.color` callback for every point on each render and on hover: O(N·(P+M)), with P approaching N at high anomaly sensitivity. Precompute a `Map` keyed by measure and label.

## B5. Table tile (`js/table/*`)

### B5.1 Every props change mutates all rows through the proxy — **Medium** (checked)
- **Where:** `js/table/table_maker.js:41-45`; `js/table/table.js:120-150, 138, 225-231`
- `TableMaker` rewrites every measure of every row with `Number(x).toFixed(2)` in place, so each `setTableData` is N×M reactive writes on the shared `ChartData` proxy (and it mutates the data other consumers read). `state.data` then holds the full dataset and `sortBy` sorts the proxied array in place.
- Because the values become strings, the comparator falls back to `localeCompare`, which is slower and orders numeric columns wrongly (`"10.00"` before `"9.00"`).
- Rendering itself is paginated (`state.arr`), so the cost is data handling. Format on render (or in a copy) and keep numbers numeric.

### B5.2 ECharts instance never disposed — **Low-Medium**
- **Where:** `js/table/table.js:132-133` creates an instance for the "No data" case; `onWillUnmount` (`:74-77`) removes the click listener and `ResizeObserver` but never calls `dispose()`. Each unmount leaves an instance in ECharts' global registry; the `newTheme` branch calls `init` again on the same element.

## B6. Dashboard mixin (`js/mixin/cy_dashboard_mixin.js`)

### B6.1 Listeners added in `setup` are never removed, so each dashboard visit leaks the component — **Medium** (checked)
- **Where:** `:29` (`env.bus.addEventListener("PN:RLD", ...)`), `:49-51` (`busService.addChannel("CY:ANALYTICS")` and `busService.addEventListener("notification", this.onMessage.bind(this))`). A grep finds no `removeEventListener`, `deleteChannel`, `useBus` or `useExternalListener` for them in the mixin, and `CylloDashboard`'s `onWillUnmount` (`js/cyllo_dashboard.js:170-177`) only clears timers and the `ResizeObserver`.
- **Impact:** every visit keeps the whole component alive (items, query results in `item.data`, `ChartData`), and its `onMessage` runs on every bus notification for the rest of the session. Each stale instance also triggers `REFRESH_GRAPH` (`:140`), which on a live tile is an `eChart.resize()` (`js/presentation/components/graph_tile.js:66-75`), once per stale instance with a matching sheet id.
- **Fix:** register with `useBus`/`useExternalListener`, or remove the listeners and call `deleteChannel` in `onWillUnmount`.

### B6.2 `fetchData` fires one RPC per sheet and accumulates rows — **Low-Medium**
- **Where:** `:205-262`. One `sql_execute` per sheet (unbatched), `eval(item.measure)` per item (`:230`), and results are `push`ed into `ChartData.data` (`:257`) without ever being cleared. It is called again from `applyAllFilters` in presentation mode (`:309`), so each re-apply appends another copy of every chart. (The accumulation was read from the code, not reproduced.)
- `:113` and `:115` (`user.hasGroup` and `get_sheets`) are independent but awaited in sequence.

## B7. Public share page (inline HTML/JS in `controllers/dashboard_public_share.py`)

- **Blocking CDN scripts in `<head>` — Medium.** Lines `:85-89` load echarts, ecStat, ExcelJS, jsPDF and html2canvas as plain blocking `<script>` tags (several MB), plus Google Fonts and remixicon (`:50-51`). ExcelJS, jsPDF and html2canvas are only needed when the user clicks an export button. Use `defer`, lazy-load the export libraries on click, and self-host.
- **One resize listener per chart, never removed — Low-Medium.** `:452` adds `window.addEventListener('resize', ...)` inside `drawChart` for each chart, with no debounce.
- **No paging for tables — Medium.** `renderTable` (`:238-270`) builds the whole table as one concatenated HTML string; thousands of rows freeze the tab.
- **O(n²) in regression charts — Low.** `:356` (`xCats.filter(... indexOf ...)`) and `:360` (`uniqueX.indexOf` per row per measure).
- **PDF export — Low.** `:608` runs `html2canvas` at `scale: 2` on the whole grid into one canvas, which can exhaust memory on big dashboards.

## B8. Chart tile (`js/presentation/components/graph_tile.js`, used by dashboard, presentation and the AI modal)

### B8.1 ECharts instance is never disposed on destroy — **High** (checked)
- **Where:** `onWillDestroy` at `:189-208`; the only `dispose()` calls are in `zoom()` and re-init (`:517`, `:782`).
- ECharts keeps every instance (canvas, ZRender, full option data) in a global registry. Each dashboard, presentation or AI-modal open/close leaks one chart per tile, growing across navigation in a long session.
- **Fix:** call `this.eChart?.dispose()` in `onWillDestroy`.

### B8.2 A 2-minute heartbeat re-queries every tile, even in a hidden tab — **High** (checked)
- **Where:** `js/cyllo_dashboard.js:203-210` (`setInterval` every 120000 ms triggers `REFRESH_GRAPH {type: "refresh_graph"}`) with `js/presentation/components/graph_tile.js:66-75` (each tile runs `setupGraphData`, i.e. `sql_execute`, `:645`).
- No `document.hidden` check. A 20-tile dashboard sends 20 parallel SQL RPCs every 2 minutes per open tab. For anomaly tiles, `:714` also POSTs the full result to `score_anomaly_points` and the chart renders twice (`:709`, `:721`).
- **Fix:** skip the tick when `document.hidden`, and skip tiles that are off-screen.

### B8.3 A filter change fetches every tile twice — **High** (checked in part)
- **Where:** `graph_tile.js:106-111` with `js/mixin/cy_dashboard_mixin.js:304-312` and `js/cyllo_dashboard.js:1264-1268`.
- `applyAllFilters`/`filterChange` change `item.query` and then trigger a typed `REFRESH_GRAPH`, which makes every tile refetch at once. The re-render then makes each tile's `useEffect` (deps `[item.query, value]`) see the new query and fetch again: 2 SQL queries and 2 renders per tile per filter apply. `filterChange` toggles one sheet's filter but refreshes **all** tiles (N+1 instead of 1).
- **Fix:** let the `useEffect` own the refetch (drop the typed `REFRESH_GRAPH` for filter changes) and refresh only the affected tile.

### B8.4 A PNG data URL is built eagerly on every `finished` event — **Medium**
- **Where:** `graph_tile.js:500, 545, 741` (`this.props.setImage(...)` runs a synchronous `getDataURL('png')` per tile on every load/refresh). The result is only used by "Export as PNG" (`cyllo_dashboard.js:1129`) and the AI modal. Generate it on demand.

### B8.5 Fixed 500 ms delay before `echarts.init` — **Low**
- `graph_tile.js:510-553` waits `setTimeout(500)` before init, so every chart appears half a second late; each zoom click (`:761-785`) disposes and re-inits with the same delay.

## B9. Dashboard view (`js/cyllo_dashboard.js`, `xml/cyllo_dashboard.xml`)

- **B9.1 `searchRead` without `fields` — Medium (checked).** `:184`: `orm.searchRead('dashboard.config', [])` in `onWillStart` returns every field of every dashboard, including the `image.mixin` binaries and mail.thread fields; the template only uses `name` and `id` (`xml:61-66`). It blocks first paint. Use `fields: ['name']`.
- **B9.2 One Lottie player per chart tile — Medium.** `xml/cyllo_dashboard.xml:540` renders `<dotlottie-player src="https://lottie.host/...json" loop autoplay>` in the `ai-footer` slot of **every** tile: N continuously running animations plus an external JSON fetch, and the first one triggers the 1.9 MB player bundle from `cyllo_web`.
- **B9.3 Window resize storm — Medium.** `:32, :259-267, :67-69, :156` (and `presentation.js:25`): `useResize` registers a raw `resize` listener with no debounce; each event sets `state.width`, which re-renders the whole dashboard, and the effect fires an untyped `REFRESH_GRAPH` so every tile calls `eChart.resize()`. Each tile's own `ResizeObserver` (`graph_tile.js:144`) resizes the chart again, and the sidebar toggle (`:50-66`) adds a delayed refresh. Dragging the window edge costs N chart redraws, two to three times, per frame.
- **B9.4 "Present" re-runs every sheet's SQL — Low-Medium.** `:902-912` `_dashboardHasData` re-queries although the data is already on `item.data` (set at `graph_tile.js:702`).
- **B9.5 Smaller render-path costs — Low.**
  - `:471` `set_sheet_position` RPC fires inside `computeStyle`, which runs during render, once per unpositioned tile on first open.
  - `:212-222` an effect with no deps reads `offsetTop`/`offsetHeight` of every card and writes `minHeight` on every dashboard render; each `KPI_LOADED` decrements `kpiPending` (mixin `:95`), so a KPI-heavy dashboard re-renders N times at load.
  - `xml:24` has a `t-log` that runs on every render.
  - `:41`, `:114` and mixin `:130` make three non-essential RPCs (AI-configured check, global filters after mount, theme list); mixin `:113-115` awaits `hasGroup` before `get_sheets` serially.
  - Every dashboard state change re-renders every tile, because each tile receives a fresh `style` object from `computeStyle` plus `slots`.

## B10. Dashboard edit mode (`js/edit_dashboard.js`, `js/stack_item.js`)

- **B10.1 No teardown — Medium.** `edit_dashboard.js:22-24`: `onWillUnmount` only disconnects the grid `ResizeObserver`. No `stack.destroy()`; `StackItem` has no teardown, so its ECharts instance (`stack_item.js:84`) and `ResizeObserver` (`:101`) leak; `StackKpiItem`/`StackTableItem` (`:151`, `:176`) mount sub-apps with `owl.mount` that are never destroyed; `Table` adds a capture-phase `document` click listener (`table.js:62`) that is never removed.
- **B10.2 About 2N resizes per drag — Medium.** `:229-234`, `:359-363`: `dragstart` disconnects all observers, `dragstop` re-observes them (the initial callback fires `refit`) and calls `eChart.resize()` on all N charts, though one item moved.
- **B10.3 Layout thrashing at open — Low-Medium.** `:164-205`: `makeWidget` per item with no `batchUpdate()`; the async `addElement` interleaves DOM writes, `getBoundingClientRect` reads (`stack_item.js:78-80`) and synchronous `echarts.init`/`setOption`.
- **B10.4 — Low.** `:239-244`: `resize` events call `reRender` on every grid step on top of the item's `ResizeObserver`.

## B11. Presentation editor and player

- **B11.1 `teardownGrid` leaks charts and sub-apps — High (checked).** `js/presentation_editor.js:611-620` only disconnects `ResizeObserver`s; ECharts instances and mounted KPI/Table apps are never disposed, then `containerEl.innerHTML = ""` drops the DOM. `renderGrid` runs on every `selectSlide`, `addChart`, `addNote`, `addText`, `removeItem` and source toggle, so each click leaks every chart of the slide.
- **B11.2 Every `renderGrid` re-queries everything — Medium.** `:622-693`: each call re-runs `fetch_sheet_data` (all chart SQL), `orm.read` of sheets and `fetchSheetStyling` with no cache, so adding a text box or removing a note re-queries all charts. Four independent awaits (`:667`, `:676`, `:686`, `:690`) are serial; `Promise.all` saves about 3 round trips.
- **B11.3 — Low.** `:157-158` `loadSlides` and `loadSources` run serially; `:752-755` `stack.on("change")` fires `save_layout` per event with no debounce.
- **B11.4 17.7 MB help GIF — Medium.** `js/presentation/presentation.xml:28` (3840×2160, shown in a ~270 px panel, `presentation.scss:84`), always in the DOM, so it downloads whenever the preview page opens. A 5.5 MB `presentation_help.mp4` already exists in `static/src/video`.
- **B11.5 — Medium-Low.** `js/presentation_maker.js:346-353`: `fetch_sheet_data`, `orm.read` and `fetchSheetStyling` run serially in `fetchDeck` though all three depend only on `sheetIds`.
- **B11.6 — Low.** `presentation.js:220-238` `handlePresentation` builds `presentationData()` twice (every chart's full dataset goes into the `orm.create` call and again into the action context); `presentation_maker.js:196-226` `fitDeckBoards` interleaves style writes and layout reads per slide; `presentation_maker.js:19-36` module-level `Reveal.configure` is dead code; `presentation.js` `get style()` returns a new object each render.

## B12. AI dialogs (`js/explain_with_ai/**`)

### B12.1 Typing effect is O(n²) and its interval is never cleared — **Medium** (checked in part)
- **Where:** `js/explain_with_ai/components/chatThread.js:17-30` (`setStringByLetter`) with `explain_with_ai_modal.xml:63` and `chat_thread.xml:15`.
- A 50 ms `setInterval` appends one word to reactive state and calls `scrollToView` (`querySelector` + smooth `scrollIntoView`). The template re-renders on each tick and runs `parseExplain(state.explainByLetter)`, which builds a new `window.markdownit()` and renders all text so far on every tick (O(n²) over the answer). The interval id is a local variable that is never stored or cleared on destroy: if the dialog closes mid-typing it keeps running, and `scrollToView` logs `console.error` every 50 ms. If the markdown-it CDN is unavailable it throws on every tick.
- **Fix:** keep the interval id and clear it in `onWillUnmount`; create the markdown-it instance once; render markdown only when the text finishes (or throttle).

## B13. Tile list view (`views/tile/**`)

- **Low-Medium.** `components/tile_card.js:20-26` requests `image_1920` for 170×135 thumbnails, up to 80 cards per page (`limit: 80` in `tile_view.js`), with no `loading="lazy"`. The model inherits `image.mixin`, so a smaller size (`image_256`) exists.
- **Low.** `tile_renderer.xml:5` uses `t-key="record_index"`, so card state is confused on delete.

## B14. Other dialogs

- **Low.** `js/drag_n_drop.js:32-34`: each monetary field drop makes 2 serial RPCs (`ir.model` `searchRead`, then `fields_get`), uncached per table.
- **Low.** `js/alert_configuration_dialog.js:78-89` and `js/note_dialog.js:52-57`: independent serial awaits in `onWillStart`.
- **Low.** `js/alert_configuration_dialog.js:197-213` returns all matching dimension values with no cap, so a chart with thousands of rows renders thousands of options.

## B15. Reviewed with no performance finding

`cyllo_analytics_notifications.js` (global service, two bus subscriptions, one `<style>` tag, no RPC), `theme_maker.js`, `filterDropdown.js`, `delete_dialog_box.js`, `import_dialog.js`, `imported_table_list_view.js`, `LinkSelectDialog.js`, `model_viewer.js`, `menu_dialog_box.js`, `configuration_dialog.js`, `FieldTraversalDialog.js` (already has a model cache), `presets/preset_apply_dialog.js`, `tile_controller.js`, `tile_arch_parser.js`, `tile_searchbar`, `explain_anomaly_modal.js`, `utils.js`, `useSaveContext.js`, `query/query_manager.js`, `fields/number.js`.

---

# Part C — Noticed while reading, not performance

Out of scope for this audit, but worth a ticket:

- `sql_execute` runs SQL text sent from the browser (`cyllo_dashboard.js`, `cy_dashboard_mixin.js`, `table.js`, `graph_tile.js`, ...). The server relies on regex-injecting record rules into it. The public share runs the stored `sheet_queries` text as `sudo` for unauthenticated viewers.
- The shared `CY:ANALYTICS` bus channel delivers one user's results to every user with a dashboard open (A1.5).
- `charts/world_map.js:36-37` loads `/cyllo_analytics/static/src/lib/map/*.js`, but the vendored files now live in `static/lib/map/` (the manifest comment says they were moved). Those URLs 404, so the world-map chart cannot load `d3`. The same file sorts numbers with the default string sort (`:33`), giving a wrong min/max.
- The public share page builds table cells and card titles with unescaped `innerHTML` (`controllers/dashboard_public_share.py:186,262`).
- `dashboard.share.link.purge_expired_links` is never scheduled (only the alert cron is in `data/ir_cron_data.xml`).
- Singleton assumptions: `dashboard.sheet.write` reads `self.limit` and `dashboard.config.create` reads `res.skip_filter` on possibly multi-record sets.

---

# Part D — Fixes applied and how they were verified

## D.1 Upgrade notes (read before deploying)

- **Update the module** on every database: `-u cyllo_analytics`. The fixes add a field (`dashboard.alert.pending_evaluation`), a cron ("Dashboard: Evaluate Queued Alerts"), many indexes, a new `ir.model.table_name` index, and new asset bundles, and the update also rewrites the old inline alert watchdogs (see D.4).
- **New system parameters** (all optional): `cyllo_analytics.max_rows` (default `100000`, `0` = no cap) and `cyllo_analytics.query_timeout_ms` (default `120000`, `0` = no timeout). They bound every dashboard query.
- **Behaviour changes to be aware of:**
  - Alerts are evaluated *shortly after* a watched record changes (queue cron), not inside the writer's transaction.
  - Alert e-mails are queued and sent by the standard mail-queue cron instead of immediately.
  - The public share JSON is cached per process for 60 seconds; revoking or expiring a link still takes effect on the next request.
  - A chart or table query returns at most `max_rows` rows (a warning is logged when it truncates).
  - `sql_execute_multi`, `execute_query_d` and `process_query` were removed (no callers; the first two broadcast results on a shared bus channel).
  - The vendored libraries moved: see D.3.
- There is no git history here. A pristine copy of the module from before any of the fixes is saved at `/home/cybrosys/cyllo_analytics_pre_perf_fixes_2026-12-08.tar.gz` (it also contains the media files that were later deleted, see B1.5).
  - The presentation editor's note picker now receives a short `summary` per note and the full `note_html` only for notes already on a slide; other bodies load on demand through the new `presentation_note_html` method.
  - Expired share links are now deactivated by a daily cron (the method existed but was never scheduled).

## D.2 Measured before and after

Measured on a scratch clone of a seeded Cyllo database with a six-sheet test dashboard (bar, line, pie, KPI, table, map), headless Chrome, browser cache disabled. "Before" is the original module run on the same database; "after" is the fixed module. The page was in debug mode (so absolute JS sizes are inflated; the difference is what matters). Wall-clock page timings were too noisy to report.

| Measure | Before | After |
|---|---|---|
| JS transferred on a plain, unrelated backend page | 12.0 MB in 4 scripts | 10.0 MB in 1 script |
| External CDN requests on that page | 6 (jsDelivr ×5, unpkg ×1) | 0 |
| Chart instances left undisposed after leaving the dashboard (4 round trips, 15 created) | 15 | 0 |
| Chart instances left undisposed after leaving the presentation editor | 25 | 0 |
| Sheet editor load: `get_all_presets` / `get_templates` / global-filter read / `sql_execute` | 4 / 2 / 3 / 2 | 1 / 1 / 1 / 1 |
| RPCs at dashboard load other than chart data (`has_group`, `get_sheets`, `search_read` of dashboards, global filters, theme list, AI-configured check) | 6 | 4 (theme list and AI check now load on first use) |
| Console errors on the dashboard and the map sheet editor | 404 for `d3_array.min.js` plus a render error | none |
| SQL statements for `dashboard.config.get_data()` (20 sheets × 2 tables) | 53 | 13 |
| SQL statements for `dashboard.theme.read_theme()` (8 colours) | 10 | 3 |
| `dashboard.sheet.get_data('sale.order')` | 39.6 ms, 18 statements | 1.0 ms, 1 statement (cached) |
| Anomaly scoring of 14,000 weekday-dated points | 7.91 s | 0.05 s |
| PDF export of the test dashboard | 14,534,649 bytes | 14,534,649 bytes (same) |

Notes on the table:
- The anomaly result was checked for identical output against the original on 300 random series (with and without dates, different thresholds).
- `sql_execute` now costs about 1.14 ms and 7 statements per call, including the savepoint and timeout guards; the old per-call file write, INFO logging and ORM search are gone. The old per-call time was not measured.
- Library loading was checked in the browser: all six lazy libraries are absent from `window` until first use and all load correctly (html2canvas, jsPDF, markdown-it, reveal.js with its theme and fonts, ecStat, CodeMirror in SQL mode).

**Tests:** `cyllo_analytics` runs 114 tests with 0 failures (the existing suite plus `tests/test_performance_fixes.py`, which pins each backend change: row cap, timeout isolation, alert queueing and sharing, in-place automations, legacy rewrite, share cache and revocation, import chunking and single field create, `has_image`, `reorder_slides`, and others). The front end has no automated tests; it was checked with the browser runs above, which also cover: all six sheet types in the editor, the edit dashboard, the presentation editor with notes, the player, the SQL editor, the tile view thumbnails, PDF export, and saving a sheet (bar, KPI, table, and a quick chart-type switch) with its thumbnail.

**A bug found by that browser run and fixed:** once the map chart could render, a map tile re-queried twice never emitted ECharts' `finished` event again, so the "print ready" promise stayed pending and the dashboard PDF export hung forever. It only worked before because the map tile failed outright. `graph_tile.js` now caps that wait (`READY_TIMEOUT_MS`, 4 s).

## D.3 Library and asset changes

- `static/lib/` now holds only what every analytics screen needs: GridStack, `moment.min.js` (same 2.29.4, English only; nothing calls `moment.locale`) and `eChart/echarts.min.js` (ECharts 6.0.0, the build that was already winning at runtime; the duplicate 5.4.4 `echart.min.js` was deleted).
- `static/lib/lazy/` holds the on-demand libraries: html2canvas, jsPDF 1.5.3, markdown-it 12.2.0, ecStat 1.2.0, reveal.js 4.1.0 (+ theme and fonts) and CodeMirror. reveal.js, markdown-it and ecStat are the same pinned versions the manifest used to pull from CDNs, now served locally.
- Each is its own bundle (`cyllo_analytics.lib_export`, `lib_markdown_it`, `lib_ecstat`, `lib_codemirror`, `lib_reveal`) loaded with `loadBundle` through `static/src/js/lazy_libs.js`. The reveal stylesheets are loaded as plain static files because their `@import` of web fonts would break inside a bundle.
- `web.assets_frontend_lazy` is not usable for this: it is the website/public counterpart and is never loaded in the backend webclient.

## D.4 Status of every finding

**FIXED** = changed and covered by D.2 or a test. **PARTIAL** = reduced, with what remains stated. **NOT CHANGED** = left on purpose, with the reason.

### Part A (backend)

| ID | Status | Notes |
|---|---|---|
| A1.1 debug file write and INFO logging | FIXED | Removed; SQL logged at DEBUG only. |
| A1.2 row cap and statement timeout | FIXED | `_run_dashboard_query`; system parameters in D.1. |
| A1.3 `cr.rollback()` in an RPC | FIXED | Query runs in a savepoint; no rollback of the request. |
| A1.4 per-query model lookup | FIXED | One indexed SQL lookup; `ir_model.table_name` indexed. |
| A1.5 `sql_execute_multi` and bus channel | FIXED | Methods removed, client subscription removed. |
| A2.1 public share rebuilt on every hit | FIXED | 60 s per-process payload cache (bounded size and entries). `res[:limit]` after fetch is unchanged (rows are already capped globally). |
| A2.2 token lookup index | FIXED | `access_token` and `dashboard_id` indexed. |
| A3.1 alert watchers run the query inline | FIXED | Watchers now only queue; `_evaluate_pending_alerts` runs from a triggered cron. Old watchdog actions are rewritten on update (`_rewrite_legacy_automations`). |
| A3.2 sweep: sequential, duplicated, always notifying | FIXED | One run per distinct query, savepoint per alert, refresh signal only on state change (queued runs still refresh). |
| A3.3 rebuild automations on each edit | FIXED | Reconciled in place; leaked server actions are now deleted (also on alert delete). |
| A3.4 synchronous SMTP and fan-out | FIXED | Mails queued; notifications created in one call. Per-recipient bus messages remain (cheap). |
| A4.1 `get_data(model_id)` | FIXED | Cached on (model, language, user groups). |
| A4.2 `table.model_id` N+1 | FIXED | Uses core's cached `ir.model._get_id`. |
| A4.3 `_compute_query` writes in a stored compute | PARTIAL | The axis `query` is now written only when it actually changes, so a recompute no longer triggers needless writes. The write-in-compute and the company dependency are part of how queries are built; removing them needs a design change. |
| A4.4 `update_data` one-at-a-time work | PARTIAL | Filters batched, options and dashboards looked up once, colour mappings and annotations only rewritten when changed. The screenshot is still saved on every save (it differs each time). |
| A4.5 reads that over-fetch | PARTIAL | `get_dashboard_sheet` no longer reads the image fields and the `model_id` N+1 is gone. `get_data`/`fetch_data` still read all fields of tables and axes because the client consumes arbitrary ones. |
| A4.6 `fetch_sheet_data` | FIXED | Global-filter links fetched in one search. Sheet queries still run one after another. |
| A4.7 AI helpers | FIXED | Cached tokenizer and holiday calendar, binary search over the cuts (also fixes a 2-tuple vs 3-tuple return), lazy weekday baselines, cached date parsing. Evidence lookup and `display_name` reads unchanged (click-time only). |
| A5.1 users compute and `write` | FIXED | One write for all users missing the group; side effects only when something is missing. |
| A5.2 `save_position` / `save_layout` / `reorder_slides` | FIXED | Write only what changed; `reorder_slides` reads slides once. |
| A5.3 menu tree helpers | FIXED | One `child_of` query; only changed sequences rewritten. |
| A5.4 config `create` | FIXED | Four filters added in one write per dashboard (also handles several records). |
| A5.5 `import_data` | FIXED | Cached model ids and preset lookups. |
| A5.6 theme colours N+1 | FIXED | One read. |
| A6.1 `has_image` loads the image | FIXED | Reads the stored size instead; image field capped at 1920 px. |
| A6.2 `presentation_sources` unbounded | FIXED | Notes come with a plain-text `summary`; full bodies only for notes already on a slide, the rest on demand (`presentation_note_html`, one batched call, cached). |
| A6.3 `notes_history` unbounded | FIXED | Newest 200. |
| A7.1 one registry rebuild per column | FIXED | All fields created in one call after one lookup. |
| A7.2 whole workbook in memory | FIXED | Read-only workbooks and streamed rows. |
| A7.3 giant create, per-cell overhead | PARTIAL | Chunked create (1000 rows), column types looked up once. Many2one values are still resolved one distinct value at a time. |
| A8.1 `record_count` | FIXED | One UNION ALL statement for all rows. |
| A8.2 post-init hook | FIXED | One UPDATE. |
| A8.3 banner image read, A8.4 sheet types | NOT CHANGED | Needed by the client and small. |
| A9 missing indexes | FIXED | All listed columns indexed (verified in the database). |

### Part B (front end)

| ID | Status | Notes |
|---|---|---|
| B1.1 heavy libraries in the global bundle | PARTIAL | Export, markdown, ecStat, reveal and CodeMirror libraries are lazy and moment is minified. ECharts (1.3 MB), GridStack and the module's own JS/XML/SCSS stay in `web.assets_backend`; other Cyllo modules use the global `echarts`, and moving the module's own components behind a shell is a larger change not done here. |
| B1.2 CDN scripts in the bundle | FIXED | None left. |
| B1.3 duplicate ECharts | FIXED | 5.4.4 build removed; 6.0.0 renamed; real ecStat vendored. |
| B1.4 test tour in the bundle | NOT CHANGED (checked) | `dashboard_onboarding.js` registers `cy_smart_dash_tour` in `web_tour.tours`: a user-facing onboarding tour, which belongs in the backend bundle. |
| B1.5 large media | FIXED | The 17.6 MB GIF is no longer downloaded until its tooltip is hovered. Deleted, after the backup in D.1 and a second search for references: `sheet_help.gif`, `sheet_helper.mp4`, `banner_3.svg`, `banner_6.svg`, `world_map.png` (about 28 MB). Kept: `presentation_help.mp4` (5.5 MB), the natural lighter replacement for the GIF, which is still used. Swapping them was not done because the two could not be compared without video tools. |
| B2.1-B2.10 sheet editor | FIXED except B2.5 PARTIAL | RPC waterfall and duplicates, memoised getters and signatures, field list (capped at 200, debounced), request counter and caches. Anomaly scoring still posts the full row set to the server. |
| B3.1 icon picker | FIXED | Rendered only while open, capped at 200. |
| B3.2, B3.3 KPI sums and parent ping-pong | PARTIAL | Sum memoised, no state write in a getter, no-op updates skipped. `SUM` is not pushed into the SQL (it would change the saved query). One parent render per real change remains. |
| B4.1 map chart | FIXED | Loaded once, correct paths, numeric sort. |
| B4.2, B4.3 chart lookups | FIXED | `Map` lookups, loops instead of `Math.max(...)`, precomputed anomaly and colour maps (checked against the old code on 24,000 comparisons). |
| B5.1, B5.2 table tile | FIXED | Rows no longer mutated, numeric sort, ECharts disposed. |
| B6.1 dashboard listeners | FIXED | Dead channel subscription removed. The `PN:RLD` reload listener is now one per bus instead of one per dashboard, because `CylloSheet.goBack` fires it after the dashboard it came from is destroyed. |
| B6.2 `fetchData` | PARTIAL | Concurrent awaits, no accumulating results, `eval` replaced for measures. Still one `sql_execute` per sheet: the client applies filters to each query, so the batch endpoint cannot replace it. |
| B8.1-B8.4 chart tile | FIXED | Dispose on destroy, hidden tabs and off-screen tiles skip the heartbeat, one fetch per filter change, PNG built only on export. |
| B8.5 500 ms init delay | PARTIAL | First init keeps it (the grid-settle timers depend on it); later re-inits use 0 ms. |
| B9.1-B9.4 dashboard view | FIXED | `fields: ['name']`, Lottie plays on hover only, debounced resize, no re-query for the Present check. |
| B9.5 render-path costs | PARTIAL | `t-log` removed, RPC moved out of render, effect has deps. The theme list and the "is Cyllo AI configured" check are no longer fetched at dashboard load (theme list when the picker opens, AI flag on the first anomaly click; the sheet editor's AI flag likewise). The global-filter read stays (it needs the dashboard id from `get_sheets`). Not done: the per-tile fresh `style`/slot props. |
| B10.1-B10.3 edit mode | FIXED | Teardown, one-item resize on drag, `batchUpdate`. B10.4 PARTIAL (resize events still call re-render, now de-duplicated). |
| B11.1-B11.6 presentation | FIXED | Teardown, cached chart rows, concurrent loads, debounced layout save, help GIF on first hover, single build of the presentation data. |
| B12.1 AI typing effect | FIXED | Shared markdown instance, interval cancelled on unmount, Regenerate and content change. |
| B13 tile list view | FIXED | `image_256` (also declared in the tile arch now), lazy loading, stable keys. Verified in the browser: all six thumbnails load. |
| B14 other dialogs | FIXED | Cached currency lookup, concurrent loads, dimension list capped at 100. |
| Public share page | FIXED | Deferred scripts, export libraries loaded on click, one debounced resize handler, table capped at 500 rows (XLSX still has every row), values escaped, linear lookups replaced. |

### Part C (not performance)

NOT CHANGED, none of it is a performance fix: raw SQL accepted from the browser (a design change: the client builds the SQL and the server only adds record rules), and the public share running stored SQL as sudo. FIXED along the way: the shared bus channel, the broken map script paths, the map's string sort, the unescaped share-page values, the singleton assumption in `dashboard.sheet.write` (it now applies the limit rule per sheet), and `purge_expired_links` (now scheduled daily).

### Still not done, and why

- **B1.1, the module's own JS/XML/SCSS behind a lazy shell.** Not attempted: it touches every screen, the tile view, the services and the dark-theme bundle, and cannot be made safe without a much larger test net. The libraries that dominated the cost are already lazy; ECharts (1.3 MB) must stay eager because other Cyllo modules use the global `echarts`.
- **A4.5, field lists on `get_data`/`fetch_data`.** The client reads arbitrary fields of tables and axes; a list could not be proven complete.
- **A7.3, many2one lookups in the import wizard.** They use `name_search(ilike)`, a fuzzy match; batching would change which record matches.
- **A8.3 / A8.4.** The banner image and sheet types are needed by the client and small.
- **B2.5, B3.2, B3.3, B6.2, B8.5, B9.5 (rest), B10.4.** Each was reduced; what remains is structural: anomaly scoring runs on the server (so it needs the rows), pushing `SUM` into the KPI query would change the saved query, one `sql_execute` per sheet is needed because the client applies filters to each query, and the first chart init waits for the dashboard grid to settle.
- **Part C, raw SQL from the browser.** A security redesign, not a performance fix.

### Changes worth knowing about from the last pass

- `eval(rhs)` in `cyllo_dashboard.js` is replaced by a literal parser (`parseFilterRhs`). It handles nested lists, quoted strings, numbers and `true/false/null`, and returns anything else unchanged without executing it. Expressions the old `eval` happened to evaluate (arithmetic, globals) now come back as text; no producer in the module emits them. It was checked against the old behaviour on 96 realistic inputs and a 300,000-input fuzz run.
- `StackTableItem` was checked and is not broken (the table template is registered globally, so it needs no `getTemplate`).
- The sheet editor builds its thumbnail PNG only when saving (`lazyImage`); saving was verified for bar, KPI and table sheets and for a chart-type switch followed by an immediate save.

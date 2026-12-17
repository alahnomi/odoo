# cyllo_web — Standing Conventions (keep these in mind for ALL future work on this module)

## 1. File layout must mirror `web`'s paths
Every module-side artifact lives at the **same relative path** as the equivalent
file in `odoo/addons/web/static/src/…`. Map 1:1, only swapping the module prefix:

    web:  static/src/search/search_panel/search_view.scss
    ours: static/src/search/search_panel/search_view.scss

    web:  static/src/search/control_panel/control_panel.scss
    ours: static/src/search/control_panel/control_panel.scss

    web:  static/src/webclient/navbar/*      →  ours: static/src/webclient/navbar/*
    web:  static/src/webclient/sidebar/*     →  ours: static/src/webclient/sidebar/*
    web:  static/src/core/…                  →  ours: static/src/core/…
    web:  static/src/public/…                →  ours: static/src/public/…

Never park files in a "whatever folder" — when adding a new override, first find
where `web` keeps the source, then create the mirrored folder. The manifest
bundles use one glob per mirrored area, e.g. `'cyllo_web/static/src/search/**/*'`.

## 2. Sass § variable-override timing rules (these caused the big bugs)
- A bundle compiles ALL its scss as ONE chain in resolve order (manifest deps
  order; plain string entries append at the END of the list).
- `!default` fills a variable ONLY if it is still unset — later reassignment
  cannot affect values already baked into emitted rules.
- `%placeholder` declarations are evaluated at their **declaration position**:
  overrides used by `@extend`-ed rules must compile BEFORE web declares the
  placeholder (that is why the navbar `.variables.scss` uses a `('before', …)`
  directive against web's own file).
- Conventions:
  - `cyllo_web/static/src/scss/primary_variables.scss` → wired with
    `('before', 'web/static/src/scss/primary_variables.scss', …)` in
    `web._assets_primary_variables`. It is a FULL self-contained copy of web's
    primary variables with our values (brand green `#9ea600`).
  - `*.variables.scss` overrides (e.g. navbar) inherit the same rule: compile
    BEFORE the web file that declares the vars/placeholders, with concrete
    (non-`!default`) reassignments for everything we intend to change.
  - Never add plain-append entries for variable files — that is the classic
    "compiled too late, no visible effect" trap.

## 3. Branding
- Font family is always **"Cyllo-Bold"** — never reintroduce "Plus Jakarta Sans".
- Brand color lives in `primary_variables.scss` ($o-community-color / $o-brand-*,
  navbar `*.variables.scss`); don't hardcode colors in component overrides when a
  variable exists.

## 4. Asset references
Only reference files that exist on disk — verify with a scan before upgrading
(images were renamed: `cyllo_logo.svg/.png`, `cyllo_favicon.ico`, `background.png`).

Icons are **Remix Icons** (Remix-Design/RemixIcon, v4.9.1 — the newest
release, "Remix Icon License 1.0"), vendored locally at
`static/src/libs/remixicon/` (`remixicon.css` + one woff2/woff/ttf covering
every glyph, `font-display: block`). Every glyph ships twice in the same
font: outline drawings are `-line` codepoints, solid shapes the `-fill`
codepoints of the same name. Usage: `<i class="ri-check-line">` (outline) /
`<i class="ri-alert-fill">` (fill). To add an icon, use its `ri-` class
directly — the vendored css is the full upstream package, no subset upkeep.

There is NO weight knob (`ph-`/`$cyllo-ph-icon-family` era is gone): weight
is chosen per codepoint (`-line` vs `-fill`). `static/src/scss/icon.scss`
re-renders legacy `fa-*`/`oi-*` classes emitted by core templates with Remix
line-variant glyphs (one `font-family: "remixicon"` group rule + per-class
`content` codepoints — that keeps the previous outline look; the Phosphor
`$cy-ph-fa-nudge` is retired because Remix sits on FA-like metrics, the
`$cy-ri-fa-nudge` constant there defaults to `0em`). Classes without a Remix
counterpart (`fa-magnet`, niche brands) intentionally keep Odoo's
FontAwesome glyph as fallback — likewise unmapped `oi-*` classes keep Odoo's
own bundled `odoo_ui_icons` font glyph (`oi-*` is NOT stock OpenIconic: see
`web/static/lib/odoo_ui_icons/style.css`). `oi` utilities (`oi-fw`,
`oi-spin`, `oi-pulse`, `oi-small/oi-large`) are never remapped.
Keep `icon.scss` listed AFTER `libs/remixicon/remixicon.css` in the manifest
bundles.

## 5. Dark mode
- The preference is stored per user in **`res.users.cyllo_dark_mode`** (Boolean,
  default `False`). The toggle is the **“Dark Mode” entry in the systray**
  (moon/sun icon, top-right; its manager row is labelled “Dark Mode”) and is
  also exposed in the user/preferences form. It calls
  `POST /cyllo_web/set_dark_mode` (JSON-RPC, `auth="user"`) and reloads.
- `res.users.SELF_WRITEABLE_FIELDS` / `SELF_READABLE_FIELDS` include
  `cyllo_dark_mode`, so a user can update their own preference without admin
  rights; the field is also visible in `base.view_users_form` and
  `base.view_users_form_simple_modif`.
- `models/ir_http.py` overrides `ir.http.color_scheme()` because Odoo 19
  community hardcodes `"light"`. For authenticated users the stored field is
  the source of truth; anonymous requests fall back to the `color_scheme`
  cookie, then to `Sec-CH-Prefers-Color-Scheme`.
- `ir.http.session_info()` exposes the resolved value as `session.color_scheme`
  so `static/src/core/darkmode/dark_mode.js` can render the correct systray
  icon state and keep the cookie aligned. The cookie is still written because
  Odoo's client-side consumers (graphs, ACE, PDF viewer, ...) read it directly.
- The dark stylesheet bundle is **`cyllo_web.assets_backend_dark`** (defined in
  `__manifest__.py`). `views/webclient_templates.xml` replaces
  `web.assets_web_dark` with it in `web.webclient_bootstrap`; the JS bundle is
  unchanged (`web.assets_web`), so never repeat JS entries.
- The bundle is a **superset**: `('include', 'web.assets_web_dark')` (which
  already includes the whole backend), then our dark variable files inserted
  with `('before', 'web/static/src/scss/primary_variables.scss', …)` and
  `('before', 'web/static/src/scss/secondary_variables.scss', …)`, then
  `cyllo_web/static/src/**/*.dark.*` appended LAST so dark rules win the
  cascade.
- Lazy views (activity, graph, pivot) load `web.assets_backend_lazy_dark`
  **after** the main dark bundle. Core compiles that bundle with the light
  variables, so its stylesheet would win the cascade with light surfaces.
  `cyllo_web.assets_backend_lazy_dark` appends
  `views/activity/activity_controller.dark.scss` there for that reason.
- File naming/placement: a dark override is **`<style_file>.dark.scss`** (or
  `.dark.css`) sitting in the **same directory** as the light file:
  `static/src/search/control_panel/control_panel.scss` →
  `static/src/search/control_panel/control_panel.dark.scss`. The
  `**/*.dark.*` glob picks both extensions; don't create parallel dark folders.
- Colour contract:
  - Light values are declared as `--cy-*` CSS custom properties in
    `static/src/scss/colors.scss` (global) and in the component's own light
    file (`--cy-onboarding-*`, `--cy-sticky-*`, …).
  - Component rules only ever read those tokens. A dark file ONLY overrides
    token **values**; it must not restyle selectors.
  - Core Odoo/Bootstrap colours are dark-overridden through SCSS variables in
    `static/src/scss/primary_variables.dark.scss` /
    `secondary_variables.dark.scss` (grey ramp inversion, `$o-view-background-color`,
    `$popover-bg`, button maps, …), placed before web's variable files.
  - **Central dark palette:** every dark surface and border value comes from the
    `$cy-dark-*` SCSS variables declared at the top of
    `static/src/scss/primary_variables.dark.scss`. To re-theme dark mode, change
    only those values (currently `$cy-dark-bg` / `$cy-dark-surface: #11120e`,
    `$cy-dark-surface-raised: #131510`, `$cy-dark-surface-muted: #1c1e17`,
    `$cy-dark-surface-sunken: #0c0d09`, `$cy-dark-active: #24261b`,
    `$cy-dark-border: #2c2e26`, `$cy-dark-border-strong: #3a3d32`). Dark
    component files must reference
    them via interpolation (`--cy-surface: #{$cy-dark-surface};`), never repeat
    raw surface/border hex values. Component-specific accents, status colours
    and text shades stay local to their `.dark.scss` file.
  - `style.dark.scss` sets the shared `--border-color` and the global
    `--cy-*` surfaces/text/accents from the palette above.
  - Surface separation mirrors light mode: views/rows/control panel use
    `$cy-dark-surface` (`#11120e`), while the canvas and list header/kanban
    background use `$cy-dark-surface-raised` (`#131510`) through
    `$o-webclient-background-color` and `$o-kanban-background`. Keep
    `$o-view-background-color` on `$cy-dark-surface`; changing it would flatten
    cards/rows into the raised canvas again.
  - `--cy-surface-muted` maps to `$cy-dark-surface-muted` (`#1c1e17`), the
    dark equivalent of light mode's `#f8f9fa`. It gives the navbar systray pill,
    the control-panel search bar, the view switcher and the settings tabs a
    visible fill instead of collapsing into `#11120e`.
  - Core mail gives Discuss its own lightened chrome through
    `--mail-Discuss-surface-dark` (`mix($white, $o-webclient-background-color,
    15%)` → `#363834`). `core/public_web/discuss.dark.scss` maps the
    navbar/control panel back to `$cy-dark-bg` and the Discuss sidebar/channel
    header to `$cy-dark-surface-muted`; the message canvas keeps the raised
    `#131510`. Without this, the Discuss navbar and sidebar are visibly lighter
    than every other backend surface.
  - Core settings tabs hardcode `color: $black` on `:hover`/`.selected`
    (`web/static/src/webclient/settings_form_view/settings_form_view.scss`).
    `views/form/settings_form_view.dark.scss` overrides that
    one selector with `$o-gray-900`; this is a documented exception to the
    token-only rule.
  - The selected search-panel category uses Bootstrap's `.text-black` utility
    (`color: ... !important`) in `web/static/src/search/search_panel/`.
    `search/search_panel/search_panel.dark.scss` overrides the selected row
    with `$o-gray-900`; this is the second documented selector exception.
  - Core `webclient.scss` hardcodes `color: $o-black` on `.badge`
    (`web/static/src/webclient/webclient.scss`). In dark mode that leaves the
    calendar's current-week pill black on `$o-gray-100`. 
    `views/calendar/calendar_controller.dark.scss` restores `$o-gray-900` on
    `.o_current_week`; this is the third documented selector exception.
  - Spreadsheet dashboards are painted on `<canvas>` and core explicitly
    forces the spreadsheet bundle back to light in dark mode. Their content
    cannot read `--cy-*` tokens, so
    `views/spreadsheet_dashboard/spreadsheet_dashboard.dark.scss` applies the
    same colour-inversion filter Odoo 20 uses (`.o-grid` for the sheet and
    mobile figures, `.o-mobile-figure` for small screens) and replaces the
    action's hardcoded white background with `$cy-dark-surface`. This is the
    fourth documented selector exception.
  - Bootstrap derives its `*-bg-subtle`, `*-border-subtle` and
    `*-text-emphasis` values by tinting/shading the theme colour towards white
    or black, which produces pale cream/yellow surfaces in dark mode.
    `primary_variables.dark.scss` rebuilds the primary/secondary families from
    the dark palette. This fixes the selected company row
    (`bg-primary-subtle`), included companies (`alert-secondary`) and the
    user-menu database-name `<mark>` (`$mark-bg` / `$mark-color`).
  - Core `activity_controller.scss` paints the "Schedule activity" footer with
    `map-get($grays, '100')`, hovers rows with the light component-active tint
    and mixes filter rows with the light webclient background. Because the
    activity view is lazy-loaded, `views/activity/activity_controller.dark.scss`
    overrides those selectors with the shared `--cy-*` tokens; the coloured
    activity cells keep their light status text. This is the fifth documented
    selector exception.
  - **Portaled elements** (dropdowns, the systray manager card, popovers) render
    outside their source component. Tokens they consume must therefore also be
    defined at `:root` in `style.dark.scss`, not only on the source component.
    Example: `--cy-navbar-text` / `--cy-navbar-text-hover` are set on
    `.o_main_navbar` *and* at `:root`; without the root values, portaled tray
    icons fall back to the light `:root` values from `colors.scss` and render
    black on the dark dropdown.
  - Core dropdown/list hover is overridden in `primary_variables.dark.scss`
    (`$dropdown-link-hover-*`, `$dropdown-link-active-*`,
    `$list-group-*-hover-*`). Odoo defaults to a **black tint + black text**,
    which is invisible on dark surfaces; dark mode uses a white tint and light
    text instead. The values also feed the `.focus` rule in
    `core/dropdown/dropdown.scss`.
- Adding a new component: write its light styles with tokens, create
  `<file>.dark.scss` with the token overrides, and add nothing else to the
  manifest — the glob handles it. Verify with the Odoo shell bundle check
  (`_get_asset_bundle('cyllo_web.assets_backend_dark', css=True, js=False)`,
  read `bundle.css().raw.decode()`, expect 0 `css_errors`).
- Components in sibling modules are not covered by that `cyllo_web` glob. Add
  their `<file>.dark.scss` to `cyllo_web.assets_backend_dark` in the sibling
  module's own manifest; module dependency order still appends it after the
  `cyllo_web` dark files. Example: `cyllo_dashboard/static/src/css/style.dark.scss`.
- Existing exception: `sticky_notes.dark.scss` uses `!important` only because
  the drawing dialog chrome is painted with inline `style="…"` attributes.

## 6. Deploy workflow
- The SERVER belongs to the user: they start/stop it in their terminal; I may
  kill/upgrade only when they ask. Upgrade runs from repo root:
  `.venv/bin/python3 ./odoo-bin -c odoo.conf -d cyllo -u cyllo_web --stop-after-init`
- Asset-only changes (scss/js/xml in existing globs): server restart + hard
  refresh (Ctrl+Shift+R) is enough — no `-u` upgrade.
- New files/folders or DB-data changes (views, templates): they land on either a
  restart (assets cached at boot) or, for DB-stored views, on `-u cyllo_web`.
- Always check the upgrade log for `ERROR|Traceback` and for stale asset names.

## 7. Kept scope (per owner decision)
Keep the minimal pruned scope: onboarding suite, menu sidebar, navbar styling,
public auth/db-manager surface, plus the themeable dark mode described in §5.
Everything else removed earlier (Dark Reader hacks, extra systray items, master
search, etc.) stays out BY DESIGN unless the owner asks.

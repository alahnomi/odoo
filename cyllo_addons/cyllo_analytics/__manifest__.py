# -*- coding: utf-8 -*-
#############################################################################
#
#    Cyllo Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cyllo(<https://www.cyllo.com>)
#    Author: Cyllo(<https://www.cyllo.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
{
    'name': 'Cyllo Analytics',
    'category': 'Extra Tools',
    'summary': """This module helps businesses with the ability to transform raw data into actionable insights""",
    'description': 'Cyllo Dashboard is a robust module amplifying data analytics and reporting in cyllo ERP. It '
                   'converts raw data into actionable insights, empowering informed decisions and strategic planning.',
    'version': "3.0.0",
    'author': "Cyllo",
    'company': "Cyllo",
    'maintainer': "Cyllo",
    'website': "https://www.cyllo.com",
    # 'iap' added: models/dashboard_sheet.py imports odoo.addons.iap.tools at module
    # load and calls iap_tools.iap_jsonrpc() for the AI endpoint. It resolved only
    # because iap ships with core and happened to be on the addons path -- an
    # undeclared dependency that would break the moment it is not.
    'depends': ['cyllo_base', 'web', 'base_automation', 'mail', 'iap'],
    'icon': '/cyllo_analytics/static/description/cyllo_analytics.svg',
    'data': [
        'security/dashboard_config_security.xml',
        'data/banner/dashboard_banner.xml',
        'data/dashboard_sheet_type_data.xml',
        'data/calculation_preset_data.xml',
        'data/dashboard_global_filter_data.xml',
        'data/theme/dashboard_theme_cyllo.xml',
        'data/theme/dashboard_theme_walden.xml',
        'data/theme/dashboard_theme_infographic.xml',
        'data/theme/dashboard_theme_roma.xml',
        'data/theme/dashboard_theme_chalk.xml',
        'data/theme/dashboard_theme_essos.xml',
        'data/theme/dashboard_theme_macarons.xml',
        'data/theme/dashboard_theme_vintage.xml',
        'data/theme/dashboard_theme_wonderland.xml',
        'data/theme/dashboard_theme_westeros.xml',
        'data/theme/dashboard_theme_purple_passion.xml',
        'data/theme/dashboard_theme_shine.xml',
        'data/sheet/dashboard_line_sheet_data.xml',
        'wizard/import_xlsx_wizard_views.xml',
        'views/dashboard_config_views.xml',
        'views/custom_imported_table_views.xml',
        'views/presentation_editor_views.xml',
        'views/calculation_preset_views.xml',
        'views/dashboard_sheet.xml',
        'views/cyllo_dashboard_templates.xml',
        'views/res_config_settings_views.xml',
        'data/ir_cron_data.xml',
        'security/ir.access.csv',
    ],
    'uninstall_hook': 'cyllo_d_uninstall_hook',
    'post_init_hook': 'cyllo_d_post_init_hook',
    "external_dependencies": {
        'python': ['tiktoken', 'openpyxl', 'holidays']
        # anomaly_utils.py (statistical outlier scoring for the "Detect
        # Anomalies" sheet toggle) uses only the Python standard library
        # (statistics module) -- no new dependency needed for it.
        # 'holidays' is used by dashboard_sheet.py's _holiday_check(), part
        # of the anomaly explanation: whether a flagged point's date is a
        # public holiday (or next to one) for the company's country.
    },
    'assets': {
        'web.assets_backend': [
            # Vendored libraries moved from static/src/lib to static/lib.
            # odoo/tools/js_transpiler.py is_odoo_module() transpiles EVERYTHING under
            # /static/src unconditionally -- vendored UMD bundles included. That wrapped
            # codeMirror/sql.min.js as an odoo module and turned its AMD branch,
            # define(["../../lib/codemirror"], ...), into a hard dependency on a module
            # that does not exist, so web.assets_backend had an unresolved import and the
            # loader dropped it (plus everything after it, as cascade noise).
            # Under /static/lib the files are left alone, the UMD falls through to its
            # global branch, and SQLEditor.js keeps getting the CodeMirror global it uses.
            #
            # Only what every analytics screen needs is eager here: GridStack, moment
            # (minified, same 2.29.4) and ECharts. Everything else is loaded on demand
            # by static/src/js/lazy_libs.js from static/lib/lazy/ -- html2canvas and
            # jsPDF (export), reveal.js (presentation player), markdown-it (AI chat),
            # ecStat (regression charts) and CodeMirror (SQL editor). They used to sit
            # in this bundle (reveal, markdown-it and ecStat even as blocking CDN
            # <script> tags), costing every backend page of every user.
            # static/lib/eChart/echarts.min.js is ECharts 6.0.0. It used to be named
            # ecStat.min.js and was loaded after a second, 5.4.4 build that it
            # overwrote on window.echarts, so the 5.4.4 build was dropped.
            'cyllo_analytics/static/lib/gridStack/*',
            'cyllo_analytics/static/lib/moment.min.js',
            'cyllo_analytics/static/lib/eChart/*',
            # Stylesheets: every .scss file of this bundle is compiled together, so the order below
            # IS the cascade. It reproduces the order of the former css/* files (see the header of
            # scss/base/common.scss). The tree under static/src/scss mirrors the xml/js/views templates:
            #   xml/<template>.scss, js/<feature>/<template>.scss, views/analytics_kanban/<template>.scss
            # Early layer first (loaded before the shared rules), then the shared base, then the
            # per-template files, which override the base.
            'cyllo_analytics/static/src/scss/_variables.scss',
            'cyllo_analytics/static/src/scss/js/explain_with_ai/ai.scss',
            'cyllo_analytics/static/src/scss/xml/kpi_sheet_card.scss',
            'cyllo_analytics/static/src/scss/base/_keyframes.scss',
            'cyllo_analytics/static/src/scss/base/common.scss',
            'cyllo_analytics/static/src/scss/js/table/table.scss',
            'cyllo_analytics/static/src/scss/xml/alert_configuration_dialog.scss',
            'cyllo_analytics/static/src/scss/xml/cyllo_dashboard.scss',
            'cyllo_analytics/static/src/scss/xml/presentation_editor.scss',
            'cyllo_analytics/static/src/scss/xml/cyllo_sheet.scss',
            'cyllo_analytics/static/src/scss/xml/drag_n_drop.scss',
            'cyllo_analytics/static/src/scss/js/explain_with_ai/explain_with_ai_modal.scss',
            'cyllo_analytics/static/src/scss/js/sheet_filter/fieldAutoComplete.scss',
            'cyllo_analytics/static/src/scss/js/presentation/components/graph_tile.scss',
            'cyllo_analytics/static/src/scss/xml/kpi_sheet.scss',
            'cyllo_analytics/static/src/scss/xml/menu_dialog_templates.scss',
            'cyllo_analytics/static/src/scss/js/presentation/presentation.scss',
            'cyllo_analytics/static/src/scss/xml/presentation_maker.scss',
            'cyllo_analytics/static/src/scss/xml/presets/preset_apply_dialog.scss',
            'cyllo_analytics/static/src/scss/js/explain_with_ai/components/select_user.scss',
            'cyllo_analytics/static/src/scss/js/sheet_filter/sheet_filter.scss',
            'cyllo_analytics/static/src/scss/views/analytics_kanban/analytics_kanban.scss',
            'cyllo_analytics/static/src/views/analytics_kanban/*',
            'cyllo_analytics/static/src/xml/cyllo_dashboard.xml',
            'cyllo_analytics/static/src/xml/configuration_dialog.xml',
            'cyllo_analytics/static/src/xml/menu_dialog_templates.xml',
            'cyllo_analytics/static/src/xml/delete_dialog_templates.xml',
            'cyllo_analytics/static/src/xml/rename_dialog.xml',
            'cyllo_analytics/static/src/xml/edit_dashboard.xml',
            'cyllo_analytics/static/src/xml/presentation_maker.xml',
            'cyllo_analytics/static/src/xml/presentation_editor.xml',
            'cyllo_analytics/static/src/xml/cyllo_sheet.xml',
            'cyllo_analytics/static/src/xml/import_dialog.xml',
            'cyllo_analytics/static/src/xml/drag_n_drop.xml',
            'cyllo_analytics/static/src/xml/FieldTraversalDialog.xml',
            'cyllo_analytics/static/src/xml/kpi_sheet.xml',
            'cyllo_analytics/static/src/xml/filter_dropdown.xml',
            'cyllo_analytics/static/src/js/cyllo_dashboard.js',
            'cyllo_analytics/static/src/js/query/query_manager.js',
            'cyllo_analytics/static/src/js/mixin/*',
            'cyllo_analytics/static/src/js/*',
            'cyllo_analytics/static/src/js/table/*',
            'cyllo_analytics/static/src/js/presentation/*',
            'cyllo_analytics/static/src/js/charts/*',
            'cyllo_analytics/static/src/js/explain_with_ai/components/*',
            'cyllo_analytics/static/src/js/explain_with_ai/*',
            'cyllo_analytics/static/src/js/explain_anomaly/*',
            'cyllo_analytics/static/src/js/presentation/components/*',
            'cyllo_analytics/static/src/js/sheet_filter/*',
            'cyllo_analytics/static/src/js/editor/*',
            'cyllo_analytics/static/src/js/fields/*',
            'cyllo_analytics/static/src/js/presets/preset_apply_dialog.js',
            'cyllo_analytics/static/src/xml/presets/preset_apply_dialog.xml',
            'cyllo_analytics/static/src/js/imported_table_list_view.js',
            'cyllo_analytics/static/src/xml/imported_table_list_view.xml',
            'cyllo_analytics/static/src/js/alert_configuration_dialog.js',
            'cyllo_analytics/static/src/xml/alert_configuration_dialog.xml',
            'cyllo_analytics/static/src/js/cyllo_analytics_notifications.js',
            'cyllo_analytics/static/src/tests/tours/dashboard_onboarding.js',
        ],
        # On-demand library bundles. Nothing here is downloaded until
        # static/src/js/lazy_libs.js calls loadBundle() for it, so none of it
        # weighs on the backend pages that never need it.
        'cyllo_analytics.lib_export': [
            'cyllo_analytics/static/lib/lazy/html2canvas.min.js',
            'cyllo_analytics/static/lib/lazy/jsPdf.min.js',
        ],
        'cyllo_analytics.lib_markdown_it': [
            'cyllo_analytics/static/lib/lazy/markdown-it.min.js',
        ],
        'cyllo_analytics.lib_ecstat': [
            'cyllo_analytics/static/lib/lazy/ecStat.min.js',
        ],
        # sql.min.js registers the SQL mode on the CodeMirror global, so it must
        # stay after codemirror.min.js.
        'cyllo_analytics.lib_codemirror': [
            'cyllo_analytics/static/lib/lazy/codeMirror/codemirror.min.css',
            'cyllo_analytics/static/lib/lazy/codeMirror/lesser_dark.css',
            'cyllo_analytics/static/lib/lazy/codeMirror/codemirror.min.js',
            'cyllo_analytics/static/lib/lazy/codeMirror/sql.min.js',
        ],
        # Only the script is bundled. The reveal themes @import their web fonts
        # by relative url(), which a bundle would break, so the stylesheets are
        # fetched as plain static files by lazy_libs.js.
        'cyllo_analytics.lib_reveal': [
            'cyllo_analytics/static/lib/lazy/reveal/reveal.js',
        ],
        "web.qunit_suite_tests": [
            'cyllo_analytics/static/src/tests/*',
        ],
        'cyllo_web.assets_backend_dark': [
            'cyllo_analytics/static/src/scss/dark/cyllo_analytics.dark.scss',
            'cyllo_analytics/static/src/scss/dark/cyllo_sheet.dark.scss',
        ],
        # Standalone public dashboard share page (controllers/dashboard_public_share.py). It is not an
        # Odoo webclient page, so its stylesheet is compiled through its own bundle.
        'cyllo_analytics.assets_public_share': [
            'cyllo_analytics/static/src/scss/public/public_share.scss',
        ],
    },
    'images': [
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}
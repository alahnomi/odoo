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
import datetime
import functools
import logging
import re
from collections import Counter

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.addons.iap.tools import iap_tools

from . import anomaly_utils


_logger = logging.getLogger(__name__)

AGGREGATE_RE = re.compile(r'\b(SUM|AVG|MIN|MAX|COUNT)\s*\(', re.IGNORECASE)

# Chart types a flagged point can actually be clicked on / colored distinctly
# -- a pie slice, a KPI tile, a map region, etc. have no "point" to mark red
# the same way, so anomaly detection is scoped to these.
ANOMALY_SUPPORTED_CHART_TYPES = ('line', 'bar', 'scatter', 'regressionLineScatter')


@functools.lru_cache(maxsize=1)
def _gpt_tokenizer():
    """The tiktoken encoder, built once per process.

    ``encoding_for_model`` loads the vocabulary (and, the first time on a server,
    downloads it); it used to run again for every token count, and several counts
    are made per AI request.
    """
    import tiktoken
    return tiktoken.encoding_for_model(GPT_MODEL)


@functools.lru_cache(maxsize=64)
def _country_calendar(country_code, year):
    """Public-holiday calendar of a country for a year, built once and reused."""
    import holidays as holidays_pkg
    return holidays_pkg.country_holidays(country_code, years=year)


def _has_aggregate(expression):
    """Return True if the SQL expression already contains an aggregate call."""
    return bool(AGGREGATE_RE.search(expression or ''))


GLOBAL_FILTER_OPERATORS = {'=': '=', '>=': '>=', '<=': '<=', 'in': 'IN'}


SQL_IDENTIFIER_RE = re.compile(
    r'^[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)?$', re.IGNORECASE)

TRAILING_CLAUSE_RE = re.compile(
    r'\b(GROUP\s+BY|ORDER\s+BY|LIMIT|OFFSET)\b', re.IGNORECASE)

GPT_MODEL = "gpt-3.5-turbo"
GPT_TOKN_LMT = 16385
DEFAULT_OLG_ENDPOINT = "https://olg.api.odoo.com"


class DashboardSheet(models.Model):
    """Dashboard Sheet Model"""
    _name = "dashboard.sheet"
    _description = "Dashboard Sheet"
    _inherit = ["image.mixin"]

    name = fields.Char(required=True, copy=True)
    table_ids = fields.One2many(
        "dashboard.sheet.table",
        string="Tables",
        inverse_name="sheet_id"
    )
    filter_ids = fields.One2many(
        "dashboard.sheet.filter",
        "sheet_id",
        string="Filters"
    )
    axis_ids = fields.One2many(
        "dashboard.sheet.axis",
        "sheet_id",
        string="Filters"
    )
    query = fields.Text(
        string="Query Editor",
        compute="_compute_query",
        store=True
    )
    query_gen = fields.Text(string="Query Generated")
    dimension = fields.Char(compute="_compute_dimension")
    measure = fields.Text(compute="_compute_dimension")
    type = fields.Char()
    dimension_axis = fields.Selection(
        [
            ("x", "X"),
            ("y", "Y")
        ]
    )
    is_enabled = fields.Boolean(
        string="Enabled",
        default=True
    )
    limit = fields.Integer(default=0)
    dashboard_sheet_option_ids = fields.One2many(
        "dashboard.sheet.option",
        "dashboard_sheet_id"
    )
    kpi_name = fields.Char(string="Name")
    kpi_target = fields.Float()
    kpi_view = fields.Selection(
        [
            ("View 1", "View 1"),
            ("View 2", "View 2"),
            ("no_view", "No View")
        ],
        string="KPI Target View",
    )
    kpi_description = fields.Text()
    kpi_redirect = fields.Boolean("KPI Redirect")
    kpi_target_perc = fields.Float("KPI Target Percentage")
    kpi_icon = fields.Char("KPI Icon")
    kpi_model = fields.Char("KPI Model")
    sheet_type_id = fields.Many2one(
        "dashboard.sheet.type",
        "Sheet Type"
    )
    sheet_filter_ids = fields.One2many(
        "dashboard.sheet.global",
        "sheet_id"
    )
    currency_id = fields.Many2one(
        'res.currency',
        'Currency'
    )
    annotation_ids = fields.One2many(
        'dashboard.sheet.annotation',
        'sheet_id',
        string='Annotations'
    )
    color_mapping_ids = fields.One2many(
        'dashboard.sheet.color.mapping',
        'sheet_id',
        string='Color Mappings'
    )
    anomaly_detection_enabled = fields.Boolean(
        string='Detect Anomalies',
        default=False,
        help="Flag statistically unusual points on this chart and let the "
             "user click one for an on-demand AI explanation. Off by "
             "default: scoring only runs for sheets that opt in."
    )
    anomaly_sensitivity = fields.Float(
        string='Anomaly Sensitivity',
        default=3.5,
        help="Robust z-score threshold used to flag a point as anomalous. "
             "Lower values are more sensitive (flag more points); higher "
             "values are stricter (flag fewer, more extreme points)."
    )
    anomaly_color = fields.Char(
        string='Anomaly Color',
        default='#DC2626',
        help="Color used to mark a statistically unusual point on the chart."
    )

    @api.model
    def _get_sheet_types(self):
        """Chart types for the sheet editor."""
        sheet_types = self.env["dashboard.sheet.type"].search_read([])
        for sheet_type in sheet_types:
            image = sheet_type.get("image")
            if isinstance(image, dict):
                sheet_type["image"] = image.get("content") or False
        return sheet_types

    @api.model
    def get_config_data(self):
        """Method to get configuration data."""
        get_str = self.env["ir.config_parameter"].sudo().get_str
        is_enable = get_str("cyllo_analytics.limit_record")
        limit = get_str("cyllo_analytics.limit")
        company = self.env.company
        default_theme = self.env.ref("cyllo_analytics.dashboard_theme_cyllo", raise_if_not_found=False)
        theme_colors = []
        if default_theme:
            theme_colors = default_theme.theme_color_ids.mapped("name")
        return {
            "is_enable": is_enable,
            "limit": limit if is_enable else 0,
            "sheet_types": self._get_sheet_types(),
            "currency": {
                "id": company.currency_id.id,
                "display_name": company.currency_id.display_name,
            },
            "theme_color_ids": theme_colors,
        }

    @api.depends("axis_ids.alias")
    def _compute_dimension(self):
        """Method to compute dimension and measure fields based on axis aliases."""
        for rec in self:
            dimension = rec.axis_ids.filtered(
                lambda x: x.type == "dimension").mapped(
                "alias"
            )
            rec.dimension = dimension[0] if dimension else False
            measure = rec.axis_ids.filtered(
                lambda x: x.type == "measure").mapped(
                "alias"
            )
            rec.measure = str(measure)

    @api.depends(
        "axis_ids.alias", "axis_ids.column", "axis_ids.type",
        "axis_ids.aggregate_func", "axis_ids.sort_desc",
        "table_ids.join", "table_ids.linked", "limit",
        "filter_ids.is_active", "filter_ids.domain", "query_gen"
    )
    def _compute_query(self):
        """Generate the query from the given data"""
        for rec in self:
            if rec.query_gen:
                rec.query = rec.query_gen
                continue
            company_currency_id = str(self.env.company.currency_id.id)

            columns = rec.axis_ids.filtered(
                lambda x: x.type in ["measure", "dimension"]
            )
            joins = rec.table_ids.sorted(lambda x: bool(x.linked)).mapped(
                "join")
            where = rec.filter_ids.filtered(lambda x: x.is_active)
            measure_with_agg = columns.filtered(
                lambda x: x.type == 'measure' and _has_aggregate(x.query)
            )
            group_by = rec.axis_ids.filtered(lambda x: x.type == "group")
            if group_by or measure_with_agg:
                for col in columns:
                    if col.type == 'measure' and not _has_aggregate(col.query):
                        raw_expr = col.query.split(' AS ')[0].strip() if ' AS ' in (col.query or '') else col.column
                        agg = (col.aggregate_func or 'SUM').upper()
                        aggregated = f"{agg}({raw_expr}) AS {col.alias}"
                        # A write inside a compute re-triggers recomputation, so skip
                        # it when the axis already holds this exact query.
                        if col.query != aggregated:
                            col.query = aggregated
            col_queries = [
                (q or '').replace('{selectedCurrency}', company_currency_id)
                for q in columns.mapped('query')
            ]
            query = f"""SELECT {', '.join(col_queries)} FROM {' '.join(joins)}"""
            if where:
                # Resolve placeholder in WHERE domain clauses (safety net)
                where_clauses = [
                    (d or '').replace('{selectedCurrency}', company_currency_id)
                    for d in where.mapped('domain')
                ]
                query += f" WHERE {' AND '.join(where_clauses)}"
            not_columns_group = columns.filtered(lambda x: not _has_aggregate(x.query))
            if group_by:
                valid_group_by = group_by.filtered(lambda x: not any(agg in (x.column or '').upper() for agg in ['SUM(', 'AVG(', 'COUNT(', 'MIN(', 'MAX(']))
                
                group_by_clauses = []
                if valid_group_by:
                    group_by_clauses.extend(valid_group_by.mapped('column'))
                if not_columns_group:
                    group_by_clauses.extend(not_columns_group.mapped('alias'))
                
                if group_by_clauses:
                    query += f" GROUP BY {', '.join(group_by_clauses)}"
            elif measure_with_agg:
                group_targets = not_columns_group.mapped('alias')
                if group_targets:
                    query += f" GROUP BY {', '.join(group_targets)}"
            order_by = rec.axis_ids.filtered(lambda x: x.type == "order")
            if order_by:
                order_clauses = []
                for o in order_by:
                    matched_col = columns.filtered(lambda x: x.alias == o.alias or x.column == o.column)
                    order_expr = matched_col[0].alias if matched_col else o.column
                    order_clauses.append(f"{(order_expr or '').replace('{selectedCurrency}', company_currency_id)} {'DESC' if o.sort_desc else 'ASC'}")
                query += f" ORDER BY {', '.join(order_clauses)}"
            else:
                initial = False
                if group_by:
                    initial = group_by.mapped("column")[0]
                elif measure_with_agg and not_columns_group:
                    initial = not_columns_group.mapped("alias")[0]
                else:
                    main_table = rec.table_ids.filtered(lambda x: not x.linked)
                    if main_table:
                        main_table = main_table[-1]
                        initial = f"{main_table.join}.id" if main_table else False
                if initial:
                    query += f" ORDER BY {initial}"

            limit = rec.limit
            if limit:
                query += f" LIMIT {limit}"
            rec.query = query

    @api.model
    def update_limit(self, limit, ttype):
        """Method to check if a limit can be updated for a given chart type."""
        return (limit > 30 or not limit) and ttype in [
            "pie",
            "doughnut",
            "radar",
            "funnel",
        ]

    @api.model_create_multi
    def create(self, vals_list):
        """Method to create records.

        The parameter was already NAMED vals_list but decorated @api.model, which does
        not normalise: the base create is @api.model_create_multi, so any batched create
        (imports, multi-record web_save, Command.create on a o2m) handed this a LIST and
        `vals_list.get(...)` raised AttributeError. Sibling models here were already on
        model_create_multi; this one was the odd one out.
        """
        for vals in vals_list:
            limit = vals.get("limit", 0)
            ttype = (
                self.env["dashboard.sheet.type"]
                .browse(vals.get("sheet_type_id"))
                .ttype
            )
            if self.update_limit(limit, ttype):
                vals["limit"] = 30
        return super().create(vals_list)

    def write(self, vals):
        """Method to write data to the record."""
        if len(self) > 1 and ("limit" in vals or "sheet_type_id" in vals):
            # The limit rule below reads the current limit/type of ONE sheet.
            for sheet in self:
                sheet.write(dict(vals))
            return True
        if "limit" in vals or "sheet_type_id" in vals:
            limit = vals.get("limit", self.limit)
            ttype_id = vals.get("sheet_type_id", self.sheet_type_id.id)
            ttype = self.env["dashboard.sheet.type"].browse(ttype_id).ttype
            if self.update_limit(limit, ttype):
                vals["limit"] = 30
        return super().write(vals)

    @api.model
    @api.ormcache('model_name', 'lang', 'group_ids')
    def _stored_fields_of(self, model_name, lang, group_ids):
        """Metadata of the stored fields of a model, as the sheet editor needs it.

        ``fields_get()`` builds labels, selections and translations for every
        field of the model, and the editor asks for it once per joined table and
        again from several dialogs. The result only depends on the model, the
        language and which groups the user is in (fields can be group
        restricted), so it is cached on exactly those and dropped with the
        registry. Callers must treat the returned dict as read-only.
        """
        fields_get = self.env[model_name].fields_get()
        return dict(
            filter(lambda x: x[1].get("store", False), fields_get.items())
        )

    @api.model
    def get_data(self, model_id):
        """Get the data for the given model"""
        model = self.env["ir.model"].browse(model_id)
        model_obj = self.env[model.model]
        all_fields = self._stored_fields_of(
            model.model, self.env.lang or 'en_US',
            tuple(sorted(self.env.user._get_group_ids())))
        return {
            "name": model.display_name,
            "model": model.model,
            "id": model_id,
            "table": model_obj._table,
            "fields": all_fields,
        }

    @api.model
    def update_data(self, data):
        """Method to update data based on received input (optimized)."""
        vals = {}
        show_position_warning = False
        if data.get("image"):
            vals["image_1920"] = data["image"].split(",")[1]
        if data.get("name"):
            vals["name"] = data["name"]
        if data.get("currency"):
            vals["currency_id"] = data["currency"]
        if "limit" in data:
            vals["limit"] = data["limit"]
        if data.get("query"):
            vals["query_gen"] = data["query"]
        if data.get("type"):
            vals["type"] = data["type"][1]
            vals["sheet_type_id"] = data["type"][0]
        if data.get("dimension_axis"):
            vals["dimension_axis"] = data["dimension_axis"]
        if "anomaly_detection_enabled" in data:
            vals["anomaly_detection_enabled"] = bool(data["anomaly_detection_enabled"])
        if "anomaly_sensitivity" in data and data["anomaly_sensitivity"]:
            vals["anomaly_sensitivity"] = float(data["anomaly_sensitivity"])
        if data.get("anomaly_color"):
            vals["anomaly_color"] = data["anomaly_color"]

        if vals.get("anomaly_detection_enabled"):
            effective_type = vals.get("type")
            if not effective_type and data.get("id"):
                effective_type = self.browse(data["id"]).type
            if effective_type not in ANOMALY_SUPPORTED_CHART_TYPES:
                vals["anomaly_detection_enabled"] = False
        if data.get("annotations"):
            pass
        if data.get("kpi"):
            kpi = data["kpi"]
            vals.update({
                "kpi_target": kpi.get("target"),
                "kpi_view": kpi.get("measureView"),
                "kpi_description": kpi.get("description"),
                "kpi_redirect": kpi.get("redirect"),
                "kpi_name": kpi.get("name"),
                "kpi_target_perc": kpi.get("kpiTarget") if isinstance(kpi.get("kpiTarget"), (int, float)) else 0,
                "kpi_icon": kpi.get("icon"),
            })

        if data.get("id"):
            rec = self.browse(data["id"])
            old_type = rec.type
            new_type = vals.get("type", old_type)
            is_graph_before_now_kpi = old_type != "kpi" and new_type == "kpi"
            is_kpi_before_now_graph = old_type == "kpi" and new_type != "kpi"
            is_chart_before_now_table = old_type not in ("kpi", "table") and new_type == "table"
            is_table_before_now_chart = old_type == "table" and new_type not in ("kpi", "table")
            rec.write(vals)

            configs = [c["id"] for c in data.get("configs", [])]
            sheet_option_ids = rec.dashboard_sheet_option_ids.filtered(
                lambda x: x.dashboard_config_id.id in configs
            ).ids
            is_new_sheet = not bool(len(data.get("configs", [])) > len(sheet_option_ids))

            if is_graph_before_now_kpi:
                for record in rec.dashboard_sheet_option_ids:
                    record.write({"attributes": {**record.attributes, "graph_width": 3, "graph_height": 2}})
            if is_kpi_before_now_graph:
                show_position_warning = True
                rec.dashboard_sheet_option_ids.unlink()
            if is_chart_before_now_table:
                show_position_warning = True
                rec.dashboard_sheet_option_ids.unlink()
            if is_table_before_now_chart:
                show_position_warning = True
                rec.dashboard_sheet_option_ids.unlink()
        else:
            rec = self.create(vals)
            is_new_sheet = True

        config_ids = [config_id["id"] for config_id in data.get("configs", [])]
        if config_ids:
            # One query for "which of these dashboards already hold the sheet"
            # instead of loading every dashboard's full sheet list.
            already_linked = set(self.env["dashboard.config"].search([
                ("id", "in", config_ids), ("sheet_ids", "in", rec.id),
            ]).ids)
            for config in self.env["dashboard.config"].browse(config_ids):
                if config.id not in already_linked:
                    config.write({"sheet_ids": [fields.Command.link(rec.id)]})

        batch_vals = {}

        filter_commands = []
        sheet_filter = []
        for where in data.get("where", []):
            w_vals = {
                "name": where["name"],
                "domain": where["domain"],
                "is_active": where["active"],
                "domain_py_expression": where["domain_py_expression"],
            }
            if not str(where.get("id")).isdigit():
                w_vals["sheet_id"] = rec.id
                sheet_filter.append(w_vals)
            else:
                filter_commands.append(fields.Command.update(int(where["id"]), w_vals))
        if sheet_filter:
            # One create for all the new filters (in order), then hand each id back.
            created = self.env["dashboard.sheet.filter"].create(sheet_filter)
            for w_vals, filter_id in zip(sheet_filter, created):
                w_vals["id"] = filter_id.id
        if filter_commands: batch_vals["filter_ids"] = filter_commands

        # table_ids
        table_commands = []
        for join in data.get("joinData", []):
            j_vals = {
                "name": join["name"],
                "model": join["model"],
                "join": join["join"],
                "linked": join.get("string", False),
                "field": join.get("field", False),
                "model_id": join.get("model_id", False),
            }
            if not join.get("id"):
                table_commands.append(fields.Command.create(j_vals))
            else:
                table_commands.append(fields.Command.update(join["id"], j_vals))
        if table_commands: batch_vals["table_ids"] = table_commands

        axis_commands = []
        incoming_axis_ids = set()
        dim = data.get("dimension")
        if dim and dim.get("id"):
            incoming_axis_ids.add(dim["id"])
        for msr in data.get("measure", []):
            if msr.get("id"):
                incoming_axis_ids.add(msr["id"])
        existing_dim_measure = rec.axis_ids.filtered(lambda x: x.type in ('dimension', 'measure'))
        orphaned = existing_dim_measure.filtered(lambda x: x.id not in incoming_axis_ids)
        if orphaned:
            orphaned.unlink()

        if dim:
            d_vals = {k: dim[k] for k in ["value", "alias", "query", "column"] if k in dim}
            d_vals.update({
                "type": "dimension", "is_preset": dim.get("isPreset", False),
                "raw_formula": dim.get("rawFormula", False), "variables": dim.get("variables", False),
                "preset_id": dim.get("preset_id", False),
                "calculation_type": dim.get("calculation_type", False),
                "aggregate_func": dim.get("aggregate_func", False),
                "variable_configs": dim.get("variable_configs", False),
            })
            if not dim.get("id"): axis_commands.append(fields.Command.create(d_vals))
            else: axis_commands.append(fields.Command.update(dim["id"], d_vals))

        for msr in data.get("measure", []):
            m_vals = {k: msr[k] for k in ["value", "alias", "query", "column", "monetaryInBase"] if k in msr}
            m_vals.update({
                "type": "measure", "is_preset": msr.get("isPreset", False),
                "raw_formula": msr.get("rawFormula", False), "variables": msr.get("variables", False),
                "preset_id": msr.get("preset_id", False),
                "calculation_type": msr.get("calculation_type", False),
                "aggregate_func": msr.get("aggregate_func", False),
                "variable_configs": msr.get("variable_configs", False),
            })
            if not msr.get("id"): axis_commands.append(fields.Command.create(m_vals))
            else: axis_commands.append(fields.Command.update(msr["id"], m_vals))

        rec.axis_ids.filtered(lambda x: x.type == 'group').unlink()
        for grp in data.get("group_by", []):
            g_vals = {k: grp[k] for k in ["value", "alias", "query", "column"] if k in grp}
            g_vals.update({
                "source_column": grp.get("source_column", False), "date_group": grp.get("date_group", False),
                "type": "group",
            })
            axis_commands.append(fields.Command.create(g_vals))

        for ord in data.get("order_by", []):
            o_vals = {k: ord[k] for k in ["value", "alias", "query", "column", "sort_desc"] if k in ord}
            o_vals["type"] = "order"
            if not ord.get("id"): axis_commands.append(fields.Command.create(o_vals))
            else: axis_commands.append(fields.Command.update(ord["id"], o_vals))
        if axis_commands: batch_vals["axis_ids"] = axis_commands

        # Global Options (sheet_filter_ids)
        if data.get("options"):
            global_commands = []
            # One lookup for the sheet's existing options (first one wins, as the
            # old per-option search(limit=1) did) instead of a search per option.
            existing_by_filter = {}
            for existing in self.env["dashboard.sheet.global"].search(
                    [("sheet_id", "=", rec.id)], order="id"):
                existing_by_filter.setdefault(existing.global_filter_id.id, existing.id)
            for option in (data["options"].values() if isinstance(data["options"], dict) else data["options"]):
                if not option: continue
                o_vals = {
                    "sheet_id": rec.id, "global_filter_id": option["global_filter_id"],
                    "field": option["field"], "name": option["name"],
                }
                existing_id = existing_by_filter.get(option["global_filter_id"])
                if existing_id: global_commands.append(fields.Command.update(existing_id, o_vals))
                else: global_commands.append(fields.Command.create(o_vals))
            if global_commands: batch_vals["sheet_filter_ids"] = global_commands

        if batch_vals:
            rec.write(batch_vals)

        # Update Color Mappings
        if "color_mappings" in data:
            new_mappings = []
            for mapping in data["color_mappings"]:
                val_max = mapping.get("max_value", "")
                new_mappings.append({
                    "sheet_id": rec.id,
                    "measure_alias": mapping.get("measure_alias"),
                    "min_value": float(mapping.get("min_value", 0)),
                    "max_value": str(val_max) if val_max is not None else "",
                    "color": mapping.get("color", "#344BD2"),
                    "indicator": mapping.get("indicator", ""),
                    "notes": mapping.get("notes", ""),
                })
            # The editor posts the full list on every save; only touch the table
            # when it actually differs from what is stored.
            if not self._same_rows(
                    rec.color_mapping_ids, new_mappings,
                    ("measure_alias", "min_value", "max_value", "color", "indicator", "notes")):
                rec.color_mapping_ids.unlink()
                if new_mappings:
                    self.env["dashboard.sheet.color.mapping"].create(new_mappings)
        
        # Update Annotations (Dedicated section)
        if "annotations" in data:
            new_notes = [{
                "sheet_id": rec.id,
                "measure_alias": note.get("measure_alias"),
                "dimension_label": note.get("dimension_label"),
                "notes": note.get("notes", ""),
            } for note in data["annotations"]]
            if not self._same_rows(
                    rec.annotation_ids, new_notes,
                    ("measure_alias", "dimension_label", "notes")):
                rec.annotation_ids.unlink()
                if new_notes:
                    self.env["dashboard.sheet.annotation"].create(new_notes)

        rec.unlink_data(data.get("unlink_list", {"axis":[], "tables":[], "where":[], "configs":[]}))
        return {
            "rec_id": rec.id,
            "sheet_filter": sheet_filter,
            "is_new_sheet": is_new_sheet,
            "show_position_warning": show_position_warning,
        }

    @staticmethod
    def _same_rows(records, new_vals, keys):
        """Whether ``records`` (in id order) already hold ``new_vals`` for ``keys``.

        Empty strings and None are compared as "unset", which is how the ORM
        stores them, so a value that round-trips through the database does not
        count as a change.
        """
        def norm(value):
            return False if value in ('', None) else value

        current = [tuple(norm(record[key]) for key in keys) for record in records]
        wanted = [tuple(norm(vals.get(key)) for key in keys) for vals in new_vals]
        return current == wanted

    def set_sheet_position(self, config_id, **kwargs):
        """Method to set the position of the sheet within a dashboard configuration."""
        self.write(
            {
                "dashboard_sheet_option_ids": [
                    fields.Command.create(
                        {"dashboard_config_id": config_id, "attributes": kwargs}
                    )
                ]
            }
        )

    def unlink_data(self, unlink_list):
        """Method to unlink data based on the provided unlink list."""
        if unlink_list["axis"]:
            self.env["dashboard.sheet.axis"].browse(
                unlink_list["axis"]).unlink()
        if unlink_list["tables"]:
            self.env["dashboard.sheet.table"].browse(
                unlink_list["tables"]).unlink()
        if unlink_list["where"] and isinstance(unlink_list["where"], int):
            self.env["dashboard.sheet.filter"].browse(
                unlink_list["where"]).unlink()
        for config in unlink_list["configs"]:
            attributes = self.env["dashboard.sheet.option"].search(
                [
                    ("dashboard_sheet_id", "=", self.id),
                    ("dashboard_config_id", "=", config),
                ]
            )
            attributes.unlink()
            self.env["dashboard.config"].browse(config).write(
                {"sheet_ids": [fields.Command.unlink(self.id)]}
            )

    @staticmethod
    def count_gpt_tokens(text):
        """Returns the length of the tokens.

        tiktoken is imported lazily: it is needed only by the "Explain with AI"
        path, and a top-level import made the whole module fail to LOAD when the
        package was absent -- taking every dashboard down with it.
        """
        try:
            tokenizer = _gpt_tokenizer()
        except ImportError as exc:
            raise UserError(_(
                "The 'Explain with AI' feature requires the 'tiktoken' Python package, "
                "which is not installed on this server (pip install tiktoken)."
            )) from exc

        tokens = tokenizer.encode(text)
        return len(tokens)

    @staticmethod
    def get_base_prompt(prompt_data, regenerate=False):
        prompt = (
            "Generate an explanation using AI for the given graph data. "
            f"Graph data {prompt_data}. The AI should provide a "
            "comprehensive and insightful short explanation of the "
            "data presented in the graph, including key trends, "
            "anomalies, and any significant insights. The explanation "
            "should be suitable for inclusion in a BI dashboard's "
            "'Explain with AI' feature, and it should be clear and "
            "understandable to a non-technical audience. Please provide "
            "a detailed explanation of the data in the graph, "
            "highlighting any critical data points, changes over time, "
            "and any correlations or patterns that might be of "
            "significance to the viewer. Feel free to use natural "
            "language and provide context that enhances the user's "
            "understanding of the data. Also, highlight only the "
            "important parts (words) with two asterisks at the "
            "beginning and at the end, Make sure it is in "
            "MarkDown language."
        )
        # Todo: Add user lang to the gpt
        if regenerate:
            prompt += (
                "Regenerate the response different from previous "
                "one and it should be shorter and very understandable."
            )

        return prompt

    def base_prompt_generator(self, prompt_data, regenerate=False):
        prompt_len = len(prompt_data)
        percentage_cuts = [
            0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9,
            0.91, 0.92, 0.93, 0.94, 0.95, 0.96, 0.97,
            0.98, 0.99, 0.991, 0.992, 0.993, 0.994, 0.995,
            0.996, 0.997, 0.998, 0.999
        ]  # Cut percentages
        prompt = self.get_base_prompt(prompt_data, regenerate)
        token_count = self.count_gpt_tokens(prompt)
        if token_count <= GPT_TOKN_LMT:
            return prompt, 1, token_count

        def attempt(cut):
            candidate = self.get_base_prompt(
                prompt_data[int(prompt_len * cut):], regenerate)
            return candidate, self.count_gpt_tokens(candidate)

        # A bigger cut can only shorten the prompt, so the first cut that fits is
        # found by binary search (about 5 tokenisations) instead of walking all 25
        # cuts and tokenising a near-full-size prompt each time. The old fitted
        # branch also returned a 2-tuple that the caller then failed to unpack.
        low, high = 0, len(percentage_cuts) - 1
        best = None
        while low <= high:
            mid = (low + high) // 2
            candidate, count = attempt(percentage_cuts[mid])
            if count <= GPT_TOKN_LMT:
                best = (candidate, 1 - percentage_cuts[mid], count)
                high = mid - 1
            else:
                low = mid + 1
        if best:
            return best
        # Nothing fits: same fallback as before, the smallest slice we allow.
        candidate, count = attempt(percentage_cuts[-1])
        return candidate, 1 - percentage_cuts[-1], count

    @api.model
    def explain_with_ai(self, prompt_data, regenerate=False):
        """Generate an explanation using AI for the given graph data."""
        prompt, cut, token_count = self.base_prompt_generator(prompt_data,
                                                              regenerate)
        is_error = not bool(prompt_data)
        return {
            **self._make_ai_response(prompt, is_error, [], cut),
            "request_token": token_count
        }

    @api.model
    def chat_with_ai(self, prompt, conversation_history):
        request_token = self.count_gpt_tokens(prompt)
        return {**self._make_ai_response(prompt, False,
                                         conversation_history, 1),
                "request_token": request_token}

    @api.model
    def score_anomaly_points(self, rows, dimension_alias, measure_aliases, sensitivity=None):
        """Flag statistically unusual points in already-fetched chart rows.

        ``rows`` is the chart's own query result (a list of dicts, exactly
        what the client already has to draw the chart) -- nothing is
        re-queried here. Scoring is plain statistics (see anomaly_utils),
        not AI; only a flagged point's own summary ever reaches the AI, via
        explain_anomaly_point, and only when the user clicks it.

        ``sensitivity`` is the per-sheet robust z-score threshold (lower =
        more sensitive); falls back to anomaly_utils' default when not given.

        Passes the dimension's own values through as ``dates`` so
        anomaly_utils.score_series can (when they parse as real dates) also
        score each point against its own weekday's history -- a Friday
        that is always busy no longer gets flagged just for being busier
        than a Monday.

        Returns ``{"anomaly_points": [...]}``, one entry per flagged point,
        each keyed by (measure_alias, dimension_label) the same way
        annotations and color_mappings already are, so the chart can match
        them back to the point that triggered them.
        """
        anomaly_points = []
        messages = []
        if not rows or not dimension_alias or not measure_aliases:
            return {"anomaly_points": anomaly_points}

        score_kwargs = {}
        if sensitivity:
            score_kwargs['threshold'] = float(sensitivity)

        dates = [row.get(dimension_alias) for row in rows]
        for measure_alias in measure_aliases:
            values = [row.get(measure_alias) for row in rows]
            result = anomaly_utils.score_series(values, dates=dates, **score_kwargs)
            if not result.get('ok'):
                messages.append(result.get('message'))
                continue
            for point in result['points']:
                if not point['is_anomaly']:
                    continue
                row = rows[point['index']]
                anomaly_points.append({
                    **point,
                    'measure_alias': measure_alias,
                    'dimension_label': str(row.get(dimension_alias)),
                })
        return {
            "anomaly_points": anomaly_points,
            "message": messages[0] if messages else None,
        }

    @api.model
    def _dimension_domain(self, dim_axis, dimension_label, Model):
        """Best-effort Odoo domain selecting the records behind one
        dimension bucket of a chart, for record-level anomaly evidence.

        Mirrors the equality domain the client already builds for
        click-to-drill-down (onChartClick); the one addition is widening a
        date/datetime field to a day range, since the chart's own label is
        a formatted day string, not something '=' can match in SQL.

        The label's format depends entirely on how the dimension was built
        in the Builder -- a raw per-row chart shows an ISO timestamp
        ("2026-11-24 05:43:17"), while a "Group By Day" chart shows TO_CHAR's
        own style ("Nov 24, 2026"), and others are possible too. Using only
        an ISO-shaped regex here (as a previous version did) silently found
        ZERO records -- and so zero grounding -- the moment a sheet was
        grouped by day, which is an extremely common case, not an edge one.
        anomaly_utils._parse_date already handles every format this project
        generates (and more), so reuse it instead of a second, narrower
        parser that quietly disagrees with it.
        """
        field_name = (dim_axis.column or '').split('.')[-1]
        if not field_name or field_name not in Model._fields:
            return None
        if Model._fields[field_name].type in ('date', 'datetime'):
            parsed = anomaly_utils._parse_date(dimension_label)
            if parsed is not None:
                day = parsed.isoformat()
                return [
                    (field_name, '>=', '%s 00:00:00' % day),
                    (field_name, '<=', '%s 23:59:59' % day),
                ]
        return [(field_name, '=', dimension_label)]

    @api.model
    def _gather_anomaly_evidence(self, sheet_id, measure_alias, dimension_label):
        """Pull the real records behind one flagged chart point, so the AI
        can point at something concrete instead of only guessing from the
        aggregate number.

        Returns ``None`` when there is no reliable way to re-select the
        underlying rows (a custom/raw-SQL sheet, a formula-based measure
        with no direct column, a joined-table dimension, ...) -- callers
        must fall back to reasoning from the aggregate stats alone rather
        than pretend record-level grounding was used.
        """
        if not sheet_id or not measure_alias or dimension_label is None:
            return None
        sheet = self.browse(int(sheet_id)).exists()
        if not sheet:
            return None
        try:
            sheet.check_access('read')
        except AccessError:
            return None

        primary_table = sheet.table_ids.filtered(lambda t: not t.linked)[:1]
        model_name = primary_table.model
        dim_axis = sheet.axis_ids.filtered(lambda a: a.type == 'dimension')[:1]
        measure_axis = sheet.axis_ids.filtered(
            lambda a: a.type == 'measure' and a.alias == measure_alias)[:1]
        measure_field = (measure_axis.column or '').split('.')[-1]
        if not (model_name and dim_axis and measure_field and model_name in self.env):
            return None

        Model = self.env[model_name]
        if measure_field not in Model._fields:
            return None
        domain = self._dimension_domain(dim_axis, dimension_label, Model)
        if not domain:
            return None

        for f in sheet.filter_ids.filtered('is_active'):
            expr = f.domain_py_expression
            if isinstance(expr, list) and expr:
                domain = domain + expr

        try:
            records = Model.sudo().search(domain, limit=500)
        except Exception:
            _logger.warning("[cyllo_analytics] anomaly evidence lookup failed", exc_info=True)
            return None
        if not records:
            return None

        dim_field_name = (dim_axis.column or '').split('.')[-1]
        dim_is_timestamp = (
            dim_field_name in Model._fields
            and Model._fields[dim_field_name].type == 'datetime'
        )

        values = []  # (display_name, measure_value, timestamp|None)
        for rec in records:
            v = rec[measure_field]
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                ts = rec[dim_field_name] if dim_is_timestamp else None
                values.append((rec.display_name, float(v), ts))
        if not values:
            return None

        # A precise-timestamp dimension can widen to a whole day (see
        # _dimension_domain) even when the CHART itself draws one point per
        # record, not one per day -- so this may have pulled in several
        # sibling records that are NOT this point. Find the one whose own
        # timestamp matches the flagged label exactly, so its own value
        # never gets conflated with the combined total of the rest.
        self_record = None
        if dim_is_timestamp:
            label_text = str(dimension_label)
            for entry in values:
                if entry[2] and str(entry[2]) == label_text:
                    self_record = entry
                    break

        total = sum(v for _, v, _ in values)
        values.sort(key=lambda t: -t[1])
        top_name, top_value, _ = values[0]
        top_share = (top_value / total * 100.0) if total else 0.0
        value_counts = Counter(round(v, 2) for _, v, _ in values)
        duplicate_value, duplicate_count = max(value_counts.items(), key=lambda kv: kv[1])
        has_duplicates = duplicate_count > 1 and duplicate_count / len(values) >= 0.3

        # When the duplicate-valued records also carry a precise timestamp,
        # check whether they were created within seconds/minutes of each
        # other -- turns "might be a duplicate" into a near-certain one.
        duplicate_span_seconds = None
        if has_duplicates:
            dup_timestamps = sorted(
                ts for name, v, ts in values if round(v, 2) == duplicate_value and ts
            )
            if len(dup_timestamps) >= 2:
                duplicate_span_seconds = (dup_timestamps[-1] - dup_timestamps[0]).total_seconds()

        lines = []
        if self_record and len(values) > 1:
            # Per-record chart: be explicit that the point's own value is
            # the single record, not the combined figure below -- that
            # figure is for the rest of the day, shown only as context.
            self_name, self_value, _ = self_record
            others = [e for e in values if e is not self_record]
            lines.append(
                "This flagged point IS one record: '%s', value %.2f -- that is its own "
                "recorded value, matching the actual value above. It shares its calendar "
                "day with %d other record(s) (combined day total %.2f, shown for context "
                "only -- NOT this point's own value):"
                % (self_name, self_value, len(others), total)
            )
            for name, v, _ in others[:10]:
                lines.append("  - %s: %.2f" % (name, v))
            if len(others) > 10:
                lines.append("  ... and %d more record(s)" % (len(others) - 10))
            if has_duplicates and duplicate_span_seconds is not None and round(self_value, 2) == duplicate_value:
                lines.append(
                    "CONFIRMED: this record's value (%.2f) is shared by %d other record(s) "
                    "(%d total, including this one) created only %.0f seconds apart -- "
                    "this point is itself part of a duplicate/repeated batch of entries, "
                    "state that as the cause, not a possibility."
                    % (duplicate_value, duplicate_count - 1, duplicate_count, duplicate_span_seconds))
            elif has_duplicates and duplicate_span_seconds is not None:
                lines.append(
                    "CONFIRMED (context, not this point): %d of the day's %d records share "
                    "a different identical value (%.2f), created only %.0f seconds apart -- "
                    "a duplicate/repeated batch, but a SEPARATE one from this flagged point."
                    % (duplicate_count, len(values), duplicate_value, duplicate_span_seconds))
        else:
            lines.append("%d underlying record(s) make up this point (total %.2f):" % (len(values), total))
            for name, v, _ in values[:10]:
                share = (v / total * 100.0) if total else 0.0
                lines.append("  - %s: %.2f (%.0f%% of the point's total)" % (name, v, share))
            if len(values) > 10:
                lines.append("  ... and %d more record(s)" % (len(values) - 10))
            if len(values) > 1 and top_share >= 40:
                lines.append(
                    "NOTE: a single record ('%s', %.2f) makes up %.0f%% of the total by itself."
                    % (top_name, top_value, top_share))
            if has_duplicates and duplicate_span_seconds is not None:
                lines.append(
                    "CONFIRMED: %d of %d records share the exact same value (%.2f) AND were "
                    "created only %.0f seconds apart -- this is a duplicate/repeated entry, "
                    "state it as the cause, not a possibility."
                    % (duplicate_count, len(values), duplicate_value, duplicate_span_seconds))
            elif has_duplicates:
                lines.append(
                    "NOTE: %d of %d records share the exact same value (%.2f), "
                    "consistent with a duplicate or repeated entry."
                    % (duplicate_count, len(values), duplicate_value))

        return {'record_count': len(values), 'evidence_text': "\n".join(lines)}

    @api.model
    def _holiday_check(self, dimension_label):
        """Is this flagged point's date a public holiday -- or the day
        right before/after one (Christmas Eve, Boxing Day, ...) -- for the
        company's own country? Uses the ``holidays`` package (declared in
        the manifest's external_dependencies), not an installed HR module,
        so it works whether or not hr_holidays is installed.

        Returns ``None`` -- "no opinion" -- when the label isn't a plain
        date, the company has no country set, or that country has no
        calendar in the package; never raises.
        """
        try:
            day = datetime.datetime.strptime(str(dimension_label)[:10], '%Y-%m-%d').date()
        except ValueError:
            return None

        country_code = self.env.company.country_id.code
        if not country_code:
            return None

        try:
            country_calendar = _country_calendar(country_code, day.year)
        except (ImportError, NotImplementedError):
            return None

        name = country_calendar.get(day)
        if name:
            return {'date': day, 'name': name, 'on_holiday': True, 'offset_days': 0}

        for offset in (-1, 1, -2, 2):
            neighbor = day + datetime.timedelta(days=offset)
            name = country_calendar.get(neighbor)
            if name:
                return {'date': neighbor, 'name': name, 'on_holiday': False, 'offset_days': offset}
        return None

    @api.model
    def explain_anomaly_point(self, point_context):
        """On-demand, open-ended AI explanation for one flagged chart point.

        Deliberately not restricted to a fixed list of causes (unlike a
        rule-based root-cause engine): the prompt asks the model to reason
        freely rather than pick from a menu. It is, however, grounded in
        two kinds of real evidence whenever available, rather than left to
        guess:

        - record-level evidence: the actual rows behind the point, pulled
          fresh from the DB when the chart maps to a model+column (see
          _gather_anomaly_evidence) -- catches a single dominant record or
          several sharing a suspiciously identical value (duplicates).
        - weekday seasonality: computed from the chart's own series, no DB
          needed (see anomaly_utils.weekday_seasonality) -- tells the AI
          whether this point's weekday is itself naturally higher/lower,
          so "normal weekly pattern" isn't offered as a guess when the
          numbers actually rule it out.

        Only when NEITHER is available does it fall back to reasoning from
        the aggregate stats alone, and it is told to say so explicitly
        rather than invent a cause.

        Reuses the same AI pipeline as explain_with_ai/chat_with_ai
        (_make_ai_response -> Cyllo AI's LLMClient, or the IAP fallback),
        so it needs no separate credentials handling and degrades the same
        way when no AI provider is configured.
        """
        neighbors = point_context.get('neighbors') or []
        neighbors_text = ", ".join(
            "%s: %s" % (n.get('label'), n.get('value'))
            for n in neighbors if n.get('label') is not None
        ) or "none available"

        evidence = self._gather_anomaly_evidence(
            point_context.get('sheet_id'),
            point_context.get('measure_alias'),
            point_context.get('dimension_label'),
        )

        seasonality = None
        series = point_context.get('series') or []
        target_index = point_context.get('index')
        if series and target_index is not None:
            try:
                seasonality = anomaly_utils.weekday_seasonality(
                    [p.get('label') for p in series],
                    [p.get('value') for p in series],
                    int(target_index),
                    direction=point_context.get('direction'),
                )
            except (TypeError, ValueError):
                seasonality = None

        holiday = self._holiday_check(point_context.get('dimension_label'))

        evidence_parts = []
        if evidence:
            evidence_parts.append(
                "Real records behind this point, pulled fresh from the database "
                "(not an estimate):\n\n%s" % evidence['evidence_text']
            )
        if holiday:
            if holiday['on_holiday']:
                evidence_parts.append(
                    "Calendar check: %(date)s is %(name)s, a public holiday in this "
                    "company's country. A spike or drop on this exact date is "
                    "commonly explained by the holiday itself (closed for business, "
                    "a holiday rush, a one-off promotion, etc.)."
                    % {'date': holiday['date'], 'name': holiday['name']}
                )
            else:
                evidence_parts.append(
                    "Calendar check: %(flagged_date)s is %(offset)d day(s) %(dir)s "
                    "%(holiday_date)s, %(name)s -- a public holiday in this company's "
                    "country -- plausibly within its shopping/closure ripple (e.g. "
                    "Christmas Eve, Boxing Day, a pre-holiday rush or post-holiday lull)."
                    % {
                        'flagged_date': point_context.get('dimension_label'),
                        'offset': abs(holiday['offset_days']),
                        'dir': 'before' if holiday['offset_days'] > 0 else 'after',
                        'holiday_date': holiday['date'],
                        'name': holiday['name'],
                    }
                )
        if seasonality:
            if seasonality['explains_deviation']:
                evidence_parts.append(
                    "Day-of-week check (from the chart's own history): "
                    "%(wd)s normally averages around %(wd_mean)s on this chart, "
                    "versus ~%(other_mean)s on other days -- this weekday is "
                    "itself naturally higher/lower, so a weekly pattern may "
                    "explain part of the deviation. Still judge whether "
                    "%(actual)s is unusual even against that pattern."
                    % {
                        'wd': seasonality['target_weekday'],
                        'wd_mean': seasonality['target_weekday_mean'],
                        'other_mean': seasonality['other_weekdays_mean'],
                        'actual': point_context.get('actual'),
                    }
                )
            else:
                evidence_parts.append(
                    "Day-of-week check (from the chart's own history): "
                    "%(wd)s normally averages around %(wd_mean)s on this chart, "
                    "not meaningfully different from other days (~%(other_mean)s)"
                    " -- so this spike is NOT explained by a weekly pattern."
                    % {
                        'wd': seasonality['target_weekday'],
                        'wd_mean': seasonality['target_weekday_mean'],
                        'other_mean': seasonality['other_weekdays_mean'],
                    }
                )

        if evidence_parts:
            evidence_block = (
                "\n\n".join(evidence_parts) + "\n\n"
                "Ground your answer in this evidence first -- name the actual "
                "record(s) responsible when one stands out, or several share a "
                "suspiciously identical value, or point to the day-of-week "
                "pattern or calendar date when that is what the numbers show. "
                "Match your confidence to the evidence: when a line above is "
                "marked CONFIRMED, or a single record accounts for most of the "
                "total, or the date is an actual public holiday, state that as "
                "THE reason, plainly and directly -- do not hedge with "
                "'might', 'may', 'potential', 'could be' when the evidence is "
                "this direct; that phrasing is for when it genuinely is not. "
                "Only fall back to general statistical reasoning (a trend "
                "shift, a pipeline issue, etc.) if the evidence above is "
                "genuinely inconclusive, and say so plainly if that's the "
                "case -- never claim a cause the evidence doesn't support."
            )
        else:
            evidence_block = (
                "Neither the underlying records, a day-of-week pattern, nor a "
                "calendar/holiday check could be made for this point (likely a "
                "custom-SQL chart, a formula-based measure, or too little "
                "history), so you only have the aggregate numbers above. Make "
                "that explicit, and reason from the statistics alone instead "
                "of asserting a specific cause as if it were confirmed."
            )

        prompt = (
            "A point on a BI dashboard chart was flagged as a statistical "
            "outlier. Here is what was measured, in plain terms:\n\n"
            "- Measure: %(measure_name)s\n"
            "- At: %(dimension_label)s\n"
            "- Actual value: %(actual)s\n"
            "- Normally expected to be between %(expected_low)s and "
            "%(expected_high)s (typical value around %(expected_mid)s)\n"
            "- Deviation from typical: %(deviation_pct)s%% (%(direction)s "
            "normal)\n"
            "- Nearby points for context: %(neighbors_text)s\n\n"
            "%(evidence_block)s\n\n"
            "Explain, in plain language a non-technical business user can "
            "follow, why this point is unusual. State ONE concrete, "
            "evidence-backed reason as the determined cause when the evidence "
            "supports it clearly -- only present multiple possibilities if the "
            "evidence above is genuinely inconclusive. Be concise: 3-5 "
            "sentences, no fixed-format answer required."
        ) % {
            'measure_name': point_context.get('measure_name') or 'this measure',
            'dimension_label': point_context.get('dimension_label'),
            'actual': point_context.get('actual'),
            'expected_low': point_context.get('expected_low'),
            'expected_high': point_context.get('expected_high'),
            'expected_mid': point_context.get('expected_mid'),
            'deviation_pct': point_context.get('deviation_pct'),
            'direction': point_context.get('direction'),
            'neighbors_text': neighbors_text,
            'evidence_block': evidence_block,
        }
        # Low, near-deterministic temperature: this answer is meant to report
        # the strongest evidence computed above consistently, not vary a
        # fact-grounded conclusion call to call the way a creative answer
        # legitimately might.
        return self._make_ai_response(prompt, False, [], 1, temperature=0.1)

    def _ai_error(self, message):
        """Response of a failed AI request, shown in place of the answer."""
        return {
            "is_error": True,
            "api_error": False,
            "explanation": message,
            "cut": 1,
            "response_token": self.count_gpt_tokens(message),
        }

    def _cyllo_ai_client(self):
        """LLM client of the Cyllo AI configuration marked "Use For AI", or None
        when Cyllo AI is not installed or has no complete configuration."""
        if 'cyllo.ai.config' not in self.env:
            return None
        from odoo.addons.cyllo_ai.core.llm_client import LLMClient
        client = LLMClient(self.env)
        return client if client.is_configured() else None

    @api.model
    def is_cyllo_ai_configured(self):
        """Whether a real Cyllo AI configuration is available, as opposed to
        only the free Odoo IAP fallback. The client uses this to decide
        whether an anomaly point opens the full AI-chat experience (chart +
        conversation) or the lightweight single-answer dialog."""
        return bool(self._cyllo_ai_client())

    def _make_ai_response(self, prompt, is_error, conversation_history, cut, temperature=None):
        """Answer through Cyllo AI when it is configured, else through the Odoo AI service.

        ``temperature`` only affects the Cyllo AI path (direct provider
        access) -- the IAP fallback is a fixed Odoo-hosted service with no
        such control, so it's silently ignored there.
        """
        client = self._cyllo_ai_client()
        if client:
            return self.make_response_with_cyllo_ai(client, prompt, is_error,
                                                    conversation_history, cut,
                                                    temperature=temperature)
        return self.make_response_with_default(prompt, is_error,
                                               conversation_history, cut)

    def make_response_with_cyllo_ai(self, client, prompt, is_error,
                                    conversation_history, cut, temperature=None):
        """Answer with the Cyllo AI configuration marked "Use For AI"."""
        messages = list(conversation_history or []) + [
            {"role": "user", "content": prompt}]
        try:
            explanation = client.complete(messages, temperature=temperature)
        except Exception as error:
            _logger.warning("AI Insights request failed: %s", error)
            return self._ai_error(_(
                "Sorry, we could not generate a response. Please try again later.\n\n%s",
                error))
        return {
            "is_error": is_error,
            "api_error": False,
            "explanation": explanation,
            "cut": cut,
            "response_token": self.count_gpt_tokens(explanation),
        }

    def make_response_with_default(self, prompt, is_error,
                                   conversation_history, cut):
        """Answer with the Odoo AI service (IAP)."""
        IrConfigParameter = self.env["ir.config_parameter"].sudo()
        database_id = IrConfigParameter.get_str("database.uuid")
        try:
            response = iap_tools.iap_jsonrpc(
                DEFAULT_OLG_ENDPOINT + "/api/olg/1/chat",
                params={
                    "prompt": prompt,
                    "conversation_history": conversation_history or [],
                    "database_id": database_id,
                },
                timeout=30,
            )
        except AccessError:
            return self._ai_error(_("Oops, it looks like our AI is unreachable!"))
        except Exception:
            return self._ai_error(_(
                "Sorry, we could not generate a response. Please try again later."))
        if response["status"] == "success":
            return {
                "is_error": is_error,
                "api_error": False,
                "explanation": response["content"],
                "cut": cut,
                "response_token": self.count_gpt_tokens(response["content"])
            }
        if response["status"] == "error_prompt_too_long":
            return self._ai_error(_(
                "It looks like there's a lot of information to process, The AI "
                "model won't be able to process the request at this time!!"))
        if response["status"] == "limit_call_reached":
            return self._ai_error(_(
                "You've reached the maximum number of requests for now. "
                "Please take a short break and try again later!"))
        return self._ai_error(_(
            "Sorry, we could not generate a response. Please try again later."))

    @staticmethod
    def _tables_in_query(query):
        """The tables a query actually reads, upper-cased.

        A dashboard's global filter is mapped to one field, and a sheet on
        that dashboard may not read the table that field lives on. The
        dashboard skips such a filter rather than producing SQL that cannot
        run; this is the same test, server side.
        """
        upper = (query or '').upper()
        start = upper.find('FROM')
        if start == -1:
            return set()
        return {
            match.group(1)
            for match in re.finditer(
                r'(?:FROM|JOIN)\s+"?([A-Z_][A-Z0-9_]*)"?', upper[start:])
        }

    def _global_filter_where(self, config_id, values, links=None):
        """The WHERE fragment a dashboard's global filters add to this sheet.

        Returns "" when nothing applies, which leaves the sheet's own query
        untouched.

        ``links`` lets a caller that already fetched this sheet's
        ``dashboard.sheet.global`` records for the dashboard (fetch_sheet_data does
        it once for all its sheets) skip the per-sheet search.
        """
        self.ensure_one()
        if not config_id or not values:
            return ''
        if links is None:
            links = self.env['dashboard.sheet.global'].search([
                ('sheet_id', '=', self.id),
                ('global_filter_id.dashboard_config_id', '=', int(config_id)),
            ])
        tables = self._tables_in_query(self.query)
        clauses = []
        for link in links:
            global_filter = link.global_filter_id
            value = (values or {}).get(global_filter.code)
            if value is None or value == '' or value == []:
                continue
            field = (link.field or '').strip()
            if not SQL_IDENTIFIER_RE.match(field):
                _logger.warning(
                    "Skipping global filter %s on sheet %s: %r is not a plain "
                    "column reference", global_filter.code, self.id, field)
                continue
            if '.' in field and field.split('.')[0].upper() not in tables:
                continue
            operator = GLOBAL_FILTER_OPERATORS.get(global_filter.operator)
            if not operator:
                continue
            if operator == 'IN':
                value = tuple(value) if isinstance(value, (list, tuple)) else (value,)
                if not value:
                    continue
            literal = self.env.cr.mogrify('%s', (value,)).decode()
            clauses.append(f"{field} {operator} {literal}")
        return ' AND '.join(clauses)

    @staticmethod
    def _inject_where(query, condition):
        """Add ``condition`` to ``query``, extending any WHERE already there.

        Mirrors applyFilters() in cy_dashboard_mixin.js so a chart filtered
        through a presentation matches the same chart on the dashboard.
        """
        if not condition:
            return query
        start = (query or '').upper().rfind('FROM')
        if start == -1:
            return query
        head, tail = query[:start], query[start:]
        existing = re.search(
            r'\bWHERE\b\s+(.+?)(?=\bGROUP\s+BY\b|\bORDER\s+BY\b|\bLIMIT\b|$)',
            tail, re.IGNORECASE | re.DOTALL)
        if existing:
            # Trailing space matters: the match ends flush against GROUP BY.
            merged = f"WHERE ({existing.group(1).strip()}) AND ({condition}) "
            tail = tail[:existing.start()] + merged + tail[existing.end():]
            return head + tail
        trailing = TRAILING_CLAUSE_RE.search(tail)
        cut = trailing.start() if trailing else len(tail)
        return f"{head}{tail[:cut]} WHERE {condition} {tail[cut:]}".rstrip()

    @api.model
    def fetch_sheet_data(self, sheet_ids, filters=None):
        """Run each sheet's stored query and return ``{sheet_id: rows}``.

        Added for the presentation editor, which draws several charts on one
        slide and would otherwise make a round trip per chart. The SQL is
        read from the sheet record here rather than accepted from the
        caller, so a client can only ask for a sheet *by id* - it cannot
        choose what SQL runs.

        Access is limited to sheets reachable through a dashboard.config the
        user may read, which is what the record rules on that model already
        express.

        ``filters`` carries the presentation's "as shown on dashboard"
        boxes::

            {"<sheet_id>": {"config_id": 7, "values": {"date_0": "2025-01-01"}}}

        Sheets absent from it are run unfiltered, which is the default and
        what every existing caller gets by passing nothing. Only the *values*
        come from the client; the field and operator each value is applied
        through are read from the dashboard's own global filter records, so
        a caller cannot choose what SQL is built.
        """
        if isinstance(sheet_ids, int):
            sheet_ids = [sheet_ids]
        try:
            requested = {int(sheet_id) for sheet_id in (sheet_ids or [])}
        except (TypeError, ValueError):
            return {}
        if not requested:
            return {}

        configs = self.env['dashboard.config'].search(
            [('sheet_ids', 'in', list(requested))])
        allowed = set(configs.sheet_ids.ids) & requested
        unreachable = requested - allowed
        if unreachable:
            # A deck may draw from sheets that sit on no dashboard at all -
            # one hidden from its dashboard, or built straight from Sheets.
            # Those have no dashboard whose rules could grant them, so they
            # fall back to this model's own access. A sheet that IS on a
            # dashboard the user may not read stays refused.
            on_a_dashboard = set(self.env['dashboard.config'].sudo().search(
                [('sheet_ids', 'in', list(unreachable))]).sheet_ids.ids)
            orphans = unreachable - on_a_dashboard
            if orphans:
                allowed |= set(self.search([('id', 'in', list(orphans))]).ids)
        if allowed != requested:
            _logger.warning(
                "fetch_sheet_data: dropping sheet ids not reachable by user "
                "%s: %s", self.env.user.login, sorted(requested - allowed))

        executor = self.env['dashboard.config']
        result = {}

        # The global-filter links of every sheet that asks for filters, in one search
        # (it was one search per sheet), keyed by (sheet, dashboard).
        links_by_key = {}
        if filters:
            wanted_configs = set()
            for sheet_id in allowed:
                entry = filters.get(str(sheet_id)) or filters.get(sheet_id)
                if entry and entry.get('config_id') and entry.get('values'):
                    try:
                        wanted_configs.add(int(entry['config_id']))
                    except (TypeError, ValueError):
                        pass
            if wanted_configs:
                for link in self.env['dashboard.sheet.global'].search([
                        ('sheet_id', 'in', sorted(allowed)),
                        ('global_filter_id.dashboard_config_id', 'in', sorted(wanted_configs))]):
                    key = (link.sheet_id.id, link.global_filter_id.dashboard_config_id.id)
                    links_by_key[key] = links_by_key.get(key, self.env['dashboard.sheet.global']) | link

        for sheet in self.browse(sorted(allowed)):
            query = (sheet.query or '').strip()
            if not query:
                result[str(sheet.id)] = []
                continue
            # A query saved by the sheet editor is deliberately the *base*
            # query: "Base query MUST NOT include dynamic sheet filters so the
            # dashboard can toggle them properly". The dashboard puts them back
            # as it renders and the editor previews with them, so a consumer
            # that runs the bare query shows an unfiltered total nobody else
            # shows. Only query_gen is built that way; a query this model
            # computed already carries them.
            if sheet.query_gen:
                active = sheet.filter_ids.filtered(lambda f: f.is_active)
                domains = [d for d in active.mapped('domain') if d]
                if domains:
                    query = sheet._inject_where(
                        query, ' AND '.join('(%s)' % d for d in domains))
            wanted = (filters or {}).get(str(sheet.id)) or (
                filters or {}).get(sheet.id)
            if wanted:
                try:
                    try:
                        link_key = (sheet.id, int(wanted.get('config_id')))
                    except (TypeError, ValueError):
                        link_key = None
                    condition = sheet._global_filter_where(
                        wanted.get('config_id'), wanted.get('values'),
                        links=(links_by_key.get(link_key, self.env['dashboard.sheet.global'])
                               if link_key else None))
                    query = sheet._inject_where(query, condition)
                except Exception:
                    _logger.exception(
                        "Global filters for sheet %s could not be applied",
                        sheet.id)
            try:
                rows = executor.sql_execute(query)
            except Exception:
                _logger.exception("Query for dashboard sheet %s failed", sheet.id)
                result[str(sheet.id)] = []
                continue
            result[str(sheet.id)] = rows if isinstance(rows, list) else []
        return result

    def get_sheet_data(self):
        """Method to retrieve data related to the sheet."""
        has_error = {"error": False, "value": []}
        configs = self.env["dashboard.config"].search(
            [("sheet_ids", "in", self.ids)])
        where = self.filter_ids.read(["name", "domain", "domain_py_expression", "is_active"])
        for data in where:
            data["active"] = data.pop("is_active")

        join_data = []
        all_models = []
        join = []
        
        # Batch read for table_ids
        tables = self.table_ids.read(["field", "join", "model", "model_id", "name", "linked"])
        for table_val in tables:
            if table_val["model_id"]:
                model_id = table_val["model_id"][0]
                join.append(table_val["join"])
                val = {
                    "field": table_val["field"],
                    "join": table_val["join"],
                    "model": table_val["model"],
                    "model_id": model_id,
                    "name": table_val["name"],
                    "string": table_val["linked"],
                    "id": table_val["id"],
                }
                join_data.append(val)
                all_models.append(
                    {"linked_by": val, **self.get_data(model_id)})
            else:
                has_error["error"] = True
                has_error["value"].append(table_val["model"])
        dimension = self.axis_ids.filtered(
            lambda x: x.type == "dimension").read(
            ["alias", "query", "column", "value", "type", "is_preset", "raw_formula", "variables", "preset_id", "calculation_type", "aggregate_func", "variable_configs"]
        )
        measure = self.axis_ids.filtered(lambda x: x.type == "measure").read(
            ["alias", "query", "monetaryInBase", "column", "value", "type", "is_preset", "raw_formula", "variables", "preset_id", "calculation_type", "aggregate_func", "variable_configs"]
        )
        group = self.axis_ids.filtered(lambda x: x.type == "group").read(
            ["alias", "query", "column", "value", "type", "source_column", "date_group"]
        )
        order = self.axis_ids.filtered(lambda x: x.type == "order").read(
            ["alias", "query", "column", "value", "type", "sort_desc"]
        )
        options = {}
        for option in self.env["dashboard.sheet.global"].search_read(
                [("sheet_id", "=", self.id)]
        ):
            options[option["global_filter_id"][0]] = {
                "id": option["id"],
                "global_filter_id": option["global_filter_id"][0],
                "field": option["field"],
                "name": option["name"],
            }
        primary_model = self.table_ids.filtered(lambda x: not x.linked)[:1].model if self.table_ids else False
        dim_axis = self.axis_ids.filtered(lambda x: x.type == "dimension")[:1]
        dimension_field = dim_axis.column if dim_axis else False
        
        return {
            "has_error": has_error,
            "dimension": dimension,
            "dimension_axis": self.dimension_axis,
            "measure": measure,
            "groupBy": group,
            "orderBy": order,
            "name": self.name,
            "currency": self.currency_id.read(['id', 'display_name']),
            "limit": self.limit,
            "type": [self.sheet_type_id.id, self.type],
            "configs": configs.read(["display_name"]) if configs else [],
            "where": where,
            "join": join,
            "joinData": join_data,
            "models": all_models,
            "options": options,
            "model": primary_model,
            "dimension_field": dimension_field,
            "kpi": {
                "target": self.kpi_target,
                "measureView": self.kpi_view,
                "description": self.kpi_description,
                "redirect": self.kpi_redirect,
                "name": self.kpi_name,
                "kpiTarget": self.kpi_target_perc,
                "icon": self.kpi_icon,
                "model": self.kpi_model,
            },
            "color_mappings": self.color_mapping_ids.filtered(lambda m: not m.notes or m.indicator).read(["measure_alias", "min_value", "max_value", "color", "indicator", "notes"]),
            "annotations": self.annotation_ids.read(["measure_alias", "dimension_label", "notes"]),
            "anomaly_detection_enabled": self.anomaly_detection_enabled,
            "anomaly_sensitivity": self.anomaly_sensitivity,
            "anomaly_color": self.anomaly_color,
            # Only set for sheets authored as raw/custom SQL (no table_ids to
            # rebuild a FROM clause from) - lets the editor restore custom-SQL
            # preview mode instead of trying the table-based builder and
            # showing "No Data Found".
            "query_gen": self.query_gen,
        }

    def get_dashboard_sheet(self):
        """Method to get dashboard sheet data."""
        # Only what create_duplicate copies; a bare read() would also load
        # image_1920 and its four resized variants.
        res = self.read([
            "name", "currency_id", "type", "limit", "query_gen",
            "dimension_axis", "is_enabled",
        ])[0]
        res["name"] = res["name"] + " (COPY)"
        res["currency_id"] = self.currency_id.id
        res["axis_ids"] = self.axis_ids.read()
        res["filter_ids"] = self.filter_ids.read()
        res["sheet_filter_ids"] = self.sheet_filter_ids.read()
        res["sheet_type_id"] = self.sheet_type_id.id
        res["table_ids"] = self.table_ids.read()
        return [res]

    def duplicate_sheet(self):
        """Method to duplicate a dashboard sheet."""
        res = self.get_dashboard_sheet()
        val = self.create_duplicate(res)
        return val.id

    def create_duplicate(self, record):
        """Method to create a duplicate of a dashboard sheet."""
        create_val = [
            {
                "name": sheet["name"],
                "currency_id": sheet["currency_id"],
                "type": sheet["type"],
                "limit": sheet["limit"],
                "query_gen": sheet["query_gen"],
                "dimension_axis": sheet["dimension_axis"],
                "is_enabled": sheet["is_enabled"],
                "axis_ids": [
                    fields.Command.create(
                        {
                            "value": rec["value"],
                            "alias": rec["alias"],
                            "query": rec["query"],
                            "monetaryInBase": rec["monetaryInBase"],
                            "column": rec["column"],
                            "type": rec["type"],
                            "is_preset": rec.get("is_preset", False),
                            "raw_formula": rec.get("raw_formula", False),
                            "variables": rec.get("variables", False),
                            "variable_configs": rec.get("variable_configs", False),
                            "calculation_type": rec.get("calculation_type", False),
                            "aggregate_func": rec.get("aggregate_func", False),
                            "preset_id": rec.get("preset_id")[0] if isinstance(rec.get("preset_id"), tuple) else rec.get("preset_id", False),
                        }
                    )
                    for rec in sheet["axis_ids"]
                ],
                "table_ids": [
                    fields.Command.create(
                        {
                            "name": table["name"],
                            "model": table["model"],
                            "linked": table["linked"],
                            "field": table["field"],
                            "join": table["join"],
                            "model_id": self.env["ir.model"]._get_id(table["model"]) or False,
                        }
                    )
                    for table in sheet["table_ids"]
                ],
                "filter_ids": [
                    fields.Command.create(
                        {
                            "name": filter_data.get("name", False),
                            "domain": filter_data.get("domain", False),
                            "is_active": filter_data.get("is_active", False),
                        }
                    )
                    for filter_data in sheet["filter_ids"]
                ],
            }
            for sheet in record
        ]
        return self.create(create_val)

    def fetch_data(self, field_list, config_id):
        """Method to fetch data related to the sheet."""
        sub_data = (
            self.dashboard_sheet_option_ids.filtered(
                lambda res: res.dashboard_config_id.id == config_id
            )
            .sorted(key="id", reverse=False)
            .read(["attributes"])
        )
        rec = self.read(field_list)[0]
        rec["dashboard_sheet_option_ids"] = sub_data
        rec["filter_ids"] = self.filter_ids.read(
            ["name", "domain", "is_active", "sheet_id", "domain_py_expression"]
        )
        rec["table_ids"] = self.table_ids.read()
        rec["axis_ids"] = self.axis_ids.read()
        filters = self.sheet_filter_ids.filtered(
            lambda res: res.global_filter_id.dashboard_config_id.id == config_id
        )
        rec["sheet_filter_ids"] = (
            [filter_id.get_data() for filter_id in filters] if filters else []
        )
        return rec


class DashboardSheetFilter(models.Model):
    """Dashboard Sheet filter Model"""
    _name = "dashboard.sheet.filter"
    _description = "Dashboard Sheet filter"

    sheet_id = fields.Many2one("dashboard.sheet", index=True)
    name = fields.Char(required=True, copy=True)
    domain = fields.Text()
    domain_py_expression = fields.Json()
    is_active = fields.Boolean("Active", default=True)



class DashboardSheetTable(models.Model):
    """Model representing tables used in dashboard sheets."""
    _name = "dashboard.sheet.table"
    _description = "Dashboard Sheet Table"

    name = fields.Char(required=True, copy=True)
    model = fields.Char(required=True)
    linked = fields.Char("Linked String")
    field = fields.Char()
    join = fields.Text(required=True)
    sheet_id = fields.Many2one("dashboard.sheet", index=True)
    model_id = fields.Many2one(
        "ir.model",
        compute="_compute_model_id"
    )

    @api.depends("model")
    def _compute_model_id(self):
        """"""
        # ir.model._get_id is core's cached name -> id lookup. This compute is
        # non-stored and is read with every table of every sheet on a dashboard
        # load, so a search per record meant one extra query per table.
        IrModel = self.env["ir.model"].sudo()
        for rec in self:
            model_id = IrModel._get_id(rec.model) if rec.model else False
            rec.model_id = IrModel.browse(model_id) if model_id else IrModel



class DashboardSheetAxis(models.Model):
    """Model representing axis values used in dashboard sheets."""
    _name = "dashboard.sheet.axis"
    _description = "Dashboard Sheet Axis"
    _rec_name = "value"

    value = fields.Char("Name")
    alias = fields.Char("Alias")
    query = fields.Text("Text")
    monetaryInBase = fields.Text("Base Value Query")
    column = fields.Char("Column")
    source_column = fields.Char("Source Column", help="Original column before TO_CHAR grouping (e.g. sale_order.create_date)")
    date_group = fields.Char("Date Group", help="Date grouping level: Day, Month, or Year")
    type = fields.Selection(
        selection=[
            ("measure", "Measure"),
            ("dimension", "Dimension"),
            ("group", "Group By"),
            ("order", "Order By"),
        ]
    )
    sort_desc = fields.Boolean("Sort Descending", default=False)
    is_preset = fields.Boolean("Is Preset", default=False)
    raw_formula = fields.Text("Raw Formula")
    variables = fields.Text("Variables")
    calculation_type = fields.Selection([
        ('row', 'Row-level'),
        ('aggregate', 'Aggregated')
    ], string='Calculation Type')
    aggregate_func = fields.Selection([
        ('SUM', 'Sum'),
        ('AVG', 'Average'),
        ('MIN', 'Minimum'),
        ('MAX', 'Maximum'),
        ('COUNT', 'Count')
    ], string='Aggregate Function')
    variable_configs = fields.Text(
        "Variable Configs (JSON)",
        help="JSON: per-variable aggregation, filters, and time ranges"
    )
    preset_id = fields.Many2one(
        "calculation.preset",
        string="Template Preset",
        ondelete="set null",
        index=True
    )
    sheet_id = fields.Many2one(
        "dashboard.sheet",
        "Sheet",
        index=True
    )


class DashboardSheetGlobal(models.Model):
    """Model representing global filters used in dashboard sheets."""
    _name = "dashboard.sheet.global"
    _description = "Dashboard Sheet Global"

    global_filter_id = fields.Many2one("dashboard.global.filter", index=True)
    field = fields.Char()
    name = fields.Char(copy=True)
    sheet_id = fields.Many2one("dashboard.sheet", index=True)

    def get_data(self):
        """Retrieve data related to the global filter."""
        rec = self.read(["field", "name", "sheet_id"])[0]
        rec["global_filter_id"] = self.global_filter_id.read(
            ["name", "type", "dashboard_config_id", "relation", "code",
             "operator"]
        )[0]
        return rec


class DashboardSheetColorMapping(models.Model):
    """Model representing color mapping for measures in dashboard sheets."""
    _name = "dashboard.sheet.color.mapping"
    _description = "Dashboard Sheet Color Mapping"

    sheet_id = fields.Many2one("dashboard.sheet", string="Sheet", ondelete="cascade", index=True)
    measure_alias = fields.Char(string="Measure Alias")
    min_value = fields.Float(string="Min Value")
    max_value = fields.Char(string="Max Value")
    color = fields.Char(string="Color", default="#344BD2")
    indicator = fields.Char(string="Indicator")
    notes = fields.Text(string="Notes")


class DashboardSheetAnnotation(models.Model):
    """Dedicated model for user-added business annotations/notes on specific chart points."""
    _name = "dashboard.sheet.annotation"
    _description = "Dashboard Sheet Annotation"

    sheet_id = fields.Many2one("dashboard.sheet", string="Sheet", ondelete="cascade", index=True)
    measure_alias = fields.Char(string="Measure Alias")
    dimension_label = fields.Char(string="Dimension Label")
    notes = fields.Text(string="Notes")



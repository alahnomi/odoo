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
import logging
import re

import psycopg2

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

MODELS_PER_PAGE = 5
RECORDS_PER_MODEL = 10
TEXT_FIELD_TYPES = ("char", "text", "html", "selection")
TABLE_NAME_RE = re.compile(r"^[a-z_][a-z0-9_]*$")


class MasterSearch(http.Controller):

    @http.route("/cy/master/search", methods=["POST"], type="jsonrpc", auth="user")
    def cy_master_search(self, query="", page=1, company_ids=None):
        query = (query or "").strip()
        try:
            page = max(int(page or 1), 1)
        except (TypeError, ValueError):
            page = 1

        company_ids = self._cy_allowed_company_ids(company_ids)
        searchable_models = self._cy_searchable_models()
        offset = (page - 1) * MODELS_PER_PAGE
        models = searchable_models[offset:offset + MODELS_PER_PAGE]
        has_more = offset + MODELS_PER_PAGE < len(searchable_models)

        data = []
        if not query:
            return data, False

        for model in models:
            rows = self._cy_search_records(model, query, company_ids)
            if not rows:
                continue
            group = [{
                "title": model["label"],
                "name": None,
                "id": None,
                "isChild": False,
                "isParent": True,
                "model": model["model"],
            }]
            for row in rows:
                group.append({
                    "title": None,
                    "name": row["name"],
                    "id": row["id"],
                    "isChild": True,
                    "isParent": False,
                    "model": model["model"],
                    "isJson": model["translated"],
                })
            data.append(group)
        return data, has_more

    def _cy_allowed_company_ids(self, company_ids):
        allowed = set(request.env.companies.ids)
        if not allowed:
            allowed = {request.env.company.id}
        selected = []
        if isinstance(company_ids, (list, tuple)):
            for value in company_ids:
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    continue
                if value in allowed and value not in selected:
                    selected.append(value)
        return selected or sorted(allowed)

    def _cy_searchable_models(self):
        result = []
        records = request.env["ir.model"].sudo().search(
            [("master_search", "=", True)], order="id"
        )
        for rec in records:
            orm_model = request.env.get(rec.model)
            if orm_model is None or not orm_model._auto or orm_model._abstract:
                continue
            table = orm_model._table
            if not table or not TABLE_NAME_RE.match(table):
                continue
            name_field = orm_model._fields.get("name")
            if not name_field or not name_field.store:
                continue
            translated = bool(name_field.translate)
            if not translated and name_field.type not in TEXT_FIELD_TYPES:
                continue
            try:
                if not orm_model.has_access("read"):
                    continue
            except Exception:
                _logger.debug(
                    "Master search: cannot check access on %s", rec.model,
                    exc_info=True,
                )
                continue
            company_field = orm_model._fields.get("company_id")
            result.append({
                "model": rec.model,
                "label": rec.name,
                "table": table,
                "translated": translated,
                "has_company": bool(company_field and company_field.store),
            })
        return result

    def _cy_search_records(self, model, query, company_ids):
        pattern = "%" + query + "%"
        if model["translated"]:
            name_clause = (
                "EXISTS (SELECT 1 FROM jsonb_each_text(name) AS tr(lang, value) "
                "WHERE tr.value ILIKE %s)"
            )
        else:
            name_clause = "name ILIKE %s"
        params = [pattern]
        if model["has_company"] and company_ids:
            if len(company_ids) == 1:
                name_clause += " AND (company_id = %s OR company_id IS NULL)"
                params.append(company_ids[0])
            else:
                name_clause += " AND (company_id = ANY(%s) OR company_id IS NULL)"
                params.append(company_ids)
        sql = (
            "SELECT id, name FROM %s WHERE %s ORDER BY id LIMIT %s"
            % (model["table"], name_clause, RECORDS_PER_MODEL)
        )
        try:
            with request.env.cr.savepoint(flush=False):
                request.env.cr.execute(sql, params)
                return request.env.cr.dictfetchall()
        except psycopg2.Error:
            _logger.debug(
                "Master search: SQL fell back to ORM for %s", model["model"],
                exc_info=True,
            )
        try:
            domain = [("name", "ilike", query)]
            if model["has_company"] and company_ids:
                domain = [
                    "|",
                    ("company_id", "in", company_ids),
                    ("company_id", "=", False),
                ] + domain
            records = request.env[model["model"]].search(
                domain, limit=RECORDS_PER_MODEL, order="id"
            )
            return [{"id": record.id, "name": record.name} for record in records]
        except Exception:
            _logger.debug(
                "Master search: ORM fallback failed for %s", model["model"],
                exc_info=True,
            )
            return []

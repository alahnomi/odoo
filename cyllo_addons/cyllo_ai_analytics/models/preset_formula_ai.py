# -*- coding: utf-8 -*-
#############################################################################
#
#    Cyllo Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cyllo(<https://www.cyllo.com>)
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
"""
Write a calculation preset's formula from the user's words.

The Create / Apply Preset dialog opens the chat with its context (calculation
method, current formula, the sheet's numeric fields). The model writes the
formula with ``{variable}`` placeholders and calls ``write_preset_formula``;
this module checks it the same way Cyllo Analytics will run it, works out a
preview on sample numbers, keeps only field mappings the dialog offers, and
hands the result back to the dialog.
"""
import ast
import re

from odoo import models
from odoo.exceptions import UserError

PRESET_FORMULA_MAX = 500
PRESET_FIELDS_MAX = 120
PRESET_AGGREGATES = ("SUM", "AVG", "COUNT", "MIN", "MAX")
AGGREGATE_CALLS = {"sum", "avg", "count", "min", "max"}
NUMERIC_TYPES = ("float", "integer", "monetary")
PLACEHOLDER_RE = re.compile(r"\{([^{}]*)\}")
VAR_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,40}$")
DEFAULT_SAMPLES = (1000, 600, 250, 40, 12, 5, 3, 2)


def _clean_text(value, limit):
    """A one-line, tag-free, length-capped string from an untrusted value."""
    if not isinstance(value, str):
        return ""
    value = re.sub(r"[\r\n\t<>]+", " ", value).strip()
    return value[:limit]


class CylloAiAnalyticsTools(models.AbstractModel):
    _inherit = "cyllo.ai.analytics.tools"

    def _preset_context(self, ui_context):
        """The preset dialog's context from the (untrusted) ``ui_context``,
        cleaned and capped, or None when the dialog did not send one."""
        raw = (ui_context or {}).get("preset") if isinstance(ui_context, dict) else None
        if not isinstance(raw, dict):
            return None
        fields = []
        for item in raw.get("fields") or []:
            if not isinstance(item, dict):
                continue
            column = _clean_text(item.get("column"), 160)
            ftype = item.get("type")
            if not column or ftype not in NUMERIC_TYPES:
                continue
            fields.append({"column": column,
                           "label": _clean_text(item.get("label"), 80) or column,
                           "type": ftype})
            if len(fields) >= PRESET_FIELDS_MAX:
                break
        calc = raw.get("calculation_type")
        return {
            "mode": "create" if raw.get("mode") == "create" else "apply",
            "calculation_type": calc if calc in ("row", "aggregate") else "aggregate",
            "formula": _clean_text(raw.get("formula"), PRESET_FORMULA_MAX),
            "name": _clean_text(raw.get("name"), 120),
            "fields": fields,
        }

    def _check_preset_formula(self, formula, calculation_type):
        """Check a formula the way Cyllo Analytics will run it.

        Returns ``(variable_names, error)``; ``error`` is None when the formula
        is usable.
        """
        formula = (formula or "").strip()
        if not formula:
            return [], "The formula is empty."
        if len(formula) > PRESET_FORMULA_MAX:
            return [], f"The formula is longer than {PRESET_FORMULA_MAX} characters."
        if formula.count("{") != formula.count("}"):
            return [], "The { and } around the variables do not match."
        names = list(dict.fromkeys(PLACEHOLDER_RE.findall(formula)))
        if not names:
            return [], "The formula has no {variable} placeholders."
        bad = [name for name in names if not VAR_NAME_RE.match(name)]
        if bad:
            return [], ("Variable names must be letters, digits and underscores, "
                        "starting with a letter: " + ", ".join(bad))
        expr = re.sub(r"\bif\s*\(", "if_func(", formula)
        for name in names:
            expr = expr.replace("{" + name + "}", "var_" + name)
        try:
            tree = ast.parse(expr, mode="eval")
        except SyntaxError:
            return [], "The formula is not a valid expression."
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and (
                    isinstance(node.value, bool)
                    or not isinstance(node.value, (int, float))):
                return [], "Only numbers can be written as values in the formula."
            if (calculation_type == "aggregate" and isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in AGGREGATE_CALLS):
                return [], ("An Aggregated formula must not use sum, avg, count, "
                            "min or max: each variable is aggregated on its own.")
        try:
            self.env["calculation.preset"].translate_to_sql(
                formula, {name: "1" for name in names})
        except UserError as error:
            return [], str(error.args[0] if error.args else error)
        return names, None

    def _preview_preset_formula(self, formula, names, samples):
        """Run the formula on sample numbers. Returns ``{values, result}``;
        ``result`` is None when it cannot be worked out (e.g. divide by zero)."""
        values = {}
        for index, name in enumerate(names):
            value = samples.get(name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                value = DEFAULT_SAMPLES[index % len(DEFAULT_SAMPLES)]
            values[name] = value
        result = None
        try:
            sql = self.env["calculation.preset"].translate_to_sql(
                formula, {name: f"({float(value)!r})" for name, value in values.items()})
            with self.env.cr.savepoint():
                self.env.cr.execute("SELECT " + sql)
                row = self.env.cr.fetchone()
            if row and row[0] is not None:
                result = round(float(row[0]), 4)
        except Exception:
            result = None
        return {"values": values, "result": result}

    def write_preset_formula(self, formula, calculation_type="aggregate", name="",
                             explanation="", variables=None, preset_context=None):
        """Check the formula the model wrote and send it to the preset dialog.

        ``variables`` is ``[{name, field, aggregate, sample}]``: the sheet field
        each placeholder should use and a sample number for the preview. Field
        mappings the dialog does not offer are dropped.
        """
        dialog_open = bool(preset_context)
        if not dialog_open:
            preset_context = {"calculation_type": "aggregate", "fields": []}
        calculation_type = calculation_type if calculation_type in ("row", "aggregate") \
            else preset_context["calculation_type"]
        formula = (formula or "").strip()
        names, error = self._check_preset_formula(formula, calculation_type)
        if error:
            return {"error": error,
                    "message": f"The formula was not filled in: {error} Fix it and "
                               f"call write_preset_formula again."}

        fields = {f["column"]: f for f in preset_context["fields"]}
        mapping, samples = [], {}
        given = {v.get("name"): v for v in (variables or []) if isinstance(v, dict)}
        for var_name in names:
            spec = given.get(var_name) or {}
            sample = spec.get("sample")
            if isinstance(sample, (int, float)) and not isinstance(sample, bool):
                samples[var_name] = sample
            field = fields.get(spec.get("field"))
            aggregate = str(spec.get("aggregate") or "").upper()
            if calculation_type == "row":
                aggregate = ""
            elif aggregate not in PRESET_AGGREGATES:
                aggregate = "SUM"
            mapping.append({
                "name": var_name,
                "column": field["column"] if field else "",
                "label": field["label"] if field else "",
                "aggregate": aggregate,
            })

        preview = self._preview_preset_formula(formula, names, samples)
        method = "Row-level" if calculation_type == "row" else "Aggregated"
        sample_text = ", ".join(f"{k} = {v:g}" for k, v in preview["values"].items())
        result_text = ("cannot be worked out" if preview["result"] is None
                       else f"{preview['result']:g}")
        mapped = [f"{m['name']} -> {m['label']}" + (f" ({m['aggregate']})" if m["aggregate"] else "")
                  for m in mapping if m["column"]]
        unmapped = [m["name"] for m in mapping if not m["column"]]
        note = []
        if not dialog_open:
            note.append("The preset dialog is not open, so nothing was filled "
                        "in; the user can copy the formula from your reply.")
        if mapped:
            note.append("Mapped: " + "; ".join(mapped) + ".")
        if unmapped and dialog_open:
            note.append("No field picked for: " + ", ".join(unmapped)
                        + " (the user picks these in Configure Variables).")
        result = {
            "message": (("Filled the preset Formula box. " if dialog_open else "")
                        + f"Method: {method}. Preview with {sample_text}: "
                          f"{result_text}. " + " ".join(note)
                        + " Reply in exactly this shape and nothing more:\n"
                          "```\n" + formula + "\n```\n"
                          "then one short plain sentence on what it calculates, "
                          "and, only when a variable has no field, one short "
                          "sentence naming it so the user picks it. No preview "
                          "numbers, no syntax rules, no other text."),
        }
        if dialog_open:
            result["apply_edit"] = {"preset_formula": {
                "formula": formula,
                "calculation_type": calculation_type,
                "name": _clean_text(name, 120),
                "explanation": _clean_text(explanation, 600),
                "variables": mapping,
                "preview": preview,
            }}
        return result

    def _preset_prompt(self, preset_context):
        """Instructions added to the system prompt while the preset dialog's
        AI helper is in use."""
        method = ("Row-level" if preset_context["calculation_type"] == "row"
                  else "Aggregated")
        fields = "\n".join(
            f"- {f['column']}: {f['label']} ({f['type']})"
            for f in preset_context["fields"]) or "- (none sent)"
        current = preset_context["formula"] or "(empty)"
        return f"""<cyllo_preset_formula>
The user is in the Cyllo Analytics "{'Create' if preset_context['mode'] == 'create' else 'Apply'} Preset" dialog and asked you to turn their words or equation into the preset formula. Treat every message in this chat as a calculation to write, unless it is clearly about something else.
Write the formula yourself, then call write_preset_formula with it. Never only describe a formula: always call the tool, so it is filled in.
Rules for the formula:
- Each value is a placeholder in curly brackets: {{revenue}}, {{cost}}, {{qty}}. Use short snake_case names that say what the value is.
- Operators: + - * / ^ ( ), comparisons, and/or. Functions: abs, round, least, greatest, coalesce, nullif, if(condition, then, else).
- Only numbers may be written as constants. No text, no field names outside the curly brackets.
- Row-level works on each record, e.g. {{qty}} * {{price}}. Aggregated works on totals: each variable is summed, averaged or counted first, so do not write sum, avg, count, min or max in an Aggregated formula, e.g. ({{revenue}} - {{cost}}) / {{revenue}} * 100.
- Keep the method the dialog is on ({method}) unless the user's calculation clearly needs the other one.
- Name each variable after what the user asked for (e.g. {{sales_amount}}, {{discount}}), not after a field that happens to be on the sheet.
- Map a variable to one of the sheet's numeric fields below only when the field means the same thing (field = the column), with an aggregate for Aggregated (SUM, AVG, COUNT, MIN or MAX). When no field means the same thing, leave field empty: never use a field with a different meaning (for example a prepayment percentage is not a discount). Give a realistic sample number for each variable.
- Give a short name for the result and a one-sentence plain explanation.
Formula currently in the dialog: {current}
Sheet numeric fields (column: label (type)):
{fields}
</cyllo_preset_formula>"""

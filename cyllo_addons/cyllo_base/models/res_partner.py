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
from odoo import api, models
# Odoo's table of timezone aliases that Ubuntu 24.04+ no longer ships in its
# tzdata (e.g. ``Asia/Calcutta`` -> ``Asia/Kolkata``).
from odoo._monkeypatches.zoneinfo import _tz_mapping


def normalize_tz_vals(vals):
    """Replace a legacy ``tz`` in ``vals`` by its canonical name.

    ``vals`` is modified in place on purpose: modules loaded after this one
    (e.g. HR) wrap ``write`` and reuse the very same dict once the inner write
    is done (HR copies ``vals['tz']`` to the employees and compares it with the
    stored value). Handing them a normalized dict keeps both sides equal.
    """
    tz = vals.get("tz")
    if tz in _tz_mapping:
        vals["tz"] = _tz_mapping[tz]
    return vals


class ResPartner(models.Model):
    """Never store a legacy timezone alias.

    Browsers may still report ``Asia/Calcutta``; the first login copies that
    value into ``user.tz`` (``res.users`` inherits ``tz`` from its partner).
    ``pytz`` accepts it, but the OS tzdata of recent Ubuntu releases does not
    contain it, so it breaks as soon as something resolves it from the OS.
    Replacing it by the canonical name on write keeps the data portable
    without installing ``tzdata-legacy``.
    """

    _inherit = "res.partner"

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([normalize_tz_vals(vals) for vals in vals_list])

    def write(self, vals):
        return super().write(normalize_tz_vals(vals))

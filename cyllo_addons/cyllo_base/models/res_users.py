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
from odoo import api, fields, models

from .res_partner import normalize_tz_vals


class ResUsers(models.Model):
    _inherit = "res.users"

    odoobot_state = fields.Selection(
        selection=[
            ("not_initialized", "Not initialized"),
            ("onboarding_emoji", "Onboarding emoji"),
            ("onboarding_attachement", "Onboarding attachment"),
            ("onboarding_command", "Onboarding command"),
            ("onboarding_ping", "Onboarding ping"),
            ("onboarding_canned", "Onboarding canned"),
            ("idle", "Idle"),
            ("disabled", "Disabled"),
        ],
        string="CylloBot Status",
        readonly=True,
        required=False,
    )

    # ``tz`` lives on the partner, but the user record caches the value it was
    # given: normalize here too so a legacy alias is never readable from it.
    @api.model_create_multi
    def create(self, vals_list):
        return super().create([normalize_tz_vals(vals) for vals in vals_list])

    def write(self, vals):
        return super().write(normalize_tz_vals(vals))

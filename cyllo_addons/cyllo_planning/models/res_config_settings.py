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
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    """Class to inherit res config setting and add Field Service module toggle."""
    _inherit = 'res.config.settings'

    module_cyllo_field_service = fields.Boolean(
        string="Field Service",
        help="Install Field Service to enable service requests, customer scheduling, checklists, worksheets, and integrations inside Planning.",
    )

    def _install_modules(self, modules):
        """Allow installing cyllo_field_service when triggered from Planning Settings."""
        if 'cyllo_field_service' in modules.mapped('name'):
            modules = modules.with_context(allow_cyllo_field_service_install=True)
        return super()._install_modules(modules)

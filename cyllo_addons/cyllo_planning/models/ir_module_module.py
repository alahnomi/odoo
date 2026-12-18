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
from odoo import _, models
from odoo.exceptions import UserError


class IrModuleModule(models.Model):
    """Prevent standalone installation of cyllo_field_service outside Planning Settings."""

    _inherit = 'ir.module.module'

    def button_immediate_install(self):
        """Block direct UI install of cyllo_field_service unless triggered from Planning Settings."""
        if (
            'cyllo_field_service' in self.mapped('name')
            and not self.env.context.get('allow_cyllo_field_service_install')
        ):
            raise UserError(_(
                "Field Service cannot be installed as a standalone module. "
                "Enable it from Planning → Configuration → Settings instead."
            ))
        return super().button_immediate_install()

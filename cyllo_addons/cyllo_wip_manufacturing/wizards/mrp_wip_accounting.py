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
from odoo import api, models


class MrpAccountWipAccounting(models.TransientModel):
    """Propose the WIP journal chosen in the settings."""
    _inherit = 'mrp.account.wip.accounting'

    @api.model
    def default_get(self, fields_list):
        """Use the company WIP journal as the default journal.

        Args:
            fields_list (list): Names of the fields to initialise.

        Returns:
            dict: Default values of the wizard.
        """
        res = super().default_get(fields_list)
        journal = self.env.company.wip_journal_id
        if 'journal_id' in fields_list and journal:
            res['journal_id'] = journal.id
        return res

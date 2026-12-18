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

class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    project_task_product_id = fields.Many2one(
        'project.task', 
        string='Task', 
        help="Task from which this product was added."
    )

    def _consider_in_catalog(self, parent_record, **kwargs):
        """In a task's catalog, only that task's product lines count.

        A task's catalog covers all of the task's product lines whatever their
        section, as before: Odoo 20 limits the catalog to the current section,
        so only the base product checks are applied in task mode.
        """
        task_id = parent_record._get_catalog_task_id(**kwargs)
        if task_id:
            return bool(
                not self.display_type
                and self.product_id
                and self.product_id.type != 'combo'
                and self.project_task_product_id.id == task_id)
        return super()._consider_in_catalog(parent_record, **kwargs)

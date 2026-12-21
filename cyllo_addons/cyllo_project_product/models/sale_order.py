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

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    task_id = fields.Many2one(
        'project.task',
        string="Source Task",
        copy=False,
    )
    is_task_extra_quotation = fields.Boolean(
        string="Task Extra Quotation",
        copy=False,
        help="Technical field to identify quotations created from the task New Quotation button.",
    )

    def _get_catalog_task_id(self, **kwargs):
        """Return the id of the task whose products the catalog is showing.

        The task comes from the catalog call (``project_task_id``) or from the
        context set by the task's "products" button.
        """
        return (kwargs.get('project_task_id')
                or self.env.context.get('default_project_task_product_id'))

    def _catalog_prepare_new_line_vals(self, child_field, product, quantity, uom, **kwargs):
        """Link the lines added from a task's catalog to that task."""
        vals = super()._catalog_prepare_new_line_vals(
            child_field, product, quantity, uom, **kwargs)
        task_id = self._get_catalog_task_id(**kwargs)
        if task_id and child_field == 'order_line':
            vals['project_task_product_id'] = task_id
        return vals

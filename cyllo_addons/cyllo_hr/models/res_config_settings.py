# -*- coding: utf-8 -*-
from odoo import fields, models

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    module_cyllo_payroll_management = fields.Boolean(string="Install Payroll & Enable HR Dashboard")

    

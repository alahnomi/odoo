# -*- coding: utf-8 -*-
from odoo import models, fields, api

class CylloStudioApprovalRule(models.Model):
    _name = 'cyllo.studio.approval.rule'
    _description = 'Studio Object Button Approval Rule'

    model_id = fields.Many2one('ir.model', string='Model', required=True, ondelete='cascade')
    method = fields.Char(string='Method', required=True)
    approver_group_ids = fields.Many2many('res.groups', string='Approver Groups')
    approver_user_ids = fields.Many2many('res.users', string='Approver Users')
    domain = fields.Char(string='Domain', default='[]')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    # Odoo 19 dropped support for the _sql_constraints list: the registry only
    # logs "Model attribute '_sql_constraints' is no longer supported" and the
    # constraint is never created, so this uniqueness rule was silently not
    # enforced.  models.Constraint is the 19 replacement.
    _model_method_active_uniq = models.Constraint(
        'unique(model_id, method, active)',
        'An active approval rule already exists for this method on this model.',
    )

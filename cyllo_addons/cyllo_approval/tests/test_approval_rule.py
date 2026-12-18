# -*- coding: utf-8 -*-
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestApprovalRule(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ApprovalRule = cls.env['approval.rule']
        cls.ApprovalStateValue = cls.env['approval.state.value']
        cls.ResPartner = cls.env['res.partner']
        cls.IrModel = cls.env['ir.model']

    def test_01_create_rule_requires_model(self):
        with self.assertRaises(ValidationError):
            self.ApprovalRule.create({
                'name': 'Invalid Rule',
                'company_id': self.env.company.id,
                'rule_type': 'button',
            })

    def test_02_onchange_state_field_clears_targets(self):
        type_field = self.env.ref('base.field_res_partner__type')
        rule = self.ApprovalRule.new({
            'name': 'State Rule',
            'company_id': self.env.company.id,
            'rule_type': 'state',
        })
        rule.state_to_selection_id = self.env['ir.model.fields.selection'].search([
            ('field_id', '=', type_field.id),
        ], limit=1)
        self.assertTrue(rule.state_to_selection_id)
        rule.state_to_m2o_value_id = self.ApprovalStateValue.create({
            'res_model': 'res.partner',
            'res_id': self.ResPartner.create({'name': 'Demo Partner'}).id,
            'name': 'Demo Partner',
        })

        rule.state_field_id = type_field
        rule._onchange_state_field_id()

        self.assertFalse(rule.state_to_selection_id)
        self.assertFalse(rule.state_to_m2o_value_id)

    def test_03_compute_state_values_m2o_creates_helper_rows(self):
        model = self.IrModel.search([('model', '=', 'res.partner')], limit=1)
        self.assertTrue(model)

        state_field = self.env.ref('base.field_res_partner__parent_id')
        rule = self.ApprovalRule.new({
            'name': 'Partner Stage Rule',
            'model_id': model.id,
            'company_id': self.env.company.id,
            'rule_type': 'state',
            'state_field_id': state_field.id,
        })

        rule._compute_state_values_m2o()
        self.assertTrue(rule.state_values_m2o_ids)

    def test_04_approval_state_value_display_name(self):
        partner = self.ResPartner.create({'name': 'Helper Partner'})
        value = self.ApprovalStateValue.create({
            'res_model': 'res.partner',
            'res_id': partner.id,
            'name': 'Helper Partner',
        })

        self.assertEqual(value.display_name, 'Helper Partner')

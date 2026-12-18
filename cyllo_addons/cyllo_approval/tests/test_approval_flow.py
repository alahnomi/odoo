from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase


class TestApprovalFlow(TransactionCase):
    """Approvals are model-agnostic: they must work on models without chatter."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group_user = cls.env.ref('cyllo_approval.group_approval_user')
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        cls.approver = Users.create({
            'name': 'Approver', 'login': 'approver_test',
            'group_ids': [(6, 0, [cls.group_user.id])],
        })
        cls.new_approver = Users.create({
            'name': 'New Approver', 'login': 'new_approver_test',
            'group_ids': [(6, 0, [cls.group_user.id])],
        })
        # res.partner.industry has no mail.thread: the document cannot take a chatter message.
        cls.model = cls.env['ir.model']._get('res.partner.industry')
        cls.rule = cls.env['approval.rule'].create({
            'name': 'Title rule',
            'model_id': cls.model.id,
            'rule_type': 'server',
            'user_id': cls.approver.id,
        })
        cls.title = cls.env['res.partner.industry'].create({'name': 'Test Industry'})

    def _request(self):
        return self.env['approval.request.wizard'].create({
            'rule_id': self.rule.id,
            'res_model': 'res.partner.industry',
            'res_id': self.title.id,
        })

    def test_01_request_sets_current_approver(self):
        self._request().action_request_approval()
        title = self.env['res.partner.industry'].browse(self.title.id)
        self.assertEqual(title.x_approval_request_count, 1)
        self.assertEqual(title.x_current_approver_id, self.approver)
        self.assertEqual(len(title.x_approval_request_ids), 1)

    def test_02_duplicate_pending_request_is_refused(self):
        self._request().action_request_approval()
        with self.assertRaises(UserError):
            self._request().action_request_approval()

    def test_03_dynamic_approve_without_chatter(self):
        self._request().action_request_approval()
        title = self.title.with_user(self.approver)
        # previously: AttributeError, 'res.partner.industry' has no message_post
        title.action_dynamic_approve()
        request = self.env['approval.request'].search([('rule_id', '=', self.rule.id)])
        self.assertEqual(request.state, 'approved')
        self.assertFalse(self.title.x_approval_request_ids)

    def test_04_dynamic_reject_without_chatter(self):
        self._request().action_request_approval()
        self.title.with_user(self.approver).action_dynamic_reject()
        request = self.env['approval.request'].search([('rule_id', '=', self.rule.id)])
        self.assertEqual(request.state, 'rejected')

    def test_05_only_approver_may_act(self):
        self._request().action_request_approval()
        with self.assertRaises(ValidationError):
            self.title.with_user(self.new_approver).action_dynamic_approve()
        # no request at all -> clean error instead of IndexError
        self.title.x_approval_request_ids = False
        with self.assertRaises(ValidationError):
            self.title.with_user(self.approver).action_dynamic_approve()

    def test_06_transfer_by_the_approver(self):
        self._request().action_request_approval()
        request = self.env['approval.request'].search([('rule_id', '=', self.rule.id)])
        wizard = self.env['approval.transfer.wizard'].with_user(self.approver).create({
            'request_id': request.id,
            'current_user_id': self.approver.id,
            'user_id': self.new_approver.id,
            'note': 'Please take over',
        })
        # previously: AccessError, once transferred the old approver lost access
        wizard.action_transfer_approval()
        self.assertEqual(request.approver_id, self.new_approver)
        self.assertEqual(self.title.x_current_approver_id, self.new_approver)
        self.assertIn('Please take over', request.message_ids[0].body)

    def test_07_transfer_by_a_stranger_is_refused(self):
        self._request().action_request_approval()
        request = self.env['approval.request'].search([('rule_id', '=', self.rule.id)])
        wizard = self.env['approval.transfer.wizard'].with_user(self.new_approver).create({
            'request_id': request.id,
            'current_user_id': self.approver.id,   # spoofed
            'user_id': self.new_approver.id,
            'note': 'hijack',
        })
        with self.assertRaises(Exception):
            wizard.action_transfer_approval()
        self.assertEqual(request.approver_id, self.approver)

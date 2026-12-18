from unittest.mock import patch

from odoo.tests import HttpCase, tagged
from odoo.tools import config


@tagged('post_install', '-at_install')
class TestAuditHttp(HttpCase):
    """The audit hook only fires inside a real HTTP request: test it as one."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner_model = cls.env['ir.model']._get('res.partner')
        cls.rule = cls.env['audit.rule'].create({
            'name': 'HTTP Partner Rule',
            'model_id': cls.partner_model.id,
            'track_session': True,
        })

    def setUp(self):
        super().setUp()
        # the hook is deliberately dormant while modules are being installed/updated
        patcher = patch.dict(config.options, {'init': {}, 'update': {}})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.authenticate('admin', 'admin')

    def _call(self, model, method, args, kwargs=None):
        return self.make_jsonrpc_request(
            f'/web/dataset/call_kw/{model}/{method}',
            {'model': model, 'method': method, 'args': args, 'kwargs': kwargs or {}})

    def _logs(self, operation=None):
        domain = [('rule_id', '=', self.rule.id)]
        if operation:
            domain.append(('operation', '=', operation))
        return self.env['audit.log'].sudo().search(domain, order='id')

    def test_01_create_write_unlink_are_logged(self):
        partner_id = self._call('res.partner', 'create', [{'name': 'HTTP A', 'email': 'a@x.com'}])
        self.assertEqual(len(self._logs('create')), 1)
        self._call('res.partner', 'write', [[partner_id], {'name': 'HTTP B', 'email': 'b@x.com'}])
        write_log = self._logs('write')
        self.assertEqual(len(write_log), 1)
        changes = {line.field_name: (line.old_value, line.new_value) for line in write_log.line_ids}
        self.assertEqual(changes['name'], ('HTTP A', 'HTTP B'))
        self.assertEqual(changes['email'], ('a@x.com', 'b@x.com'))
        self.assertTrue(write_log.http_request_id)
        self._call('res.partner', 'unlink', [[partner_id]])
        self.assertEqual(len(self._logs('unlink')), 1)

    def test_02_binary_values_are_not_dumped(self):
        partner_id = self._call('res.partner', 'create', [{'name': 'HTTP Bin'}])
        png = ('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')
        self._call('res.partner', 'write', [[partner_id], {'image_1920': png}])
        line = self._logs('write').line_ids.filtered(lambda l: l.field_name == 'image_1920')
        self.assertEqual(line.new_value, '(binary data)')
        self.assertNotIn('Binary(', line.new_value)

    def test_03_password_change_is_audited_but_never_stored(self):
        user_model = self.env['ir.model']._get('res.users')
        user_rule = self.env['audit.rule'].create({'name': 'Users', 'model_id': user_model.id})
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Pw User', 'login': 'audit_pw_user', 'password': 'First-Passw0rd!'})
        self._call('res.users', 'write', [[user.id], {'password': 'Second-Passw0rd!'}])
        logs = self.env['audit.log'].sudo().search([('rule_id', '=', user_rule.id), ('operation', '=', 'write')])
        line = logs.line_ids.filtered(lambda l: l.field_name == 'password')
        self.assertTrue(line, "a password change must leave an audit trace")
        self.assertNotIn('Passw0rd', (line.old_value or '') + (line.new_value or ''))

    def test_04_session_registered_on_page_load_then_logout(self):
        sessions = self.env['audit.session'].sudo()
        before = sessions.search_count([])
        # requests that are not page loads must not create sessions
        self.url_open('/web/image/res.partner/1/avatar_128')
        self.assertEqual(sessions.search_count([]), before)
        self.url_open('/odoo', headers={'Accept': 'text/html'})
        self.assertEqual(sessions.search_count([]), before + 1)
        # a second page load reuses the same session
        self.url_open('/odoo', headers={'Accept': 'text/html'})
        self.assertEqual(sessions.search_count([]), before + 1)
        session = sessions.search([], order='id desc', limit=1)
        self.assertFalse(session.logout_time)
        self._call('res.users', 'search_count', [[]])  # keep the rpc client busy
        self.make_jsonrpc_request('/web/session/destroy', {})
        self.assertTrue(session.logout_time)

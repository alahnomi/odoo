# -*- coding: utf-8 -*-
from lxml import etree

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCyllloCalendarViews(TransactionCase):
    """The 'Cyllo meeting' button replaces the core one in both forms."""

    def _buttons(self, view_xmlid):
        view = self.env.ref(view_xmlid)
        arch = self.env['calendar.event'].get_view(view.id)['arch']
        return etree.fromstring(arch).xpath(
            "//button[@name='set_discuss_videocall_location']")

    def test_main_form_button(self):
        buttons = self._buttons('calendar.view_calendar_event_form')
        self.assertEqual(len(buttons), 1)
        button = buttons[0]
        self.assertIn('dcab meeting', ''.join(button.itertext()))
        self.assertIn('user_can_edit', button.get('invisible'))
        self.assertIn('text-nowrap', button.get('class'))

    def test_quick_create_button(self):
        buttons = self._buttons('calendar.view_calendar_event_form_quick_create')
        self.assertEqual(len(buttons), 1)
        self.assertIn('dcab meeting', ''.join(buttons[0].itertext()))
        self.assertIn('text-nowrap', buttons[0].get('class'))

    def test_set_videocall_location(self):
        event = self.env['calendar.event'].create({
            'name': 'Cyllo meeting', 'start': '2030-01-01 10:00:00',
            'stop': '2030-01-01 11:00:00'})
        self.assertTrue(event.set_discuss_videocall_location())

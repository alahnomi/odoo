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
"""When the assistant answers without having found any data, it is asked to
check again. The discarded first draft must be taken back out of the stream,
or the user sees the same answer twice."""
from odoo.tests.common import TransactionCase


class FakeLLM:
    """Replays scripted steps: ``(text, tool_calls)`` per model call."""

    def __init__(self, steps):
        self.steps = iter(steps)

    def is_configured(self):
        return True

    def stream(self, messages, tools):
        text, tool_calls = next(self.steps)
        if text:
            yield ('delta', text)
        yield ('final', {'content': text, 'tool_calls': tool_calls})


class TestStreamRetry(TransactionCase):

    def _run(self, steps):
        orchestrator = self.env['chatbot.agent']._orchestrator({})
        orchestrator.llm = FakeLLM(steps)
        return list(orchestrator.run_stream('who is overdue?', 'sess-retry'))

    @staticmethod
    def _visible_text(events):
        """What the chat shows: deltas, minus anything retracted afterwards."""
        shown = ''
        for event in events:
            if event['type'] == 'delta':
                shown += event['text']
            elif event['type'] == 'retract' and shown.endswith(event['text']):
                shown = shown[:-len(event['text'])]
        return shown

    def test_discarded_first_draft_is_retracted(self):
        empty_search = {'id': 'c1', 'name': 'count_records',
                        'arguments': {'model': 'res.partner', 'domain': [['id', '<', 0]]}}
        events = self._run([
            ('', [empty_search]),                       # looks, finds nothing
            ('No customer matches.', []),               # first draft: no data -> retry
            ('Checked again: no customer matches.', []),  # the real answer
        ])
        self.assertIn('retract', [e['type'] for e in events])
        shown = self._visible_text(events)
        self.assertEqual(shown, 'Checked again: no customer matches.')
        self.assertEqual(events[-1]['type'], 'done')
        self.assertEqual(events[-1]['last_message'], 'Checked again: no customer matches.')

    def test_a_normal_answer_is_left_alone(self):
        events = self._run([('All good.', [])])
        self.assertNotIn('retract', [e['type'] for e in events])
        self.assertEqual(self._visible_text(events), 'All good.')

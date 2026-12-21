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
"""Gemini rejects the whole request (HTTP 400 "Unknown name ...") when a tool
schema holds a JSON-schema keyword it does not know, e.g. write_records'
``additionalProperties``. Schemas are cleaned before they are sent."""
import copy
import json
from unittest.mock import patch

from odoo.tests.common import TransactionCase

from odoo.addons.cyllo_ai.core.llm_client import LLMClient
from odoo.addons.cyllo_ai.core.profiles import DEFAULT_PROFILE
from odoo.addons.cyllo_ai.core.session import Message


def keywords(node, found=None):
    """Every schema keyword used anywhere in ``node`` (property names excluded)."""
    found = set() if found is None else found
    if isinstance(node, dict):
        for key, value in node.items():
            found.add(key)
            if key == 'properties':
                for sub in value.values():
                    keywords(sub, found)
            elif key in ('items', 'anyOf'):
                keywords(value, found)
    elif isinstance(node, list):
        for item in node:
            keywords(item, found)
    return found


class TestGeminiSchema(TransactionCase):

    def _tools(self):
        return [cls() for cls in self.env['chatbot.agent']._ai_tool_classes(DEFAULT_PROFILE)]

    def test_every_tool_schema_only_uses_keywords_gemini_accepts(self):
        for tool in self._tools():
            cleaned = LLMClient._gemini_schema(tool.input_schema)
            unknown = keywords(cleaned) - LLMClient._GEMINI_SCHEMA_KEYS
            self.assertFalse(unknown, f'{tool.name}: {unknown}')

    def test_additional_properties_is_dropped_but_the_field_stays(self):
        write = next(t for t in self._tools() if t.name == 'write_records')
        self.assertIn('additionalProperties', write.input_schema['properties']['values'])
        cleaned = LLMClient._gemini_schema(write.input_schema)
        values = cleaned['properties']['values']
        self.assertNotIn('additionalProperties', values)
        self.assertEqual(values['type'], 'object')
        self.assertTrue(values['description'])
        self.assertEqual(cleaned['required'], ['model', 'action'])
        self.assertEqual(cleaned['properties']['action']['enum'],
                         ['create', 'read', 'update', 'delete', 'button'])

    def test_a_property_named_like_a_dropped_keyword_is_kept(self):
        schema = {'type': 'object', 'properties': {
            'title': {'type': 'string'}, 'additionalProperties': {'type': 'string'}}}
        cleaned = LLMClient._gemini_schema(schema)
        self.assertEqual(set(cleaned['properties']), {'title', 'additionalProperties'})

    def test_the_shared_tool_schema_is_not_modified(self):
        write = next(t for t in self._tools() if t.name == 'write_records')
        before = copy.deepcopy(write.input_schema)
        LLMClient._gemini_schema(write.input_schema)
        self.assertEqual(write.input_schema, before)

    def test_empty_schema_stays_empty(self):
        self.assertEqual(LLMClient._gemini_schema(None), None)
        self.assertEqual(LLMClient._gemini_schema({}), {})

    def test_the_request_sent_to_gemini_has_no_unknown_keywords(self):
        sent = {}

        def fake_post(client, model_name, api_key, payload, timeout):
            sent['payload'] = payload
            return {'candidates': [{'content': {'parts': [{'text': 'ok'}]}}], 'usageMetadata': {}}

        client = LLMClient(self.env)
        with patch.object(LLMClient, '_post_gemini', fake_post):
            client._tools_gemini([Message(role='user', content='hi')], self._tools(),
                                 'gemini-test', 'key', 30)
        declarations = sent['payload']['tools'][0]['function_declarations']
        self.assertEqual(len(declarations), len(self._tools()))
        self.assertNotIn('additionalProperties', json.dumps(declarations))
        write = next(d for d in declarations if d['name'] == 'write_records')
        self.assertEqual(write['parameters']['properties']['values']['type'], 'object')

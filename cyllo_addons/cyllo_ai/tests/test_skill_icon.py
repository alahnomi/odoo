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
"""Skill icons are Remix Icon names; a missing or invalid one gets a default."""
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.cyllo_ai.models.cyllo_ai_skill import DEFAULT_SKILL_ICON, normalize_skill_icon


@tagged('post_install', '-at_install', 'cyllo_ai_skill_icon')
class TestSkillIcon(TransactionCase):

    def test_names_are_completed(self):
        self.assertEqual(normalize_skill_icon('ri-bank-line'), 'ri-bank-line')
        self.assertEqual(normalize_skill_icon('bank-line'), 'ri-bank-line')
        self.assertEqual(normalize_skill_icon(' Bank '), 'ri-bank-line')
        self.assertEqual(normalize_skill_icon('ri-add-large-line'), 'ri-add-large-line')
        self.assertEqual(normalize_skill_icon('ri-bank-fill'), 'ri-bank-fill')
        self.assertEqual(normalize_skill_icon('translate-2'), 'ri-translate-2')

    def test_missing_or_invalid_gets_a_default(self):
        self.assertEqual(normalize_skill_icon(''), DEFAULT_SKILL_ICON)
        self.assertEqual(normalize_skill_icon(False), DEFAULT_SKILL_ICON)
        self.assertEqual(normalize_skill_icon('💰'), DEFAULT_SKILL_ICON)
        self.assertEqual(normalize_skill_icon('a b; <x>'), DEFAULT_SKILL_ICON)
        self.assertEqual(normalize_skill_icon('', 'Inventory Reorder'), 'ri-box-3-line')

    def test_skill_without_icon_is_given_one(self):
        skill = self.env['cyllo.ai.skill'].create({'name': 'Collections helper', 'instructions': 'x'})
        self.assertEqual(skill.icon, 'ri-money-dollar-circle-line')
        plain = self.env['cyllo.ai.skill'].create({'name': 'Zzz', 'instructions': 'x', 'icon': False})
        self.assertEqual(plain.icon, DEFAULT_SKILL_ICON)

    def test_typed_icon_is_normalised_on_write(self):
        skill = self.env['cyllo.ai.skill'].create({'name': 'Zzz', 'instructions': 'x'})
        skill.icon = 'bank'
        self.assertEqual(skill.icon, 'ri-bank-line')
        skill.icon = '⚡'
        self.assertEqual(skill.icon, DEFAULT_SKILL_ICON)

    def test_unknown_icon_name_gets_the_default(self):
        self.assertEqual(normalize_skill_icon('ri-not-a-real-icon-line'), DEFAULT_SKILL_ICON)
        self.assertEqual(normalize_skill_icon('qwerty'), DEFAULT_SKILL_ICON)
        self.assertEqual(normalize_skill_icon('qwerty', 'Inventory'), 'ri-box-3-line')
        skill = self.env['cyllo.ai.skill'].create({'name': 'Zzz', 'instructions': 'x', 'icon': 'ri-nonsense'})
        self.assertEqual(skill.icon, DEFAULT_SKILL_ICON)

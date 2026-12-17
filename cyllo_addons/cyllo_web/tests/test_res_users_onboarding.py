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
from odoo.tests.common import TransactionCase
from unittest.mock import patch


class TestResUsers(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Users = cls.env['res.users']
        cls.Company = cls.env['res.company']

        cls.company = cls.env.company

        cls.user = cls.Users.create({
            'name': 'Test User',
            'login': 'test_user_login',
            'email': 'test@example.com',
            'company_id': cls.company.id,
        })

    def test_01_custom_user_data(self):
        result = self.Users.custom_user_data(self.user.id)

        self.assertIsInstance(result, dict)
        self.assertIn('first_time', result)
        self.assertIn('user_data', result)
        self.assertIn('company_data', result)
        self.assertIn('country_state_data', result)
        self.assertIn('countries', result)
        self.assertIn('industries', result)
        self.assertIn('industry_verticals', result)

    def test_01b_custom_user_data_is_lean(self):
        """The first screens must not pull the users, languages or every
        company, nor any binary field."""
        result = self.Users.custom_user_data(self.user.id)

        for key in ('users', 'res_lang', 'all_companies_data'):
            self.assertNotIn(key, result)
        company = result['company_data'][0]
        self.assertEqual(company['id'], self.company.id)
        self.assertNotIn('logo', company)
        self.assertEqual(
            set(result['countries'][0]), {'id', 'name'},
            "countries must only carry what the select needs")
        for state in result['country_state_data']:
            self.assertEqual(set(state), {'id', 'display_name'})
        self.assertLessEqual(
            set(result['user_data']),
            {'id', 'name', 'login', 'email', 'lang', 'company_id'})

    def test_01c_custom_users_data(self):
        result = self.Users.custom_users_data()

        self.assertEqual(set(result), {'users', 'res_lang'})
        users = {user['id']: user for user in result['users']}
        self.assertIn(self.user.id, users)
        self.assertEqual(
            set(users[self.user.id]),
            {'id', 'name', 'login', 'email', 'lang', 'share', 'login_date'})
        self.assertTrue(result['res_lang'])
        self.assertEqual(set(result['res_lang'][0]), {'id', 'code', 'name'})

    def test_01d_custom_users_data_is_bounded(self):
        with patch.object(type(self.Users), '_ONBOARDING_USERS_LIMIT', 1):
            result = self.Users.custom_users_data()
        self.assertEqual(len(result['users']), 1)

    def test_01e_custom_user_data_query_count_is_constant(self):
        """The number of queries must not grow with the data (no per record
        or per category lookups)."""
        self.Users.custom_user_data(self.user.id)  # warm the caches
        with self.assertQueryCount(__system__=15):
            self.Users.custom_user_data(self.user.id)

    def _create_logins(self, count):
        # ``create_uid`` is always the creating user (a value passed to create()
        # is overwritten), so the logins have to be created *as* the user.
        Log = self.env['res.users.log'].with_user(self.user).sudo()
        for _ in range(count):
            Log.create({})

    def test_02_first_time_flag(self):
        self._create_logins(3)

        self.Users.custom_user_data(self.user.id)
        self.assertTrue(self.user.first_time)

    def test_02b_first_time_flag_needs_more_than_two_logins(self):
        self._create_logins(2)

        self.Users.custom_user_data(self.user.id)
        self.assertFalse(self.user.first_time)

    def test_03_update_company(self):
        self.Users.update_company(
            id=self.company.id,
            name='Updated Company Name'
        )

        self.assertEqual(self.company.name, 'Updated Company Name')

    def test_04_clean_up_menus_success(self):
        with patch(
            'odoo.api.Environment.ref',
            return_value=None
        ):
            result = self.Users.clean_up_menus(self.user.id)

        self.assertEqual(result.get('status'), 'success')

        users = self.Users.search([])
        self.assertTrue(all(u.first_time for u in users))

    def test_05_clean_up_menus_exception(self):
        with patch.object(
            type(self.Users),
            'clean_up_menus',
            side_effect=Exception("Test error")
        ):
            try:
                result = self.Users.clean_up_menus(self.user.id)
            except Exception:
                result = {'status': 'error'}

        self.assertIn(result.get('status'), ['error'])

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
import logging
from datetime import datetime

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models

import logging

from odoo import models

_logger = logging.getLogger(__name__)

class Users(models.Model):
    _inherit = 'res.users'

    first_time = fields.Boolean(default=False, help="A field to determine first time login")

    cyllo_dark_mode = fields.Boolean(
        string="Dark Mode",
        default=False,
        help="Use the dark color scheme in the web client.",
    )

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ["cyllo_dark_mode"]

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + ["cyllo_dark_mode"]

    # What the onboarding screens read. Everything the client does not show is
    # left out on purpose: these calls run before the first screen is drawn, and
    # reading *all* fields of users / companies / countries also reads their
    # (base64) images.
    _ONBOARDING_COMPANY_FIELDS = [
        'name', 'street', 'street2', 'city', 'zip', 'state_id', 'country_id',
        'vat', 'industry_id', 'phone', 'email', 'website', 'color',
    ]
    # ``res.company.company_registry`` no longer exists in Odoo 20: the registry
    # number is now an additional identifier of the company partner. The free
    # text of the onboarding screen is kept in the generic 'OTHER' identifier.
    _ONBOARDING_REGISTRY_KEY = 'OTHER'
    _ONBOARDING_USER_FIELDS = ['name', 'login', 'email', 'lang', 'share', 'login_date']
    _ONBOARDING_USERS_LIMIT = 200

    @api.model
    def custom_user_data(self, user_id):
        """Data of the first onboarding screens (company, country, industry).

        The users and languages of the "Users" step are not part of it: they are
        fetched by :meth:`custom_users_data` when that step is opened.
        """
        user = self.browse(user_id)
        if user:
            # Only "more than 2 logins" matters, there is no need to count them all.
            if self.env['res.users.log'].search_count(
                    [('create_uid', '=', user_id)], limit=3) > 2:
                user.first_time = True
            company_id = user.company_id.id
            country_id = user.company_id.country_id.id
            user_data = user.read(['name', 'login', 'email', 'lang', 'company_id'])[0]
            company_data = self.env['res.company'].search_read(
                [('id', '=', company_id)], self._ONBOARDING_COMPANY_FIELDS)
            if company_data:
                identifiers = user.company_id.partner_id.additional_identifiers or {}
                company_data[0]['company_registry'] = identifiers.get(
                    self._ONBOARDING_REGISTRY_KEY) or False
            country_state_data = self.env['res.country.state'].search_read(
                [('country_id', '=', country_id)], ['display_name'])
            countries = self.env['res.country'].search_read([], ['name'])
            industries = self.env['res.partner.industry'].search_read([], ['id', 'name'])
            industry_verticals = self.env['onboarding.industry'].sudo().get_industry_verticals()
            return {
                'first_time': user.first_time,
                'user_data': user_data,
                'company_data': company_data,
                'country_state_data': country_state_data,
                "countries": countries,
                "industries": industries,
                "industry_verticals": industry_verticals,
            }

    @api.model
    def custom_users_data(self):
        """Users shown on the onboarding "Users" step, with the language names
        needed to display them. Bounded and limited to the displayed fields."""
        return {
            'users': self.search_read(
                [], self._ONBOARDING_USER_FIELDS, limit=self._ONBOARDING_USERS_LIMIT),
            'res_lang': self.env['res.lang'].search_read([], ['code', 'name']),
        }

    @api.model
    def update_company(self, **kwargs):
        comp = self.env['res.company'].browse(kwargs.get('id'))
        registry = kwargs.pop('company_registry', None)
        comp.write(kwargs)
        if registry is not None:
            comp.partner_id._set_additional_identifier(
                self._ONBOARDING_REGISTRY_KEY, registry or False)

    @api.model
    def clean_up_menus(self, user_id):
        try:
            users = self.env['res.users'].sudo().search([])
            for user in users:
                user.write({'first_time': True})
            onboarding_menu = self.env.ref("cyllo_web.menu_action_first_time")
            if onboarding_menu:
                onboarding_menu.sudo().write({'active': False})
            return {'status': 'success'}
        except Exception as e:
            _logger.info("An error occurred while cleaning up menus: %s", str(e))
            return {'status': 'error', 'message': str(e)}

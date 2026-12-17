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
from datetime import timedelta

from lxml import etree

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import AccessDenied, AccessError, UserError, ValidationError
from odoo.tools.date_utils import all_timezones

_logger = logging.getLogger(__name__)

_TZ_MAPPING = {
    "Africa/Asmera": "Africa/Nairobi",
    "America/Argentina/ComodRivadavia": "America/Argentina/Catamarca",
    "America/Buenos_Aires": "America/Argentina/Buenos_Aires",
    "America/Cordoba": "America/Argentina/Cordoba",
    "America/Fort_Wayne": "America/Indiana/Indianapolis",
    "America/Indianapolis": "America/Indiana/Indianapolis",
    "America/Jujuy": "America/Argentina/Jujuy",
    "America/Knox_IN": "America/Indiana/Knox",
    "America/Louisville": "America/Kentucky/Louisville",
    "America/Mendoza": "America/Argentina/Mendoza",
    "America/Rosario": "America/Argentina/Cordoba",
    "Antarctica/South_Pole": "Pacific/Auckland",
    "Asia/Ashkhabad": "Asia/Ashgabat",
    "Asia/Calcutta": "Asia/Kolkata",
    "Asia/Chungking": "Asia/Shanghai",
    "Asia/Dacca": "Asia/Dhaka",
    "Asia/Katmandu": "Asia/Kathmandu",
    "Asia/Macao": "Asia/Macau",
    "Asia/Rangoon": "Asia/Yangon",
    "Asia/Saigon": "Asia/Ho_Chi_Minh",
    "Asia/Thimbu": "Asia/Thimphu",
    "Asia/Ujung_Pandang": "Asia/Makassar",
    "Asia/Ulan_Bator": "Asia/Ulaanbaatar",
    "Atlantic/Faeroe": "Atlantic/Faroe",
    "Australia/ACT": "Australia/Sydney",
    "Australia/LHI": "Australia/Lord_Howe",
    "Australia/North": "Australia/Darwin",
    "Australia/NSW": "Australia/Sydney",
    "Australia/Queensland": "Australia/Brisbane",
    "Australia/South": "Australia/Adelaide",
    "Australia/Tasmania": "Australia/Hobart",
    "Australia/Victoria": "Australia/Melbourne",
    "Australia/West": "Australia/Perth",
    "Brazil/Acre": "America/Rio_Branco",
    "Brazil/DeNoronha": "America/Noronha",
    "Brazil/East": "America/Sao_Paulo",
    "Brazil/West": "America/Manaus",
    "Canada/Atlantic": "America/Halifax",
    "Canada/Central": "America/Winnipeg",
    "Canada/Eastern": "America/Toronto",
    "Canada/Mountain": "America/Edmonton",
    "Canada/Newfoundland": "America/St_Johns",
    "Canada/Pacific": "America/Vancouver",
    "Canada/Saskatchewan": "America/Regina",
    "Canada/Yukon": "America/Whitehorse",
    "Chile/Continental": "America/Santiago",
    "Chile/EasterIsland": "Pacific/Easter",
    "Cuba": "America/Havana",
    "Egypt": "Africa/Cairo",
    "Eire": "Europe/Dublin",
    "Europe/Kiev": "Europe/Kyiv",
    "Europe/Uzhgorod": "Europe/Kyiv",
    "Europe/Zaporozhye": "Europe/Kyiv",
    "GB": "Europe/London",
    "GB-Eire": "Europe/London",
    "GMT+0": "Etc/GMT",
    "GMT-0": "Etc/GMT",
    "GMT0": "Etc/GMT",
    "Greenwich": "Etc/GMT",
    "Hongkong": "Asia/Hong_Kong",
    "Iceland": "Africa/Abidjan",
    "Iran": "Asia/Tehran",
    "Israel": "Asia/Jerusalem",
    "Jamaica": "America/Jamaica",
    "Japan": "Asia/Tokyo",
    "Kwajalein": "Pacific/Kwajalein",
    "Libya": "Africa/Tripoli",
    "Mexico/BajaNorte": "America/Tijuana",
    "Mexico/BajaSur": "America/Mazatlan",
    "Mexico/General": "America/Mexico_City",
    "Navajo": "America/Denver",
    "NZ": "Pacific/Auckland",
    "NZ-CHAT": "Pacific/Chatham",
    "Pacific/Enderbury": "Pacific/Kanton",
    "Pacific/Ponape": "Pacific/Guadalcanal",
    "Pacific/Truk": "Pacific/Port_Moresby",
    "Poland": "Europe/Warsaw",
    "Portugal": "Europe/Lisbon",
    "PRC": "Asia/Shanghai",
    "ROC": "Asia/Taipei",
    "ROK": "Asia/Seoul",
    "Singapore": "Asia/Singapore",
    "Türkiye": "Europe/Istanbul",
    "UCT": "Etc/UTC",
    "Universal": "Etc/UTC",
    "US/Alaska": "America/Anchorage",
    "US/Aleutian": "America/Adak",
    "US/Arizona": "America/Phoenix",
    "US/Central": "America/Chicago",
    "US/Eastern": "America/New_York",
    "US/East-Indiana": "America/Indiana/Indianapolis",
    "US/Hawaii": "Pacific/Honolulu",
    "US/Indiana-Starke": "America/Indiana/Knox",
    "US/Michigan": "America/Detroit",
    "US/Mountain": "America/Denver",
    "US/Pacific": "America/Los_Angeles",
    "US/Samoa": "Pacific/Pago_Pago",
    "W-SU": "Europe/Moscow",
    "Zulu": "Etc/UTC",
}

_TZ_SELECTION = None


def _tz_mapping():
    return _TZ_MAPPING


def _tz_get():
    global _TZ_SELECTION
    if _TZ_SELECTION is None:
        valid_timezones = set(all_timezones)
        filtered_timezones = valid_timezones - set(_TZ_MAPPING.keys())
        mapped_timezones = {
            new_tz for new_tz in _TZ_MAPPING.values() if new_tz in valid_timezones
        }
        all_zones = filtered_timezones.union(mapped_timezones)
        _TZ_SELECTION = [
            (tz, tz)
            for tz in sorted(
                all_zones,
                key=lambda tz: tz if not tz.startswith('Etc/') else '_',
            )
        ]
    return _TZ_SELECTION


class ResUsers(models.Model):

    _inherit = 'res.users'

    banner_image = fields.Binary("Banner Image", attachment=True)
    idle_timer = fields.Boolean(help="Enable idle timer to set idle time")
    idle_time = fields.Integer(
        string="Idle Time (In minutes)",
        default=10,
        help="Set idle time for user. You will be logged out from the session "
             "once the timer ends",
    )
    api_key = fields.Char(help="API key from OpenWeatherMap")
    location_set = fields.Selection(
        selection=[
            ('auto', 'Use Browser Location'),
            ('manual', 'Manual Location'),
        ],
        string="Set Location",
        default='auto',
        help="Use Browser Location: fetching data based on the browser's "
             "location. Manual Location: specify the city in the city field.",
    )
    city = fields.Char()

    _positive_idle_time = models.Constraint(
        'CHECK(idle_time >= 1)',
        'Idle Time should be greater than or equal to one minute.',
    )

    def _login(self, credential, user_agent_env):
        auth_info = super()._login(credential, user_agent_env)
        try:
            user = self.env['res.users'].sudo().browse(auth_info['uid'])
            ip_address = (user_agent_env or {}).get('REMOTE_ADDR') or ''
            self.env['login.user.detail'].sudo().create({
                'name': user.name,
                'ip_address': ip_address,
                'date_time': fields.Datetime.now(),
                'res_user_id': user.id,
            })
        except Exception:
            _logger.warning("Could not store login details", exc_info=True)
        return auth_info

    @api.model
    def _dashboard_job_position(self, user):
        employee = getattr(user, 'employee_id', False)
        if employee and 'job_id' in employee._fields:
            return employee.job_id.name or ''
        return ''

    @api.model
    def get_current_user_details(self):
        current_user = self.env.user
        company = current_user.company_id
        return {
            'id': current_user.id,
            'name': current_user.name,
            'language': self.env['res.lang'].search(
                [('code', '=', current_user.lang)], limit=1).id,
            'active_lang': [
                {'id': lang.id, 'name': lang.name, 'code': lang.code}
                for lang in self.env['res.lang'].search([('active', '=', True)])
            ],
            'work_email': current_user.email,
            'phone': current_user.partner_id.phone or '',
            'company': company.name or '',
            'company_id': company.id,
            'has_company_logo': bool(company.logo),
            'job_position': self._dashboard_job_position(current_user),
            'timezone': _tz_get(),
            'current_tz': _TZ_MAPPING.get(current_user.tz, current_user.tz),
            'notif_type': current_user.notification_type,
        }

    @api.model
    def get_non_admin_user_details(self, user_id=None):
        current_user = self.env.user
        groups = current_user.group_ids
        allowed_companies = current_user.company_ids.read([
            'id', 'name', 'email', 'phone', 'currency_id', 'parent_id', 'vat',
            'street', 'street2', 'state_id', 'country_id', 'zip',
        ])
        action = current_user.action_id
        return {
            'signature': current_user.signature,
            'groups_id': groups.ids,
            'model_access': groups.access_ids.ids,
            'rule_groups': groups.access_ids.filtered('domain').ids,
            'action_id': action.name or '',
            'phone': current_user.partner_id.phone,
            'country': current_user.partner_id.country_id.name,
            'state': current_user.partner_id.state_id.name,
            'street': current_user.partner_id.street,
            'street2': current_user.partner_id.street2,
            'zip': current_user.partner_id.zip,
            'allowed_companies': allowed_companies,
            'job_position': self._dashboard_job_position(current_user) or False,
            'default_company': {
                'id': current_user.company_id.id,
                'name': current_user.company_id.name,
            },
        }

    @api.model
    def get_change_pwd_view_id(self):
        return self.env.ref(
            'cyllo_dashboard.view_change_password_own_form').id

    @api.model
    def get_groups(self):
        return self.env.user.group_ids.ids

    @api.model
    def get_quick_access_shortcuts(self):
        shortcuts = self.env['ir.ui.menu.shortcut'].search(
            [('user_id', '=', self.env.uid)], order='sequence, id')
        result = []
        for shortcut in shortcuts:
            menu = shortcut.menu_id
            app = menu
            guard = 0
            while app and app.parent_id and guard < 30:
                app = app.parent_id
                guard += 1
            action = shortcut.action_id
            if action:
                action = self.env[action.type].browse(action.id)
            else:
                action = menu.action
            res_model = (
                action.res_model
                if action and action._name == 'ir.actions.act_window'
                else False
            )
            can_create = False
            if (
                res_model
                and res_model in self.env
                and self.env[res_model].has_access('create')
            ):
                action_views = action.views or []
                view_types = [view_type for _view_id, view_type in action_views]
                target_view_type = shortcut.view_type or ''
                if target_view_type not in view_types:
                    target_view_type = next(
                        (
                            view_type
                            for view_type in ('list', 'kanban', 'form')
                            if view_type in view_types
                        ),
                        False,
                    )
                if (
                    target_view_type in ('list', 'kanban', 'form')
                    and 'form' in view_types
                ):
                    view_id = next(
                        (
                            view_id
                            for view_id, view_type in action_views
                            if view_type == target_view_type
                        ),
                        False,
                    )
                    try:
                        views = self.env[res_model].get_views(
                            [[view_id, target_view_type]],
                            {'action_id': action.id},
                        )['views']
                        arch = (views.get(target_view_type) or {}).get('arch') or ''
                        if isinstance(arch, dict):
                            arch = arch.get('en_US') or next(iter(arch.values()), '')
                        view_root = etree.fromstring(arch.encode())
                        can_create = (
                            (view_root.get('create') or 'true').lower()
                            not in ('false', '0')
                        )
                    except (
                        AccessError,
                        KeyError,
                        UserError,
                        ValueError,
                        etree.XMLSyntaxError,
                    ):
                        can_create = False
            result.append({
                'id': shortcut.id,
                'name': shortcut.name,
                'menu_id': menu.id or False,
                'action_id': shortcut.action_id.id or False,
                'view_type': shortcut.view_type or '',
                'path': menu.complete_name or shortcut.name,
                'app_id': app.id if app else False,
                'res_model': res_model or False,
                'can_create': can_create,
            })
        return result

    @api.model
    def reorder_quick_access(self, shortcut_ids):
        ordered_ids = [int(shortcut_id) for shortcut_id in shortcut_ids or []]
        if not ordered_ids:
            return False
        shortcuts = self.env['ir.ui.menu.shortcut'].search([
            ('user_id', '=', self.env.uid),
            ('id', 'in', ordered_ids),
        ])
        by_id = {shortcut.id: shortcut for shortcut in shortcuts}
        for index, shortcut_id in enumerate(ordered_ids):
            shortcut = by_id.get(shortcut_id)
            if shortcut:
                shortcut.sequence = (index + 1) * 10
        return True

    @api.model
    def get_user_presence_kpi(self):
        Users = self.env['res.users'].sudo()
        base_domain = [('active', '=', True), ('id', '!=', SUPERUSER_ID)]
        users_data = Users.search_read(
            base_domain, ['name', 'share', 'im_status'])
        status_by_id = {}
        for user_data in users_data:
            status = user_data.get('im_status') or 'offline'
            status_by_id[user_data['id']] = (
                'online' if status == 'busy' else status)

        total_ids = {user_data['id'] for user_data in users_data}
        internal_ids = {
            user_data['id'] for user_data in users_data
            if not user_data.get('share')
        }
        portal_ids = {
            user_data['id'] for user_data in users_data
            if user_data.get('share')
        }
        online_ids = {
            user_id for user_id in internal_ids
            if status_by_id.get(user_id) == 'online'
        }
        away_ids = {
            user_id for user_id in internal_ids
            if status_by_id.get(user_id) == 'away'
        }
        offline_ids = internal_ids - online_ids - away_ids

        status_order = {'online': 0, 'away': 1, 'offline': 2}
        heatmap_users = [
            {
                'id': user_data['id'],
                'name': user_data.get('name') or '',
                'internal': not user_data.get('share'),
                'status': status_by_id.get(user_data['id'], 'offline'),
            }
            for user_data in users_data
        ]
        heatmap_users.sort(key=lambda user: (
            status_order.get(user['status'], 3), (user['name'] or '').lower()))

        now = fields.Datetime.now()
        this_month_start = now - timedelta(days=30)
        prev_month_start = now - timedelta(days=60)
        new_this_month = Users.search_count(base_domain + [
            ('create_date', '>=', fields.Datetime.to_string(this_month_start)),
        ])
        new_prev_month = Users.search_count(base_domain + [
            ('create_date', '>=', fields.Datetime.to_string(prev_month_start)),
            ('create_date', '<', fields.Datetime.to_string(this_month_start)),
        ])
        if new_prev_month:
            user_growth = round(
                ((new_this_month - new_prev_month) / new_prev_month) * 100, 1)
        else:
            user_growth = 100.0 if new_this_month else 0.0
        return {
            'total': len(total_ids),
            'internal': len(internal_ids),
            'portal': len(portal_ids),
            'online': len(online_ids),
            'away': len(away_ids),
            'offline': len(offline_ids),
            'total_ids': sorted(total_ids),
            'internal_ids': sorted(internal_ids),
            'portal_ids': sorted(portal_ids),
            'online_ids': sorted(online_ids),
            'away_ids': sorted(away_ids),
            'offline_ids': sorted(offline_ids),
            'users': heatmap_users,
            'new_users': new_this_month,
            'user_growth': user_growth,
        }

    @api.model
    def get_dashboard_activities(self):
        return self.env['res.users']._get_activity_groups()

    @api.model
    def get_latest_chats(self, limit=8):
        try:
            partner = self.env.user.partner_id
            members = self.env['discuss.channel.member'].search(
                [('partner_id', '=', partner.id)])
            channels = members.mapped('channel_id').filtered(
                lambda channel: channel.channel_type == 'chat')
            rows = []
            for channel in channels:
                message = self.env['mail.message'].search([
                    ('model', '=', 'discuss.channel'),
                    ('res_id', '=', channel.id),
                    ('message_type', '=', 'comment'),
                ], limit=1, order='date desc')
                if not message:
                    continue
                author_id = message.author_id.id if message.author_id else 0
                rows.append({
                    'id': message.id,
                    'channel_id': channel.id,
                    'channel_name': channel.name or '',
                    'author': message.author_id.name or '',
                    'partner_id': author_id,
                    'is_self': bool(message.author_id)
                    and message.author_id.id == partner.id,
                    'body': message.body or '',
                    'date': message.date,
                })
            rows.sort(key=lambda row: row['date'] or '', reverse=True)
            return rows[:limit]
        except Exception:
            _logger.warning("Could not load latest chats", exc_info=True)
            return []


class ChangePasswordOwn(models.TransientModel):

    _inherit = "change.password.own"

    old_password = fields.Char(string="Old Password")

    def action_change_password_dashboard(self):
        try:
            self.env.user._check_credentials(
                {'type': 'password', 'password': self.old_password or ''},
                {'interactive': True},
            )
        except AccessDenied:
            raise ValidationError(_("Old password is incorrect.")) from None
        self.env.user._change_password(self.new_password)
        self.unlink()
        return {'type': 'ir.actions.client', 'tag': 'reload'}


class WeatherSetupWizard(models.TransientModel):

    _name = "weather.setup.wizard"
    _description = "Weather Settings Wizard"

    api_key = fields.Char()
    location_set = fields.Selection(
        selection=[
            ('auto', 'Use Browser Location'),
            ('manual', 'Manual Location'),
        ],
        default='auto',
    )
    city = fields.Char()

    @api.model
    def get_wizard_form_view_id(self):
        return self.env.ref(
            'cyllo_dashboard.view_weather_settings_wizard_form').id

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        user = self.env.user
        if 'location_set' in fields_list:
            res['location_set'] = user.location_set or 'auto'
        if 'city' in fields_list:
            res['city'] = user.city or ''
        return res

    def action_save_weather(self):
        self.ensure_one()
        if not self.api_key:
            raise UserError(_("The OpenWeather API key is required."))
        if self.location_set == 'manual' and not self.city:
            raise UserError(_("Set a city for manual location."))
        self.env.user.sudo().write({
            'api_key': self.api_key,
            'location_set': self.location_set,
            'city': self.city if self.location_set == 'manual' else False,
        })
        return {'type': 'ir.actions.act_window_close'}

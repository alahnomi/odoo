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
{
    'name': "Cyllo Base",
    'summary': "Base module for Cyllo",
    'description': """Cyllo rebranding machinery: app and module icons, CylloBot,
    branded email layouts, Cyllo translation exports and an uninstall guard.""",
    'version': "3.0.0",
    'author': "Cyllo",
    'company': "Cyllo",
    'maintainer': "Cyllo",
    'website': "https://www.cyllo.com",
    'category': 'Hidden',
    'depends': ['base', 'web', 'mail', 'mail_bot', 'auth_signup'],
    'data': [
        'data/mail_templates_email_layout.xml',
        'data/auth_signup_mail_templates.xml',
        'views/ir_model_views.xml',
        'views/ir_module_views.xml',
        'views/webclient_templates.xml',
    ],
    'demo': [
        'demo/res_users_demo.xml',
        'demo/res_partner_bank_demo.xml',
        'demo/res_currency_demo.xml',
        'demo/res_currency_rate_demo.xml',
        'demo/res_partner_demo.xml',
        'demo/res_partner_image_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'cyllo_base/static/src/js/settings.js',
            'cyllo_base/static/src/js/svg_icon_cache.js',
            'cyllo_base/static/src/js/status_bar_buttons.js',
            'cyllo_base/static/src/xml/status_bar_buttons.xml',
            'cyllo_base/static/src/xml/app_icon.xml',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': ['web'],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
}

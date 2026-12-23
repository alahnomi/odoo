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
    'name': "Cyllo Website",
    'summary': "Cyllo branding and editor compatibility for the Website app",
    'description': """
        Replaces the Odoo branding in the website builder and portal with
        Cyllo, ships the Cyllo website palette and favicon, and keeps the
        Website backend assets compatible with Cyllo's CSS-variable theme.
    """,
    'version': "3.0.0",
    'author': "Cyllo",
    'company': "Cyllo",
    'maintainer': "Cyllo",
    'website': "https://www.cyllo.com",
    'category': 'Hidden',
    'depends': ['cyllo_web', 'website'],
    'data': [
        'views/res_config_settings_views.xml',
        'templates/website_templates.xml',
        'templates/portal_templates.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            'cyllo_website/static/src/scss/cyllo_palette.scss',
        ],
        'website.assets_editor': [
            ('replace', 'website/static/src/systray_items/new_content.scss',
             'cyllo_website/static/src/scss/new_content.scss'),
        ],
        'web.assets_backend': [
            'cyllo_website/static/src/components/navbar/navbar.scss',
            'cyllo_website/static/src/components/website_loader/website_loader.scss',
            'cyllo_website/static/src/scss/website_settings.scss',
            'cyllo_website/static/src/js/website_navbar.js',
            'cyllo_website/static/src/xml/website_navbar.xml',
        ],
        'web.assets_frontend': [
            'cyllo_website/static/src/css/website_template.css',
        ],
    },
    'pre_init_hook': '_pre_init_favicon',
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': True,
}

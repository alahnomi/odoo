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
    'name': "Cyllo POS",
    'version': "3.0.0",
    'summary': 'Debranding the default brand from POS',
    'description': 'Install the module to remove all the predefined brands of '
                   'the parent company from POS',
    'author': "Cyllo",
    'company': "Cyllo",
    'maintainer': "Cyllo",
    'website': "https://www.cyllo.com",
    'category': 'Tools',
    'depends': ['cyllo_base', 'point_of_sale', 'pos_stock', 'hr', 'base_geolocalize'],
    'external_dependencies': {'python': ['geopy']},
    'data': [
        'data/product_data.xml',
        'views/res_config_settings_views.xml',
        'views/pos_assets_index.xml',
        'views/pos_order_views.xml',
        'views/pos_order_receipt_templates.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'cyllo_pos/static/src/**/*',
        ],
        'point_of_sale.customer_display_assets': [
            'cyllo_pos/static/src/xml/overrides/components/odoo_logo/*',
        ],
    },
    'license': "LGPL-3",
    'installable': True,
    'application': False,
    'auto_install': ['point_of_sale'],
}

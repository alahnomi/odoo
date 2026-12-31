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
    'name': 'Cyllo Sales Commission',
    'summary': 'Commission of the sale orders',
    'description': 'Bridge between Cyllo Commission and the Sales app. It adds '
                   'the commission of the sale orders (sale order, order line, '
                   'sales team and the sale commission types), shows the '
                   'Commissions menu in the Sales app.',
    'version': "3.0.0",
    'author': "Cyllo",
    'company': "Cyllo",
    'maintainer': "Cyllo",
    'website': "https://www.cyllo.com",
    'category': 'Sales',
    'depends': ['cyllo_commission', 'sale_management', 'sale_margin'],
    'data': [
        'security/commission_groups.xml',
        'data/commission_type_data.xml',
        'views/sale_order_views.xml',
        'views/commission_report_views.xml',
        'views/commission_menu_views.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': ['cyllo_commission', 'sale_management'],
    'application': False,
}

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
    'name': "Planning",
    'version': '3.0.0',
    'category': 'Human Resources',
    'summary': 'Planning Module for Cyllo ERP',
    'description': """The Planning Module in Cyllo ERP provides a versatile
        solution for optimizing organizational planning and resource allocation.
        Featuring an intuitive interface with Gantt, Calendar, and Kanban views,
        users can create shifts, assign roles and resources, and optionally
        enable Field Service workflows from Configuration Settings.""",
    'author': "Cyllo",
    'company': "Cyllo",
    'maintainer': "Cyllo",
    'website': "https://www.cyllo.com",
    'depends': ['cyllo_hr', 'cyllo_web', 'sale_management'],
    'icon': '/cyllo_planning/static/description/planning.svg',
    'data': [
        'security/ir.access.csv',
        'views/plan_role_views.xml',
        'views/plan_allocation_views.xml',
        'views/product_views.xml',
        'views/sale_order_views.xml',
        'views/allocation_type_views.xml',
        'views/res_config_settings_views.xml',
        'views/planning_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'cyllo_planning/static/src/js/planning_gantt_view.js',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}

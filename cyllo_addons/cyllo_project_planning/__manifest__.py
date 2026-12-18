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
    'name': "Project Planning",
    'version': '3.0.0',
    'category': 'Human Resources',
    'summary': """Project Planning Module for Cyllo ERP""",
    'description': """Cyllo Project Planning is a module that allows users to plan their tasks within projects.""",
    'author': "Cyllo",
    'company': "Cyllo",
    'maintainer': "Cyllo",
    'website': "https://www.cyllo.com",
    'depends': ['cyllo_planning', 'project', 'sale_timesheet'],
    'data': [
        'security/ir.access.csv',
        'views/plan_allocation_views.xml',
        'views/project_task_views.xml',
        'wizards/project_plan_allocation_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'cyllo_project_planning/static/src/scss/project_task_form.scss',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}

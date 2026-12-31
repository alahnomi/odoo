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
    'name': "Cyllo Calendar",
    'version': '3.1.0',
    'category': 'Productivity/Calendar',
    'summary': """Cyllo Calendar, event view inherit""",
    'description': "Calendar Event view Inherited",
    'author': 'Cyllo',
    'company': 'Cyllo',
    'website':'https://www.cyllo.com',
    'maintainer': 'Cyllo',
    'data': [
        'data/mail_template_data.xml',
        'views/calendar_views.xml',
    ],
    'depends': ['cyllo_base', 'calendar'],
    'assets': {
        'web.assets_frontend': [
            'cyllo_calendar/static/src/scss/invitation_page.scss',
        ],
    },
    'license': "LGPL-3",
    'installable': True,
    'application': False,
    'auto_install': True
}

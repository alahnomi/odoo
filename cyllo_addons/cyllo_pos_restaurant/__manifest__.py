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
    'name': "Cyllo POS Restaurant",
    'version': "3.0.0",
    'summary': 'Cyllo style floor plan editor for the restaurant POS',
    'description': 'Floor plan editing for the restaurant Point of Sale: '
                   'multiple floors, tables and decor elements (shapes, text, '
                   'images, lines), move / resize / rotate, snapping, undo / redo '
                   'and linked tables, in the Cyllo style.',
    'author': "Cyllo",
    'company': "Cyllo",
    'maintainer': "Cyllo",
    'website': "https://www.cyllo.com",
    'category': 'Sales/Point of Sale',
    'depends': ['cyllo_base', 'point_of_sale', 'pos_restaurant'],
    'data': [],
    'assets': {
        'point_of_sale._assets_pos': [
            ('prepend', 'cyllo_pos_restaurant/static/src/scss/variables.scss'),
            'cyllo_pos_restaurant/static/src/**/*',
        ],
    },
    'license': "LGPL-3",
    'installable': True,
    'application': False,
    'auto_install': True,
}

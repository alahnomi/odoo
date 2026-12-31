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
import re

import base64
from odoo import api, fields, models
from odoo.http import request
from odoo.fields import Domain


class IrUiMenu(models.Model):
    """Extension of ir.ui.menu to support Studio mode menus."""
    _inherit = "ir.ui.menu"

    is_studio = fields.Boolean(
        string="Studio Menu",
        default=False,
        help="Menu may be customized or created through Studio.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Give Studio-created root menus a default icon.

        The normal Studio app dialogs always send an IconImage (defaults to
        `ri-time-line`), but the Studio AI module builder creates its root
        menu with only a name/parent/action. Without an icon the app tile had
        no recognizable Studio icon. Keep the same default here so AI apps
        look like every other Studio app. Non-Studio menu creation and menus
        that explicitly provide an icon are untouched.
        """
        studio = request.session.get('studio') if request else None
        studio_mode = bool(studio) and '1' in studio
        vals_list = [dict(vals) for vals in vals_list]
        if studio_mode:
            for vals in vals_list:
                if (not vals.get('parent_id')
                        and not vals.get('web_icon')
                        and not vals.get('web_icon_data')):
                    vals['web_icon'] = 'cyllo_base,static/src/icons/demo_app_icon.svg'
                    vals['is_studio'] = True
        return super().create(vals_list)

    @api.model
    # @api.returns was removed in 19 (zero uses left in core); core's own
    # get_user_roots carries only @api.model and returns a recordset.
    def get_user_roots(self):
        """ Return all root menu ids visible for the user.

        :return: the root menu ids
        :rtype: list(int)
        """
        studio = request.session.get('studio') if request else None
        studio_mode = '1' in studio if studio else False
        menus_domain = [('parent_id', '=', False)]
        if studio_mode:
            menus_domain.append(('active', 'in', [False, True]))
            menus_domain.append(('name', '!=', "Tests"))
            menus_domain.append(('sequence', '>=', 0))
            return self.with_context({'ir.ui.menu.full_list': True}).search(menus_domain)
        # Outside Studio, keep core's visibility filtering. Without it, root
        # menus the user cannot access (e.g. restricted to Technical Features)
        # leak into load_menus_root() while load_menus()/load_web_menus()
        # correctly exclude them, breaking callers that look every root up
        # in web_menus (website frontend navbar with force_action -> KeyError).
        return self.search(menus_domain)._filter_visible_menus()

    def _cy_studio_mode(self):
        """True only while the Studio editor is open."""
        studio = request.session.get('studio') if request else None
        return '1' in studio if studio else False

    def _has_launchpad_background(self):
        return bool(self.env.company.cyllo_launchpad_background)

    @api.model
    def load_menus(self, debug):
        """ Loads all menu items (all applications and their sub-menus).

        Studio needs the FULL menu tree (inactive menus included), which core
        deliberately prunes, so the studio branch below keeps its own copy.
        Outside Studio we must defer to core: 19 rewrote load_menus to filter
        through _filter_visible_menus(), which drops menus that have neither a
        permitted action nor an action-bearing descendant. This copy predates
        that and skipped the filtering, so action-less folder menus survived and
        could become children[0] of an app - e.g. hr.menu_hr_main ("Human
        Resources", sequence 0, no action, no children) under the Employees app.
        load_web_menus() walks ONLY children[0] looking for an action to give the
        app, so it dead-ended there and the app got actionID=False; the webclient
        then silently ignored clicks on it (menu_service.selectMenu starts with
        `if (!menu.actionID) return;`).

        :return: the menu root
        :rtype: dict('children': menu_nodes)
        """
        if not self._cy_studio_mode():
            return super().load_menus(debug)
        fields = ['name', 'sequence', 'parent_id', 'action', 'web_icon', 'active']
        menu_roots = self.get_user_roots()
        menu_roots_data = menu_roots.read(fields) if menu_roots else []
        menu_root = {
            'id': False,
            'name': 'root',
            'parent_id': [-1, ''],
            'children': [menu['id'] for menu in menu_roots_data],
            # The Studio Launchpad reads this flag to decide whether the custom
            # background and the "Reset Default Background" action are active.
            'backgroundImage': self._has_launchpad_background(),
        }

        all_menus = {'root': menu_root}

        if not menu_roots_data:
            return all_menus

        # menus are loaded fully unlike a regular tree view, cause there are a
        # limited number of items (752 when all 6.1 addons are installed)
        studio = request.session.get('studio') if request else None
        studio_mode = '1' in studio if studio else False
        menus_domain = [('id', 'child_of', menu_roots.ids)]
        if studio_mode:
            menus_domain.append(('active', 'in', [False, True]))
        blacklisted_menu_ids = self._load_menus_blacklist()
        if blacklisted_menu_ids:
            menus_domain = Domain.AND([menus_domain, [('id', 'not in', blacklisted_menu_ids)]])
        menus = self.with_context({'ir.ui.menu.full_list': True}).search(menus_domain) if studio_mode else self.search(menus_domain)
        menu_items = menus.read(fields)
        xmlids = (menu_roots + menus)._get_menuitems_xmlids()

        # add roots at the end of the sequence, so that they will overwrite
        # equivalent menu items from full menu read when put into id:item
        # mapping, resulting in children being correctly set on the roots.
        menu_items.extend(menu_roots_data)

        mi_attachments = self.env['ir.attachment'].sudo().search_read(
            domain=[('res_model', '=', 'ir.ui.menu'),
                    ('res_id', 'in', [menu_item['id'] for menu_item in menu_items if menu_item['id']]),
                    ('res_field', '=', 'web_icon_data')],
            fields=['res_id', 'raw', 'mimetype'])

        mi_attachment_by_res_id = {attachment['res_id']: attachment for attachment in mi_attachments}

        # set children ids and xmlids
        menu_items_map = {menu_item["id"]: menu_item for menu_item in menu_items}
        for menu_item in menu_items:
            menu_item.setdefault('children', [])
            parent = menu_item['parent_id'] and menu_item['parent_id'][0]
            menu_item['xmlid'] = xmlids.get(menu_item['id'], "")
            if parent in menu_items_map:
                menu_items_map[parent].setdefault(
                    'children', []).append(menu_item['id'])
            attachment = mi_attachment_by_res_id.get(menu_item['id'])
            if attachment:
                raw_data = attachment.get('raw')
                menu_item['web_icon_data'] = base64.b64encode(raw_data).decode() if isinstance(raw_data, bytes) else raw_data
                menu_item['web_icon_data_mimetype'] = attachment['mimetype']
            else:
                menu_item['web_icon_data'] = False
                menu_item['web_icon_data_mimetype'] = False
        all_menus.update(menu_items_map)

        # sort by sequence
        for menu_id in all_menus:
            all_menus[menu_id]['children'].sort(key=lambda id: all_menus[id]['sequence'])

        # recursively set app ids to related children
        def _set_app_id(app_id, menu):
            menu['app_id'] = app_id
            for child_id in menu['children']:
                _set_app_id(app_id, all_menus[child_id])

        for app in menu_roots_data:
            app_id = app['id']
            _set_app_id(app_id, all_menus[app_id])

        # filter out menus not related to an app (+ keep root menu)
        all_menus = {menu['id']: menu for menu in all_menus.values() if menu.get('app_id')}
        all_menus['root'] = menu_root
        return all_menus

    def load_web_menus(self, debug):
        """ Loads all menu items (all applications and their sub-menus) and
        processes them to be used by the webclient. Mainly, it associates with
        each application (top level menu) the action of its first child menu
        that is associated with an action (recursively), i.e. with the action
        to execute when the opening the app.

        Same story as load_menus: core 19's version also resolves actionPath
        (used by the navbar's /odoo/<actionPath> hrefs), which this older copy
        never had. Only Studio needs the custom shape (it adds "active").

        :return: the menus (including the images in Base64)
        """
        if not self._cy_studio_mode():
            return super().load_web_menus(debug)
        menus = self.load_menus(debug)
        web_menus = {}
        for menu in menus.values():
            if not menu['id']:
                # special root menu case
                web_menus['root'] = {
                    "id": 'root',
                    "name": menu['name'],
                    "children": menu['children'],
                    "appID": False,
                    "xmlid": "",
                    "actionID": False,
                    "actionModel": False,
                    "webIcon": None,
                    "webIconData": None,
                    "webIconDataMimetype": None,
                    "backgroundImage": menu.get('backgroundImage'),
                }
            else:
                action = menu['action']
                web_icon = menu['web_icon']
                web_icon_data = menu['web_icon_data']

                if menu['id'] == menu['app_id']:
                    # if it's an app take action of first (sub)child having one defined
                    child = menu
                    while child and not action:
                        action = child['action']
                        child = menus[child['children'][0]] if child['children'] else False

                    # Same icon handling core 19 does in its own load_web_menus.
                    # This copy used to pass web_icon_data through as RAW base64;
                    # the client then fell back to prefixing it with
                    # "data:image/png;base64," - but these app icons are SVG, so the
                    # browser got SVG bytes labelled as PNG and drew nothing. That is
                    # why app icons vanished in Studio (and only in Studio: outside it
                    # we defer to core, which builds the URI with the real mimetype).
                    webIconlist = web_icon and web_icon.split(',')
                    iconClass = color = backgroundColor = None
                    if webIconlist:
                        if len(webIconlist) >= 2:
                            iconClass, color = webIconlist[:2]
                        if len(webIconlist) == 3:
                            backgroundColor = webIconlist[2]

                    if web_icon_data:
                        web_icon_data = re.sub(
                            r'\s/g', "",
                            'data:%s;base64,%s' % (menu['web_icon_data_mimetype'], web_icon_data),
                        )
                    elif backgroundColor is not None:
                        web_icon = ",".join([iconClass or "", color or "", backgroundColor])
                    elif web_icon and '/' not in web_icon:
                        # Font icon (e.g. 'ri-time-line') chosen in Studio:
                        # keep it as-is, do NOT inject the default image,
                        # otherwise the client receives both webIcon and
                        # webIconData and renders two icons.
                        pass
                    else:
                        web_icon_data = '/web/static/img/default_icon_app.png'

                action_model, action_id = action.split(',') if action else (False, False)
                action_id = int(action_id) if action_id else False

                web_menus[menu['id']] = {
                    "id": menu['id'],
                    "name": menu['name'],
                    "children": menu['children'],
                    "appID": menu['app_id'],
                    "xmlid": menu['xmlid'],
                    "actionID": action_id,
                    "actionModel": action_model,
                    "webIcon": web_icon,
                    "webIconData": web_icon_data,
                    "webIconDataMimetype": menu['web_icon_data_mimetype'],
                    "active": menu['active'] if menu['active'] else None,
                }
        return web_menus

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
"""Serve the backend web client under /cyllo as well as /odoo.

Core registers the web client on '/odoo' and '/odoo/<path:subpath>'
(odoo/addons/web/controllers/home.py). We cannot subclass Home: several
modules (portal, website, bus, auth_signup, ...) extend it and Odoo merges
all leaf controllers into one generated class, so an extra direct child
could shadow portal/website's web_client depending on import order. We also
must not edit odoo/.

Aliasing the generated routing rules keeps the exact same endpoint (with
all of portal/website/studio behaviour) and covers both the no-database
routing map (built from server_wide_modules) and every database registry.
"""
from odoo.http import router, routing_map

_CYLLO_ALIASES = {
    "/odoo": "/cyllo",
    "/odoo/<path:subpath>": "/cyllo/<path:subpath>",
}

_core_generate_routing_rules = routing_map._generate_routing_rules


def _generate_routing_rules(modules, nodb_only, converters=None):
    rules = list(_core_generate_routing_rules(modules, nodb_only, converters))
    known = {url for url, _endpoint in rules}
    aliases = [
        (alias, endpoint)
        for url, endpoint in rules
        if (alias := _CYLLO_ALIASES.get(url)) and alias not in known
    ]
    return rules + aliases


# ``ir.http`` resolves the function from ``routing_map`` on every call, but
# ``router`` binds the name at import time (it builds the no-database map).
routing_map._generate_routing_rules = _generate_routing_rules
router._generate_routing_rules = _generate_routing_rules

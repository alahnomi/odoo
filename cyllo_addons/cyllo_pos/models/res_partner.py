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
import logging
import time

from geopy.exc import GeopyError
from geopy.geocoders import Nominatim

from odoo import _, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    cy_location_estimated = fields.Boolean(
        string="Estimated Location", copy=False,
        help="The coordinates are those of the locality, PIN code or city, not "
             "of the exact address.")

    def write(self, vals):
        # Coordinates entered by hand or computed elsewhere are not estimates.
        if (('partner_latitude' in vals or 'partner_longitude' in vals)
                and 'cy_location_estimated' not in vals):
            vals = dict(vals, cy_location_estimated=False)
        return super().write(vals)

    def _cy_geocode_queries(self):
        """Return the lookups to try, most precise first, as
        (query, is_estimate) pairs."""
        self.ensure_one()
        partner = self.with_context(lang='en_US')
        city, postcode = partner.city, partner.zip
        if not (city or postcode):
            return []
        state, country = partner.state_id.name, partner.country_id.name
        area = {key: value for key, value in {
            'city': city, 'postalcode': postcode, 'state': state, 'country': country,
        }.items() if value}
        queries = []
        if partner.street:
            queries.append((dict(area, street=partner.street), False))
        # A village or locality written as the street is only found as free text.
        for line in (partner.street, partner.street2):
            if line:
                text = ', '.join(part for part in (line, city, state, country) if part)
                queries.append((text, True))
        # A postcode covers a much smaller area than a city.
        if postcode and country:
            queries.append(({'postalcode': postcode, 'country': country}, True))
        queries.append((area, True))
        return queries

    def _cy_get_coordinates(self):
        """Return ((latitude, longitude), estimated) of the partner, or
        (False, False) when the address cannot be located. Missing coordinates
        are looked up on OpenStreetMap once and saved."""
        self.ensure_one()
        if self.partner_latitude or self.partner_longitude:
            return (self.partner_latitude, self.partner_longitude), self.cy_location_estimated
        geocoder = Nominatim(user_agent='cyllo_pos_delivery', timeout=10)
        for index, (query, estimated) in enumerate(self._cy_geocode_queries()):
            if index:
                time.sleep(1)  # the free service allows one request a second
            try:
                location = geocoder.geocode(query)
            except GeopyError as error:
                _logger.warning("Address lookup failed: %s", error)
                raise UserError(_(
                    "The address lookup service cannot be reached. Try again, or "
                    "enter the latitude and longitude on the contact.")) from error
            if location:
                self.sudo().write({
                    'partner_latitude': location.latitude,
                    'partner_longitude': location.longitude,
                    'cy_location_estimated': estimated,
                })
                return (location.latitude, location.longitude), estimated
        return False, False

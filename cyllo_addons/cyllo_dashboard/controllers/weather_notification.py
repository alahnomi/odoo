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
import datetime
import zoneinfo

import geocoder
import requests
from requests.exceptions import ConnectionError, Timeout

from odoo.http import Controller, request, route


class WeatherNotification(Controller):

    def _augment_current(self, payload, forecast_url):
        payload['forecast'] = self._owm_forecast(forecast_url)
        return payload

    def _owm_forecast(self, forecast_url):
        try:
            response = requests.get(forecast_url, timeout=5)
            if response.status_code != 200:
                return []
            payload = response.json()
            user_tz = zoneinfo.ZoneInfo(request.env.user.tz or 'UTC')
            steps = []
            for entry in payload.get('list', [])[:6]:
                local_dt = datetime.datetime.fromtimestamp(entry['dt'], user_tz)
                label = local_dt.strftime('%-I') + (
                    ' am' if local_dt.hour < 12 else ' pm')
                weather = entry.get('weather') or [{}]
                icon_code = weather[0].get('icon') or '02d'
                steps.append({
                    'time': label,
                    'temp': round(entry['main']['temp']),
                    'condition': weather[0].get('main') or '',
                    'pop': int(round((entry.get('pop') or 0) * 100)),
                    'icon': 'https://openweathermap.org/img/wn/'
                            + icon_code + '@2x.png',
                })
            return steps
        except Exception:
            return []

    @route('/weather/notification/check', type='jsonrpc', auth='user',
           methods=['POST'])
    def weather_notification(self):
        try:
            user = request.env.user
            if user.location_set == 'auto' and user.api_key:
                location = geocoder.ip('me')
                if location and location.latlng:
                    lat = round(location.latlng[0], 2)
                    lng = round(location.latlng[1], 2)
                    url = (
                        'https://api.openweathermap.org/data/2.5/weather'
                        f'?lat={lat}&lon={lng}&appid={user.api_key}'
                    )
                    forecast_url = (
                        'https://api.openweathermap.org/data/2.5/forecast'
                        f'?lat={lat}&lon={lng}&appid={user.api_key}&units=metric'
                    )
                    try:
                        response = requests.get(url, timeout=5)
                        if response.status_code == 200:
                            return self._augment_current(
                                response.json(), forecast_url)
                        return {'data': False}
                    except Timeout:
                        return {'data': False,
                                'message': 'Request timed out.'}
                return {'data': False,
                        'message': 'Failed to get location data.'}
            if user.location_set == 'manual' and user.api_key:
                city = user.city or ''
                url = (
                    'https://api.openweathermap.org/data/2.5/weather'
                    f'?q={city}&appid={user.api_key}'
                )
                forecast_url = (
                    'https://api.openweathermap.org/data/2.5/forecast'
                    f'?q={city}&appid={user.api_key}&units=metric'
                )
                try:
                    response = requests.get(url, timeout=5)
                    if response.status_code == 200:
                        return self._augment_current(
                            response.json(), forecast_url)
                    return response.json()
                except Timeout:
                    return {'data': False,
                            'message': 'Request timed out.'}
        except ConnectionError:
            return {
                'data': False,
                'message': 'No internet connection. Please check your '
                           'internet connectivity.',
            }
        return {'data': False}

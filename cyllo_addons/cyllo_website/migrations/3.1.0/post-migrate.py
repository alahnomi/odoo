# -*- coding: utf-8 -*-
"""Each website keeps its own copy of the favicon: give the dcab one to those
still using the Cyllo one. A favicon someone uploaded is left alone."""
from odoo import SUPERUSER_ID, api, tools
from odoo.tools import BinaryBytes

CYLLO_FAVICON_SHA1 = 'e8e88c141346fe1e7abb0c95695927822ea2ebfb'


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    old = env['ir.attachment'].search([
        ('res_model', '=', 'website'),
        ('res_field', '=', 'favicon'),
        ('checksum', '=', CYLLO_FAVICON_SHA1),
    ])
    websites = env['website'].browse(old.mapped('res_id')).exists()
    if websites:
        with tools.file_open('cyllo_website/static/img/cyllo-favicon.ico', 'rb') as favicon:
            websites.write({'favicon': BinaryBytes(favicon.read(), filename='favicon.ico')})

# -*- coding: utf-8 -*-
import re

from odoo import api, models
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

PURPLE, DARK, LIGHT, GREY = '#876BED', '#17142A', '#EDE9FC', '#6B6880'

# colours that the e-mails of Odoo and Cyllo apps have written in them
DCAB_COLORS = {
    '#875a7b': PURPLE, '#714b67': PURPLE, '#9b77a3': PURPLE, '#8a6381': PURPLE,
    '#008f8c': PURPLE, '#008384': PURPLE, '#007e84': PURPLE, '#007bff': PURPLE,
    '#9ea700': PURPLE,
    '#ff6b35': PURPLE, '#28a745': PURPLE, '#b3d9ff': '#C3B5F6',
    '#856404': DARK, '#fff3cd': LIGHT, '#ffeaa7': '#C3B5F6',
    '#09414a': DARK, '#2c2431': DARK,
    '#6f5c73': GREY, '#7f6c84': GREY, '#8d7a92': GREY, '#8f8596': GREY,
    '#bfa8c2': '#C3B5F6',
    '#ece3ed': LIGHT, '#eadff0': LIGHT, '#efe6f3': LIGHT,
    '#f7f4f8': '#F7F6FE', '#f9f2f9': '#F7F6FE', '#fbf7fc': '#F7F6FE',
}
DCAB_COLORS_RE = re.compile('(?i)(%s)(?![0-9a-f])' % '|'.join(DCAB_COLORS))


def _dcab_colors(text):
    return DCAB_COLORS_RE.sub(lambda match: DCAB_COLORS[match.group(1).lower()], text)


def _dcab_text(text):
    return re.sub(r'\bOdoo\b', 'dcab', _dcab_colors(text))


class MailTemplate(models.Model):
    _inherit = 'mail.template'

    def send_mail_batch(self, res_ids, force_send=False, raise_exception=False,
                        email_values=None, email_layout_xmlid=False):
        """auth_signup hardcodes "Welcome to Odoo" as the heading of the
        invitation e-mail it sends: put the dcab name there instead."""
        subtitles = self.env.context.get('email_notification_subtitles')
        if subtitles:
            self = self.with_context(email_notification_subtitles=[
                _lt("Welcome to dcab")
                if getattr(subtitle, '_source', subtitle) == 'Welcome to Odoo' else subtitle
                for subtitle in subtitles
            ])
        return super(MailTemplate, self).send_mail_batch(
            res_ids, force_send=force_send, raise_exception=raise_exception,
            email_values=email_values, email_layout_xmlid=email_layout_xmlid)

    def _register_hook(self):
        """Run on every registry load, so that apps installed later are covered."""
        super()._register_hook()
        self._dcab_apply_branding()

    @api.model
    def _dcab_apply_branding(self):
        """Put the dcab colours and name in the e-mails shipped by modules.
        Templates created by users are left alone."""
        env = self.sudo().env
        langs = [code for code, _name in env['res.lang'].get_installed()]
        langs.sort(key=lambda code: code != 'en_US')  # source language first

        def rewrite(record, field, convert):
            values = {lang: str(record.with_context(lang=lang)[field] or '') for lang in langs}
            for lang, value in values.items():
                new_value = convert(value)
                if new_value != value:
                    record.with_context(lang=lang)[field] = new_value

        ids = env['ir.model.data'].search([('model', '=', 'mail.template')]).mapped('res_id')
        for template in env['mail.template'].browse(ids).exists():
            rewrite(template, 'subject', _dcab_text)
            rewrite(template, 'body_html', _dcab_text)
        digest = env.ref('digest.digest_mail_layout', raise_if_not_found=False)
        if digest:
            rewrite(digest, 'arch_db', _dcab_colors)

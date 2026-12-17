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
import re
from bs4 import BeautifulSoup
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.misc import format_amount

_logger = logging.getLogger(__name__)

TOLERANCE = 0.01
# Marker prefix for the move line created for an unmatched/open-balance
# amount (see validate_transaction's `else:` branch and
# _book_remaining_open_balance) - never a real invoice/bill/payment's own
# name, so it safely identifies lines that must stay out of the
# Invoices/Bills/Payments reconcile sweep below (see validate_transaction).
OPEN_BALANCE_LINE_NAME = 'Open balance'
# Same idea as OPEN_BALANCE_LINE_NAME, for the counterpart line that books
# a currency-rate gap to the company's exchange gain/loss account (see
# _book_remaining_open_balance) instead of parking it as an open balance.
EXCHANGE_DIFFERENCE_LINE_NAME = 'Exchange difference'


def _is_reference_whole_match(needle, haystack):
    """True if `needle` appears in `haystack` as a complete token - bounded
    by the start/end of the string or a non-alphanumeric character on each
    side - rather than as a loose substring. Mirrors the whole-token
    guard Cyllo Enterprise's own bank-reconciliation auto-matching applies
    (independently re-implemented here, not copied) so a payment
    reference like "INV/1" never wrongly matches an unrelated invoice
    named "INV/10" or "INV/1A" just because one contains the other."""
    if not needle or not haystack:
        return False
    pattern = r'(?<![A-Za-z0-9])' + re.escape(needle) + r'(?![A-Za-z0-9])'
    return bool(re.search(pattern, haystack))


class AccountBankStatementLine(models.Model):
    """Save transaction id from the provider to a field"""
    _name = 'account.bank.statement.line'
    _inherit = ['account.bank.statement.line', 'mail.thread', 'mail.activity.mixin']

    provider_transaction_id = fields.Char("Provider Transaction Id", readonly=True,
                                          help="Transaction ID from the payment provider",
                                          index=True)
    to_check = fields.Boolean(string="To Check", default=False, copy=False,
                              help="Flag this statement line to be reviewed later "
                                   "during reconciliation.")

    tax_ids = fields.Many2many(comodel_name='account.tax', string='Taxes',
                               tracking=True,
                               help="Taxes associated with this statement line")
    reconcile_data_json = fields.Json(string='Reconciliation Data',
                                      help="JSON data storing reconciliation information")
    account_id = fields.Many2one("account.account", compute="_compute_account_id",
                                 string="Account", tracking=True,
                                 help="Account derived from the associated move line")
    journal_default_account_id = fields.Many2one(
        "account.account", compute="_compute_journal_default_account_id",
        string="Journal Account",
        help="The chart of account configured as the Default Account on "
             "this line's bank/cash journal.")
    payment_ref = fields.Char(string='Label',
                              tracking=True)
    amount_currency = fields.Monetary(
        compute='_compute_amount_currency', store=True, readonly=False,
        string="Amount in Currency",
        currency_field='foreign_currency_id',
        tracking=True,
        help="The amount expressed in an optional other currency if it is a multi-currency entry.",
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Partner', ondelete='restrict',
        tracking=True,
        domain="['|', ('parent_id','=', False), ('is_company','=',True)]",
        check_company=True)
    foreign_currency_id = fields.Many2one(
        comodel_name='res.currency',
        string="Foreign Currency",
        tracking=True,
        help="The optional other currency if it is a multi-currency entry.",
    )
    amount_in_base = fields.Monetary(compute="_compute_amount_in_base",
                                     tracking=True,
                                     help="Amount stored in company currency",
                                     store=True)
    currency_rate = fields.Float(compute="_compute_currency_rate",
                                 help="Exchange rate when created",
                                 store=True)
    foreign_currency_rate = fields.Float(compute="_compute_foreign_currency_rate",
                                         help="Exchange rate when created",
                                         store=True)

    @api.depends('foreign_currency_id')
    def _compute_foreign_currency_rate(self):
        """Compute currency rate when saved"""
        for rec in self:
            rec.foreign_currency_rate = rec.foreign_currency_id.rate if rec.foreign_currency_id else 0

    @api.depends('currency_id')
    def _compute_currency_rate(self):
        """Compute currency rate when saved"""
        for rec in self:
            rec.currency_rate = rec.currency_id.rate

    @api.depends('amount')
    def _compute_amount_in_base(self):
        """Compute the amount in company currency"""
        for rec in self:
            rec.amount_in_base = rec.amount * rec.currency_id.inverse_rate if rec.currency_id != rec.company_currency_id else rec.amount

    def _compute_account_id(self):
        """Compute account field for statement from move."""
        for rec in self:
            line_ids = rec.move_id.line_ids
            if line_ids:
                rec.account_id = line_ids[0].account_id
            else:
                rec.account_id = False

    @api.depends('journal_id.default_account_id')
    def _compute_journal_default_account_id(self):
        """Expose the journal's own configured Default Account, independent
        of whatever account the move's liquidity line actually ended up
        on - the bank-reconciliation kanban's "Bank Transaction" row shows
        this instead of account_id so it always reflects the journal's
        chart of account setup (Journal > Default Account)."""
        for rec in self:
            rec.journal_default_account_id = rec.journal_id.default_account_id

    @api.model_create_multi
    def create(self, vals_list):
        """Create statement lines and attempt automatic validation.

            Args:
                vals_list (list): List of dictionaries with field values

            Returns:
                AccountBankStatementLine: Created records
            """
        res = super().create(vals_list)
        res.action_validate_bank_bank_statement_line()
        return res

    def action_undo_reconciliation(self):
        """Update field values while undo reconciliation of statement."""
        res = super().action_undo_reconciliation()
        self.write({
            'reconcile_data_json': False,
        })
        for rec in self:
            if rec.payment_ref:
                batch_payments = self.env['batch.payment'].search([
                    ('name', '=', rec.payment_ref.strip()),
                    ('state', '=', 'reconciled')
                ])
                if batch_payments:
                    batch_payments.write({'state': 'confirm'})
                    for pay in batch_payments.payment_ids:
                        pay.write({'state': 'paid'})
                        pay._compute_state()
                        pay._compute_reconciliation_status()
                if 'account.pdc.payment' in self.env:
                    ref_str = rec.payment_ref.strip()
                    pdc_payments = self.env['account.pdc.payment'].search([
                        '|', ('cheque_reference', '=', ref_str),
                        ('name', '=', ref_str)
                    ])
                    invs = self.env['account.move'].search([
                        ('name', '=', ref_str),
                        ('move_type', 'in', ('out_invoice', 'in_invoice', 'out_refund', 'in_refund'))
                    ])
                    if invs and hasattr(invs, 'reconciled_pdc_payment_ids'):
                        pdc_payments |= invs.reconciled_pdc_payment_ids
                    for pdc in pdc_payments:
                        liq = pdc.line_ids.filtered(lambda l: l.account_id == pdc.pdc_account_id)
                        if not all(l.reconciled for l in liq):
                            pdc.write({'payment_status': 'registered'})
                            (pdc.reconciled_invoice_ids | pdc.reconciled_bill_ids)._compute_payment_state()
        return res

    def check_reconcile_statement_condition(self, model):
        """Check matching moves for statement from with given model conditions and return the mathced moves."""
        amount, partner, reference, notes = self.amount, self.partner_id, self.payment_ref, self.narration

        def check_match_amount():
            return (not model.match_amount
                    or (model.match_amount == 'lower' and abs(amount) <= model.match_amount_max)
                    or (model.match_amount == 'greater' and abs(amount) >= model.match_amount_min)
                    or (model.match_amount == 'between' and
                        model.match_amount_min < abs(amount) < model.match_amount_max))

        def check_match_label():
            return (not model.match_label
                    or (model.match_label == 'contains' and model.match_label_param in reference)
                    or (model.match_label == 'not_contains' and model.match_label_param not in reference)
                    or (model.match_label == 'match_regex' and re.match(model.match_label_param, reference)))

        # Cyllo 19 removed the note-matching fields (match_note/match_note_param)
        # from account.reconcile.model, so note conditions no longer apply.
        basic_conditions = check_match_amount() and check_match_label()
        if not basic_conditions:
            return False
        # Cyllo 19 removed the `match_partner` boolean and
        # `match_partner_category_ids`; partner restriction is now expressed
        # solely through the `match_partner_ids` many2many.
        if model.match_partner_ids:
            return bool(partner) and partner in model.match_partner_ids
        return True

    def check_journal_entries_condition(self, model, move_lines, allow_amount_fallback=True):
        """Check move lines conditions with given model.

        ``allow_amount_fallback=False`` restricts matching to an actual
        payment-reference/invoice-name match (the ``matches_reference``
        heuristic below) - skipping the final "no reference matched
        anything, just grab whatever open item(s) happen to sum to this
        amount" fallback entirely. get_match_invoice's confident, unconditional
        first pass (mirroring Cyllo Enterprise's own reference fast path)
        uses this: amount-only matching is far weaker evidence than a real
        reference match, and running it unconditionally there would (and
        did) let a label like "Bank Fees" - meant for a configured
        reconcile model's own write-off, never an invoice/bill - get
        silently reconciled against any unrelated open bill that happened
        to have the exact same residual, before that reconcile model ever
        got a chance to apply. Configured reconcile models (the next pass)
        still get the full fallback, since a model like "Exact Match" may
        be deliberately configured to match on amount alone.
        """
        partner = self.partner_id if self.partner_id else False

        # Cyllo 19 removed `past_months_limit`, `match_text_location_label` and
        # the payment-tolerance fields (allow_payment_tolerance,
        # payment_tolerance_type, payment_tolerance_param) from
        # account.reconcile.model. The corresponding filters are therefore
        # no-ops now: keep all candidate lines.
        def check_monthly_limit(line):
            return True

        def check_label_checkbox(line):
            return True

        def check_payment_tolerance(line):
            return line

        def find_matching_lines(lines, target_amount):
            amount, matched_lines = 0, []
            for line in lines:
                amount += line.amount_residual
                matched_lines.append(line.id)
                if abs(amount) >= abs(target_amount): break
            return matched_lines, target_amount - amount

        # Safely sort move lines using fallback dates to prevent TypeError comparing bool with date
        matching_order = False
        move_lines = move_lines.filtered(lambda line: check_monthly_limit(line))
        move_lines = move_lines.filtered(lambda line: check_label_checkbox(line))
        move_lines = move_lines.filtered(lambda line: check_payment_tolerance(line))
        move_lines = move_lines.sorted(key=lambda l: (l.date_maturity or l.date, l.invoice_date or l.date, l.id),
                                       reverse=matching_order)
        matching_lines, ref_lines, remaining_amount = [], False, 0

        related_move_ids = set()
        if self.payment_ref:
            ref = str(self.payment_ref).strip()
            invs = self.env['account.move'].search([
                ('name', '=', ref),
                ('move_type', 'in', ('out_invoice', 'in_invoice', 'out_refund', 'in_refund'))
            ])
            # cyllo_accounting depends on ['web', 'account', 'mail'] only, so
            # sale.order / purchase.order and account.payment's sale_id /
            # purchase_id (those come from cyllo_advance_payment) are all
            # optional. Every one of them has to be probed before use: an
            # unguarded self.env['sale.order'] raises KeyError here, and the
            # only caller - action_validate_bank_bank_statement_line - just
            # logs and skips the line, which silently disabled EVERY Automated
            # reconcile model on any database without Sales installed.
            Payment = self.env['account.payment']
            has_sale_link = 'sale_id' in Payment._fields
            has_purchase_link = 'purchase_id' in Payment._fields
            if invs:
                related_move_ids.update(invs._get_reconciled_amls().move_id.ids)
                if has_sale_link and hasattr(invs.line_ids, 'sale_line_ids'):
                    sos = invs.line_ids.sale_line_ids.order_id
                    if sos:
                        related_move_ids.update(Payment.search([('sale_id', 'in', sos.ids)]).move_id.ids)
                if has_purchase_link and hasattr(invs.line_ids, 'purchase_line_id'):
                    pos = invs.line_ids.purchase_line_id.order_id
                    if pos:
                        related_move_ids.update(Payment.search([('purchase_id', 'in', pos.ids)]).move_id.ids)
            if 'sale.order' in self.env:
                sos = self.env['sale.order'].search([('name', '=', ref)])
                if sos:
                    related_move_ids.update(sos.invoice_ids._get_reconciled_amls().move_id.ids)
                    if has_sale_link:
                        related_move_ids.update(Payment.search([('sale_id', 'in', sos.ids)]).move_id.ids)
            if 'purchase.order' in self.env:
                pos = self.env['purchase.order'].search([('name', '=', ref)])
                if pos:
                    related_move_ids.update(pos.invoice_ids._get_reconciled_amls().move_id.ids)
                    if has_purchase_link:
                        related_move_ids.update(Payment.search([('purchase_id', 'in', pos.ids)]).move_id.ids)
            if 'account.pdc.payment' in self.env:
                pdcs = self.env['account.pdc.payment'].search([
                    '|', ('cheque_reference', '=', ref), ('name', '=', ref)
                ])
                if pdcs:
                    related_move_ids.update(pdcs.move_id.ids)

        def matches_reference(line):
            if not self.payment_ref:
                return False
            if line.move_id.id in related_move_ids:
                return True
            ref = str(self.payment_ref).strip()
            line_name = str(line.name or '')
            move_name = str(line.move_id.name or '')
            line_ref = str(line.ref or '')
            return (_is_reference_whole_match(ref, line_name)
                    or _is_reference_whole_match(ref, move_name)
                    or _is_reference_whole_match(ref, line_ref)
                    or (move_name and _is_reference_whole_match(move_name, ref))
                    or (line_ref and _is_reference_whole_match(line_ref, ref)))

        if self.payment_ref:
            ref_lines = move_lines.filtered(matches_reference)
            exact_match = ref_lines.filtered(
                lambda line: abs(line.amount_residual) == abs(self.amount))
            matching_lines, remaining_amount = find_matching_lines(
                exact_match if exact_match else ref_lines,
                self.amount)
            if remaining_amount and ref_lines:
                remaining_candidates = move_lines - ref_lines
                more_lines, remaining_amount = find_matching_lines(remaining_candidates, remaining_amount)
                matching_lines.extend(more_lines)

        if not matching_lines and allow_amount_fallback:
            # Prioritize payment journal entries (move_type == 'entry', e.g. PBNK...) with matching amount
            exact_amount_lines = move_lines.filtered(
                lambda line: abs(line.amount_residual) == abs(self.amount))
            if exact_amount_lines:
                payment_exact = exact_amount_lines.filtered(lambda l: l.move_type == 'entry')
                target_lines = payment_exact if payment_exact else exact_amount_lines
                matching_lines, remaining_amount = find_matching_lines(target_lines, self.amount)
            else:
                remaining_lines = move_lines - ref_lines if (self.payment_ref and ref_lines) else move_lines
                matching_lines, remaining_amount = find_matching_lines(remaining_lines, self.amount)

        order = "date asc, id asc"
        matching_lines = self.env['account.move.line'].search_read(
            [('id', 'in', matching_lines)], self._get_move_line_read_fields,
            order=order
        )

        for mline in matching_lines:
            if mline.get('move_id') and isinstance(mline['move_id'], (list, tuple)) and len(mline['move_id']) > 1:
                cur_name = mline['move_id'][1] or ''
                if '(' not in cur_name:
                    m_record = self.env['account.move'].browse(mline['move_id'][0])
                    ref = m_record.ref
                    if not ref:
                        pay = self.env['account.payment'].search([('move_id', '=', m_record.id)], limit=1)
                        if pay:
                            ref = pay.memo or (pay.reconciled_invoice_ids and pay.reconciled_invoice_ids[0].name)
                    if ref:
                        mline['move_id'] = [mline['move_id'][0], f"{m_record.name} ({ref})"]

        # Cyllo 19 removed payment-tolerance fields; if there is a remaining
        # amount and the model defines counterpart lines, propose them.
        if remaining_amount and model.line_ids and matching_lines:
            for line in model.line_ids:
                counterpart_entries = self._get_counterpart_line_vals(line, model, partner,
                                                                      remaining_amount,
                                                                      self.payment_ref,
                                                                      self.move_id)
                if counterpart_entries:
                    matching_lines.extend(counterpart_entries)

        return matching_lines, remaining_amount

    def _reconcile_model_domain(self, extra=None):
        """Domain selecting the reconcile models usable for THIS transaction.

        A reconcile model belongs to exactly one company and its write-off
        lines point at that company's accounts, so a model from another
        company must never be proposed for - let alone applied to - this
        statement line. None of the searches here used to scope by company,
        which only shows up on a multi-company database where more than one
        company is active at once: the record rule lets the other company's
        models through, and get_match_invoice happily picks one.

        That is what made Automated models look broken while manual ones kept
        working: another company's *manual* model (tried first, because it
        carries a match_label and so sits in the "specific" tier ahead of a
        catch-all) consumed the match, and
        action_validate_bank_bank_statement_line discards anything whose
        trigger isn't 'auto_reconcile' - so the transaction ended up with
        nothing applied at all, silently.
        """
        self.ensure_one()
        return [('company_id', '=', self.company_id.id)] + (extra or [])

    def suggest_counterpart_entries(self, reconcile_models=None):
        """Method to return counterpart entries for the transaction.

        Only the counterpart lines of the matched auto-reconcile model(s) are
        proposed. Manual write-off models are applied through their buttons
        (see ``button_counterpart_entries``), not auto-suggested.
        """
        partner = self.partner_id
        counterpart_entries = []
        if reconcile_models is None:
            reconcile_models = self.env['account.reconcile.model'].search(
                self._reconcile_model_domain(
                    [('trigger', '=', 'auto_reconcile'), ('line_ids', '!=', False)]))
        for model in reconcile_models:
            for line in model.line_ids:
                counterpart_entries.extend(
                    self._get_counterpart_line_vals(line, model, partner, self.amount,
                                                    self.payment_ref, self.move_id))
        return counterpart_entries

    def button_counterpart_entries(self, model):
        """Method to generate counterpart entries based on the clicked button model."""
        button_model = self.env['account.reconcile.model'].browse(model)
        button_entries = []
        for line in button_model.line_ids:
            button_entries.extend(
                self._get_counterpart_line_vals(line, button_model, self.partner_id, self.amount,
                                                self.payment_ref, self.move_id,
                                                is_counterpart=True))
        return button_entries

    def get_match_invoice(self):
        """Method to return matching invoice/entry lines for bank reconciliation."""
        # 0. Check if statement payment reference matches a confirmed batch payment
        if self.payment_ref:
            batch = self.env['batch.payment'].search([
                ('name', '=', self.payment_ref.strip()),
                ('state', '=', 'confirm')
            ], limit=1)
            if batch:
                batch_lines = batch.get_batch_reconcile_move_lines()
                if batch_lines:
                    return batch_lines, False

        partner = self.partner_id

        if self.amount > 0:
            move_type = ('out_invoice', 'in_refund', 'entry')
        else:
            move_type = ('in_invoice', 'out_refund', 'entry')
        moves_domain = [('move_type', 'in', move_type), ('parent_state', '=', 'posted'),
                        ('amount_residual', '!=', 0), ('is_account_reconcile', '=', True),
                        ('company_id', '=', self.company_id.id),
                        # 'entry' is a valid move_type for a real standalone
                        # payment, but it's also what every bank statement
                        # line's own move is - exclude those (and this
                        # line's own open-balance/counterpart lines) so
                        # auto-matching never picks another transaction's
                        # journal entry as if it were an invoice/payment.
                        ('statement_line_id', '=', False)]
        if partner:
            moves_domain.append(('partner_id', '=', partner.id))

        move_lines = self.env['account.move.line'].search(moves_domain)
        reconcile_domain = self._reconcile_model_domain([
            '|', ('match_journal_ids', '=', False),
            ('match_journal_ids', 'in', self.journal_id.id),
        ])
        reconcile_model_ids = self.env['account.reconcile.model'].search(reconcile_domain,
                                                                         order="sequence ASC")
        # Models with at least one condition configured (match_amount/
        # match_label/match_partner_ids/match_journal_ids) are tried before
        # ones with none at all, regardless of `sequence`: a model with
        # nothing configured matches literally everything, so it's
        # inherently a catch-all and must never get first refusal over a
        # model that actually says something specific about what it's for
        # (this is what let an unconfigured "Internal Transfers" model
        # silently out-prioritize "Bank Fees" by sequence/id happenstance).
        def _has_own_condition(model):
            return bool(model.match_amount or model.match_label or model.match_partner_ids
                       or model.match_journal_ids)

        # Within each tier, an `auto_reconcile` model is tried before a
        # `manual` one. This method is only ever consumed by
        # action_validate_bank_bank_statement_line, which discards anything
        # whose trigger isn't 'auto_reconcile' - so a manual model winning
        # here doesn't merely lose a tie, it silently consumes the match and
        # the transaction ends up with nothing applied at all. That is what
        # kept a user-created Automated model from ever firing: the stock
        # `manual` "Internal Transfers" model carries no conditions either,
        # so it shares the catch-all tier and simply came first by id.
        def _auto_reconcile_first(models):
            auto = models.filtered(lambda m: m.trigger == 'auto_reconcile')
            return auto + (models - auto)

        specific_models = _auto_reconcile_first(reconcile_model_ids.filtered(_has_own_condition))
        catch_all_models = _auto_reconcile_first(reconcile_model_ids.filtered(
            lambda m: not _has_own_condition(m)))

        # 1. An Automated model whose OWN conditions describe this
        # transaction claims it outright, before any invoice is looked at.
        #
        # Such a model is an explicit statement about what this transaction
        # IS ("a label containing 'Bank Fee' is a bank fee", "anything under
        # 10 from this partner is a charge") - so once it matches, booking
        # its write-off is the whole answer and there is nothing left for an
        # invoice to settle. Letting the reference/amount matching below run
        # first is what produced a transaction carrying BOTH an open invoice
        # and the model's write-off line: the invoice pass returned a match
        # with no model attached, and action_validate_bank_bank_statement_line
        # then still handed the leftover amount to this very model through
        # _auto_reconcile_write_off_entries, stacking the two.
        #
        # Deliberately restricted to `auto_reconcile` models that carry at
        # least one condition of their own:
        #
        # * a catch-all model (no conditions) matches every transaction, so
        #   giving it this precedence would disable invoice matching
        #   altogether;
        # * a `manual` model is never applied automatically, so letting one
        #   claim the match here would consume it and leave the transaction
        #   with nothing applied at all.
        #
        # Both of those keep their old position in step 3, and the genuine
        # "invoice plus a fee" case (a 150 transaction paying a 140 invoice
        # with a fixed-10 catch-all model) is unchanged.
        claiming_models = specific_models.filtered(
            lambda m: m.trigger == 'auto_reconcile')
        for model in claiming_models:
            if self.check_reconcile_statement_condition(model) and model.line_ids:
                counterpart_entries = self.suggest_counterpart_entries(model)
                if counterpart_entries:
                    return counterpart_entries, model.id

        # 2. Direct payment-reference/invoice-name matching - mirrors Cyllo
        # Enterprise's own bank-reconciliation auto-matching, where
        # recognizing a statement's payment reference against an open
        # invoice's own name/reference isn't gated behind any reconcile
        # model's configuration.
        #
        # This has to run BEFORE the remaining reconcile models in step 3:
        # every model's own match is computed via
        # check_journal_entries_condition, which does this exact same
        # reference-matching internally regardless of which model is passed
        # in - so without running it here first, the first reconcile model
        # whose OWN conditions are trivially satisfied (e.g. none configured
        # at all) would accidentally "claim" a reference-based match it had
        # nothing to do with, masking both a genuinely-configured
        # auto_reconcile model further down the sequence and this fallback
        # itself.
        if move_lines and self.payment_ref:
            dummy_model = self.env['account.reconcile.model'].new({
                'trigger': 'manual',
            })
            matching_invoices, remaining_amount = self.check_journal_entries_condition(
                dummy_model, move_lines, allow_amount_fallback=False)
            if matching_invoices:
                return matching_invoices, False

        # 3. The remaining configured reconcile models (catch-alls, and
        # `manual` models with their own conditions) propose their OWN
        # write-off entries directly, judged purely by the model's own
        # match_amount/match_label/match_partner_ids/match_journal_ids
        # conditions - which describe THIS TRANSACTION's own label/amount/
        # partner, never an invoice's. They deliberately do NOT search
        # move_lines at all: a reconcile model exists to say "when this
        # transaction looks like X, book it to this account" - not to guess
        # which unrelated open invoice/bill it might coincidentally share an
        # amount with. (Searching move_lines here used to be exactly how a
        # transaction labeled "Bank Fees" ended up reconciled against a
        # wholly unrelated open bill that happened to have the same
        # residual: the search is identical regardless of which model
        # triggers it, so a model with no distinguishing conditions - and
        # sequence puts it first - would silently win a match that had
        # nothing to do with it.)
        for model in (specific_models + catch_all_models) - claiming_models:
            if self.check_reconcile_statement_condition(model) and model.line_ids:
                counterpart_entries = self.suggest_counterpart_entries(model)
                if counterpart_entries:
                    return counterpart_entries, model.id

        # 4. Last resort: no Automated model claimed it (step 1), no
        # reference matched anything (step 2) and no other configured model
        # applied (step 3) - fall back to matching by amount alone against
        # any open item for the partner. This is much weaker evidence than a
        # real reference match, so it's only ever tried once nothing more
        # specific has worked.
        if move_lines:
            dummy_model = self.env['account.reconcile.model'].new({
                'trigger': 'manual',
            })
            matching_invoices, remaining_amount = self.check_journal_entries_condition(dummy_model, move_lines)
            if matching_invoices:
                return matching_invoices, False

        return False, False

    @property
    def _get_move_line_read_fields(self):
        """Return fields list of the move line."""
        return ["account_id", "partner_id", "date", "amount_residual", "move_id", "move_type",
                "amount_currency", "currency_id", "is_same_currency", "company_currency_id",
                "amount_residual_currency", "currency_rate", "name", "ref"]

    @api.model
    def toggle_to_check(self, record_id):
        """Method to toggle to check for bank statement line."""
        record = self.browse(record_id)
        if record.to_check:
            record.write({'to_check': False})
        else:
            record.write({'to_check': True})
        return True

    def _check_no_archived_accounts(self, *line_lists):
        """Refuse to commit a reconciliation that would post to an archived
        account, naming the offending account(s).

        Backstop for ``_get_partner_reconcile_account``: the partner
        Receivable/Payable shortcut and the open-balance parking are the
        usual ways an archived account gets in, but a matched invoice/bill
        whose own account was archived after it was posted reaches
        ``validate_transaction`` directly, and so does the auto-matching in
        ``action_validate_bank_bank_statement_line``.

        Nothing downstream catches it: ``validate_transaction`` writes
        ``line_ids`` on an already-posted move, which skips both
        ``account.move.line.write``'s archived-account check and the
        ``_post()`` constraint ``_check_constrains_account_id_journal_id``.
        """
        account_ids = set()
        for lines in line_lists:
            for line in lines or ():
                account = line.get('account_id')
                if isinstance(account, (list, tuple)):
                    account = account[0] if account else False
                if account:
                    account_ids.add(account)
        if not account_ids:
            return
        archived = self.env['account.account'].browse(sorted(account_ids)).exists() \
            .filtered(lambda account: not account.active)
        if archived:
            raise ValidationError(_(
                "%(accounts)s is archived and cannot be used to reconcile. "
                "Unarchive the account, or pick a different one.",
                accounts=", ".join(archived.mapped('display_name'))))

    def validate_transaction(self, line_ids, counter_part_lines):
        """Validate transaction by creating journal entries and reconciling.

        Args:
            line_ids: List of move line data dictionaries
            counter_part_lines: List of counterpart line data

        Returns:
            int: ID of the validated statement line

        Raises:
            ValidationError: If transaction validation fails
        """
        self._check_no_archived_accounts(line_ids, counter_part_lines)
        try:
            liquidity_lines, suspense_lines, other_lines = self._seek_for_lines()
            bank_line = self.line_ids[0]
            bank_line_vals = {
                "move_id": bank_line.move_id.id,
                "journal_id": bank_line.journal_id.id,
                "account_id": bank_line.account_id.id,
                "partner_id": bank_line.partner_id.id if bank_line.partner_id else False,
                "statement_line_id": self.id,
                "move_name": bank_line.move_name,
                "name": bank_line.name,
                "debit": bank_line.debit,
                "credit": bank_line.credit,
                "currency_id": bank_line.currency_id.id,
                "amount_currency": bank_line.amount_currency,
            }
            unwanted_lines = [fields.Command.delete(line.id) for line in
                              liquidity_lines + suspense_lines + other_lines]
            move_id = self.move_id
            container = {"records": move_id, "self": move_id}
            with move_id._check_balanced(container):
                line_vals = []
                line_vals.append((0, 0, bank_line_vals))
                AccountMoveLine = self.env['account.move.line']
                Invoices = self.env['account.move.line']
                Bills = self.env['account.move.line']
                Payments = self.env['account.move.line']
                partner_lines = []

                batch_payment_list = []

                for line in line_ids:
                    line_curr = line.get('currency_id')
                    if isinstance(line_curr, (tuple, list)):
                        line_curr = line_curr[0]
                    if line.get('move_id'):
                        if line.get('move_type') in ('out_invoice', 'out_refund'):
                            invoice = AccountMoveLine.browse(line.get('id'))
                            debit = -line.get('amount_residual') if line.get('amount_residual') < 0 else 0
                            credit = line.get('amount_residual') if line.get('amount_residual') > 0 else 0
                            amt_curr = -line.get('amount_currency') if line.get('amount_currency') else (debit - credit)
                            receivable_line = {
                                'account_id': invoice.account_id.id,
                                'partner_id': invoice.partner_id.id,
                                'name': invoice.name,
                                'debit': debit,
                                'credit': credit,
                                'currency_id': line_curr,
                                'amount_currency': amt_curr,
                            }
                            line_vals.append((0, 0, receivable_line))
                            Invoices += invoice
                        elif line.get('move_type') in ('in_invoice', 'in_refund'):
                            bill = AccountMoveLine.browse(line.get('id'))
                            debit = -line.get('amount_residual') if line.get('amount_residual') < 0 else 0
                            credit = line.get('amount_residual') if line.get('amount_residual') > 0 else 0
                            amt_curr = -line.get('amount_currency') if line.get('amount_currency') else (debit - credit)
                            payable_line = {
                                'account_id': bill.account_id.id,
                                'partner_id': bill.partner_id.id,
                                'name': bill.name,
                                'debit': debit,
                                'credit': credit,
                                'currency_id': line_curr,
                                'amount_currency': amt_curr,
                            }
                            line_vals.append((0, 0, payable_line))
                            Bills += bill
                        elif line.get('move_type') == 'entry':
                            payment = AccountMoveLine.browse(line.get('id'))
                            debit = -line.get('amount_residual') if line.get('amount_residual') < 0 else 0
                            credit = line.get('amount_residual') if line.get('amount_residual') > 0 else 0
                            amt_curr = -line.get('amount_currency') if line.get('amount_currency') else (debit - credit)
                            payment_line = {
                                'account_id': payment.account_id.id,
                                'partner_id': payment.partner_id.id,
                                'name': payment.name,
                                'debit': debit,
                                'credit': credit,
                                'currency_id': line_curr,
                                'amount_currency': amt_curr,
                            }
                            line_vals.append((0, 0, payment_line))
                            Payments += payment
                            p_rec = payment.payment_id or payment.move_id.origin_payment_id
                            if p_rec:
                                batch_payment_list.append(p_rec.id)

                    else:
                        amount_residual = line.get('amount_residual', 0)
                        amount_formatted = line.get('amount_formatted', "$0")
                        debit = abs(amount_residual) if amount_residual < 0 else 0
                        credit = abs(amount_residual) if amount_residual > 0 else 0
                        amt_curr = -line.get('amount_currency') if line.get('amount_currency') else (debit - credit)
                        partner_line_vals = {
                            'account_id': line.get('account_id', False),
                            'partner_id': line.get('partner_id', False),
                            'name': f'{OPEN_BALANCE_LINE_NAME} of {amount_formatted}',
                            'debit': debit,
                            'credit': credit,
                            'currency_id': line_curr,
                            'amount_currency': amt_curr,
                        }
                        partner_lines.append((0, 0, partner_line_vals))

                counter_part_line_ids = []
                for line in counter_part_lines:
                    amount_residual = line.get('amount_residual', 0)
                    amount_currency = -line.get('amount_currency', 0)
                    partner = line.get('partner_id', False)
                    partner_id = partner[0] if isinstance(partner, (list, tuple)) else (partner or False)
                    currency = line.get('currency_id', False)
                    currency_id = currency[0] if isinstance(currency, (list, tuple)) else (currency or self.env.company.currency_id.id)
                    account = line.get('account_id', False)
                    account_id = account[0] if isinstance(account, (list, tuple)) else (account or False)
                    counter_part_line_vals = {
                        'account_id': account_id,
                        'partner_id': partner_id,
                        'name': line.get('payment_ref', '') or line.get('journal_label') or '',
                        'debit': -amount_residual if amount_residual < 0 else 0,
                        'credit': amount_residual if amount_residual > 0 else 0,
                        'currency_id': currency_id,
                        'amount_currency': amount_currency if amount_currency != 0 else -amount_residual,
                        'reconcile_model_id': line.get('reconcile_model_id', False),
                    }
                    counter_part_line_ids.append((0, 0, counter_part_line_vals))

                self.move_id.with_context(
                    # Cyllo 19 forbids modifying `line_ids` on a posted move
                    # unless this context flag is set.
                    skip_readonly_check=True,
                    skip_account_move_synchronization=True,
                    force_delete=True,
                    skip_invoice_sync=True,
                ).write({
                    'line_ids': unwanted_lines + line_vals + partner_lines + counter_part_line_ids
                })

                def _reconcile_each_with_its_own_counterpart(matched_lines):
                    """Reconcile each line in `matched_lines` (an invoice,
                    bill, or payment's own move line) only against the one
                    bank-side counterpart line created for it above (same
                    account, same name - name is this document's own
                    unique reference, e.g. invoice.name), never pooled with
                    any OTHER invoice/bill/payment that happens to share the
                    same receivable/payable account.

                    Pooling every line on an account together (the previous
                    approach) lets Cyllo's generic reconcile() net them using
                    its own FIFO-style matching instead of the pairing this
                    method actually intends - with two invoices on the same
                    account, that can match one invoice against the other's
                    counterpart line, split amounts across both, and paper
                    over the resulting gap with an automatic "exchange rate
                    difference" entry instead of leaving a real residual -
                    silently keeping an edited/reduced invoice match fully
                    "Paid" instead of "Partial".
                    """
                    for matched_line in matched_lines:
                        counterpart = self.move_id.line_ids.filtered(
                            lambda l: l.account_id == matched_line.account_id
                            and l.name == matched_line.name
                            and not l.reconciled
                        )
                        if counterpart:
                            (matched_line + counterpart).reconcile()

                if Invoices:
                    _reconcile_each_with_its_own_counterpart(Invoices)
                    Invoices.mapped('move_id')._compute_payment_state()
                if Bills:
                    _reconcile_each_with_its_own_counterpart(Bills)
                    Bills.mapped('move_id')._compute_payment_state()
                if Payments:
                    _reconcile_each_with_its_own_counterpart(Payments)

                    batch_payments = self.env['batch.payment'].search([
                        ('payment_ids', 'in', batch_payment_list),
                        ('state', '=', 'confirm')
                    ])
                    if not batch_payments and Payments:
                        p_moves = Payments.mapped('move_id')
                        batch_payments = self.env['batch.payment'].search([
                            '|',
                            ('payment_ids.move_id', 'in', p_moves.ids),
                            ('payment_ids.move_id.line_ids', 'in', Payments.ids),
                            ('state', '=', 'confirm')
                        ])
                    if not batch_payments and self.payment_ref:
                        batch_payments = self.env['batch.payment'].search([
                            ('name', '=', self.payment_ref.strip()),
                            ('state', '=', 'confirm')
                        ])
                    if batch_payments:
                        batch_payments.write({'state': 'reconciled'})

                    all_payments = self.env['account.payment']
                    if batch_payments:
                        all_payments |= batch_payments.mapped('payment_ids')
                    if batch_payment_list:
                        all_payments |= self.env['account.payment'].browse(batch_payment_list)
                    for pay_line in Payments:
                        p_rec = pay_line.payment_id or pay_line.move_id.origin_payment_id
                        if p_rec:
                            all_payments |= p_rec

                    for pay in all_payments:
                        if hasattr(pay, '_reconcile_with_invoices'):
                            pay._reconcile_with_invoices()

                    for pay in all_payments:
                        pay.write({'state': 'reconciled'})
                    all_payments._compute_state()
                    all_payments._compute_reconciliation_status()
                    related_invoices = all_payments.mapped('reconciled_invoice_ids')
                    if hasattr(all_payments, 'sale_id'):
                        related_invoices |= all_payments.mapped('sale_id.invoice_ids')
                    if hasattr(all_payments, 'purchase_id'):
                        related_invoices |= all_payments.mapped('purchase_id.invoice_ids')
                    if related_invoices:
                        related_invoices._compute_payment_state()

                    if 'account.pdc.payment' in self.env:
                        pdc_payments = Payments.mapped('move_id.pdc_payment_id')
                        pdc_payments |= self.env['account.pdc.payment'].search([
                            ('move_id', 'in', Payments.mapped('move_id').ids)
                        ])
                        for pdc in pdc_payments:
                            pdc.write({'payment_status': 'posted'})
                            pdc_invoices = pdc.reconciled_invoice_ids | pdc.reconciled_bill_ids
                            if pdc_invoices:
                                pdc_invoices._compute_payment_state()

                # ==== Update Statement Line Status ====
                if self.move_id.state == 'posted':
                    self.is_reconciled = True
                if line_ids or counter_part_lines:
                    self.write({
                        'reconcile_data_json': {
                            'line_ids': line_ids,
                            'counter_part_lines': counter_part_lines,
                        }
                    })

                return self.id
        except Exception as e:
            _logger.error("Failed to validate transaction: %s", e)
            raise ValidationError(_("Transaction validation failed: %s") % e) from e

    def _get_counterpart_line_vals(self, line, model, partner, amount, payment_ref, move_id,
                                   is_counterpart=True):
        """
        Generate counterpart line values based on the provided parameters.

        :param line: The line from the reconcile model.
        :param model: The reconcile model.
        :param partner: The partner associated with the transaction.
        :param amount: The amount of the transaction.
        :param payment_ref: The payment reference.
        :param move_id: The move ID associated with the transaction.
        :param is_counterpart: Boolean indicating if this is a counterpart entry.
        :return: A list of dictionaries containing the counterpart line values.
        """
        tax_amount = 0.0
        counterpart_amount = 0.0
        reference = self.payment_ref
        tax_rate = sum(line.tax_ids.mapped('amount')) / 100

        if line.amount_type == 'fixed':
            # `amount_string` on a Fixed write-off line is an unsigned
            # magnitude ("book 25 to Bank Fees"), but every consumer of these
            # vals reads `amount_residual` as signed in the same direction as
            # the transaction it settles. Without taking the sign from the
            # amount being settled, a Fixed write-off on a money-OUT
            # transaction points the wrong way: it widens the gap instead of
            # closing it. That made an Automated model with a Fixed line do
            # nothing at all on any outgoing transaction - the automatic path's
            # "does this write-off actually settle anything?" guard
            # (_auto_reconcile_write_off_entries) rejects a write-off pointing
            # the wrong way, and that rejection is silent. The manual button
            # was wrong too, just visibly so: a 25 bank charge was booked as a
            # *credit* to the expense account and 50 parked as an Open Balance.
            # `percentage`/`percentage_st_line` already inherit the sign from
            # `amount`, and `regex` applies it explicitly - so Fixed was the
            # only amount type that didn't. A deliberately negative
            # `amount_string` still means "the other way round", exactly as a
            # negative percentage does.
            counterpart_amount = float(line.amount_string)
            if (amount if amount else self.amount) < 0:
                counterpart_amount = -counterpart_amount
        elif line.amount_type in ('percentage', 'percentage_st_line'):
            counterpart_amount = (amount * float(line.amount_string) / 100)
        elif line.amount_type == 'regex':
            match = re.search(line.amount_string, payment_ref)
            if match:
                sign = 1 if amount > 0.0 else -1
                # Cyllo 19 removed `decimal_separator` from account.reconcile.model;
                # fall back to the standard '.' decimal separator.
                model_decimal_separator = '.'
                decimal_separator = re.escape(model_decimal_separator)  # Escape special characters
                try:
                    # Extract the matched group if available, else use the full match
                    extracted_text = match.group(1) if match.lastindex else match.group(0)

                    # Find a numeric pattern with optional decimal separators
                    number_match = re.search(rf"\d+{decimal_separator}?\d*", extracted_text)

                    if number_match:
                        extracted_balance = float(
                            number_match.group().replace(model_decimal_separator, '.'))
                        counterpart_amount = extracted_balance * sign
                    else:
                        counterpart_amount = 0.0
                except ValueError:
                    counterpart_amount = 0.0
            else:
                counterpart_amount = 0.0

        if counterpart_amount != 0:
            amount_before_tax = counterpart_amount
            counterpart_amount /= (1 + tax_rate)
            analytic_names = []
            if line.analytic_distribution:
                for analytic_id, percentage in line.analytic_distribution.items():
                    analytic_account = self.env['account.analytic.account'].browse(int(analytic_id))
                    analytic_names.append(f"{analytic_account.name}")
            analytic_display = ", ".join(analytic_names) if analytic_names else ""
            counterpart_entries = [{
                'counterpart_id': line.id,
                'account_id': [line.account_id.id,
                               f"{line.account_id.code} {line.account_id.name}"],
                'journal_label': line.label,
                'payment_ref': reference,
                'amount_residual': round(counterpart_amount, 2),
                'amount_before_tax': amount_before_tax,
                'tax_amount': tax_amount,
                'partner_id': [partner.id if partner else False,
                               partner.name if partner else False],
                'analytic': analytic_display,
                'is_counterpart': is_counterpart,
                'move_id': move_id.id,
                'tax_ids': self.env['account.tax'].search_read([('id', 'in', line.tax_ids.ids)],
                                                               ["name"]),
                'reconcile_model_id': model.id,
            }]

            for tax in line.tax_ids:
                tax_amount = counterpart_amount * (tax.amount / 100)
                tax_account = tax.invoice_repartition_line_ids.filtered(
                    lambda r: r.repartition_type == 'tax' and r.account_id
                ).mapped('account_id')
                counterpart_entries.append({
                    'counterpart_id': line.id,
                    'tax_id': tax.id,
                    'account_id': [tax_account.id,
                                   f"{tax_account.code} {tax_account.name}"] if tax_account else [
                        line.account_id.id, f"{line.account_id.code} {line.account_id.name}"],
                    'payment_ref': reference,
                    'amount_residual': round(tax_amount, 2),
                    'partner_id': [partner.id if partner else False,
                                   partner.name if partner else False],
                    'tax_rate': tax_rate * 100,
                    'tax_amount': tax.amount,
                    'is_counterpart': is_counterpart,
                    'move_id': move_id.id,
                    'reconcile_model_id': model.id,
                })
            return counterpart_entries
        return []

    def update_statement_line_fields(self, fields_data):
        """Method to update bank statement line record field through manual operation."""
        partner_data = fields_data.get('partner_id', [])
        if partner_data:
            partner_id = partner_data[0]
            if partner_id:
                self.write({
                    'partner_id': partner_id
                })
        else:
            self.write(fields_data)

    def _get_current_reconcile_state(self):
        """Return the (line_ids, counter_part_lines) already committed on this
        statement line by a previous call to ``validate_transaction``, so a new
        interactive action can be merged with them before immediately
        re-committing. Every button of the reconciliation screen calls this
        first: there is no separate "Validate" step, each action commits on
        its own.
        """
        self.ensure_one()
        data = self.reconcile_data_json or {}
        return list(data.get('line_ids') or []), list(data.get('counter_part_lines') or [])

    def _get_remaining_amount(self, line_ids, counter_part_lines):
        """Return how much of this statement line's amount (in its own
        currency) is not yet covered by the given already-matched lines."""
        self.ensure_one()
        already_matched = sum(line.get('amount_residual', 0) for line in line_ids)
        already_matched += sum(line.get('amount_residual', 0) for line in counter_part_lines)
        bank_amount = self.amount / self.currency_rate if self.currency_rate else self.amount
        return bank_amount - already_matched

    def _compute_match_exchange_difference(self, line):
        """Return the currency-rate gap for one already-committed
        ``line_ids`` entry (a matched invoice/bill/payment slice): the
        difference between what its foreign-currency face value
        (``amount_currency``, booked at that document's own historical
        rate - amount_residual * the rate frozen when it was matched, see
        action_apply_open_items/action_validate_bank_bank_statement_line)
        is worth revalued at the best available current rate, versus the
        company-currency amount actually used to match it
        (``amount_residual``). Always 0 for a document already in company
        currency - there is no "rate" to have moved.

        Works the same whether the slice is a full or partial settlement:
        amount_currency / amount_residual recovers that document's own
        frozen rate for exactly this slice, so there's no need to compare
        against the document's live total residual (which, mid-edit,
        wouldn't reliably reflect whether this was a full settlement
        anyway - validate_transaction always frees the document back up
        before re-matching it).
        """
        self.ensure_one()
        move_currency = line.get('currency_id')
        move_currency_id = move_currency[0] if isinstance(move_currency, (list, tuple)) else move_currency
        if not move_currency_id or move_currency_id == self.company_currency_id.id:
            return 0.0

        used_amount = line.get('amount_residual') or 0
        amount_currency = line.get('amount_currency') or 0
        if not used_amount or not amount_currency:
            return 0.0

        if (self.foreign_currency_id and self.foreign_currency_id.id == move_currency_id
                and self.foreign_currency_rate):
            # The bank transaction itself was recorded in this same
            # foreign currency: use ITS OWN frozen rate, tied to this
            # specific transaction/date, rather than today's market rate.
            currency_rate = self.foreign_currency_rate
        else:
            # No foreign-currency information on the bank side - the
            # common case of a foreign invoice settled through a plain
            # home-currency bank account. The best available estimate of
            # what was actually received is today's rate for that
            # currency.
            currency_rate = self.env['res.currency'].browse(move_currency_id).rate
        if not currency_rate:
            return 0.0

        amount_at_current_rate = round(amount_currency / currency_rate, 2)
        return round(amount_at_current_rate - round(used_amount, 2), 2)

    def _compute_total_exchange_difference(self, line_ids):
        """Sum of _compute_match_exchange_difference over every matched
        line_ids entry - the portion of an unmatched remainder (see
        _book_remaining_open_balance) attributable to currency-rate
        movement rather than a genuine unmatched business amount."""
        return sum(self._compute_match_exchange_difference(line) for line in line_ids)

    def _drop_exchange_difference_line(self, counter_part_lines):
        """Drop any previously auto-booked exchange-difference entry (see
        _book_remaining_open_balance) from counter_part_lines, mirroring
        _drop_open_balance_line - it's recomputed from scratch every time
        rather than left stale."""
        return [line for line in counter_part_lines if not line.get('is_exchange_difference')]

    def _drop_open_balance_line(self, counter_part_lines):
        """Drop any previously auto-booked open-balance entry (see
        _book_remaining_open_balance) from counter_part_lines.

        Every action that applies a *new* match against this statement
        line's remaining amount (Set Account/Receivable/Payable, Reconcile,
        a reconcile model, a batch payment) calls this first: an existing
        open-balance line isn't a real match, just a placeholder parking
        whatever used to be left over, so it must not be treated as
        already-settled - otherwise the transaction would look fully
        matched and none of those actions would have anything left to
        apply. Row-level edit/delete (action_edit_other_line/
        action_remove_other_line) deliberately do NOT call this: they
        index into the real, unstripped list.
        """
        return [line for line in counter_part_lines if not line.get('is_open_balance')]

    def _auto_reconcile_write_off_entries(self, line_ids, counter_part_lines, models=None):
        """Return the counterpart line(s) an Automated reconcile model should
        book against whatever this statement line hasn't matched yet - or an
        empty list when no model applies.

        A model marked Automated (``trigger == 'auto_reconcile'``) is meant to
        book its write-off without anyone clicking its button, so it gets the
        remainder before ``_book_remaining_open_balance`` parks that money on
        the partner's receivable/payable as an open balance. Without this, a
        transaction that is a little larger than the invoice it pays (150
        against a 140 invoice, with a "fixed 10" Automated model) still ended
        up showing a 10 Open Balance line, because nothing between the invoice
        match and the open balance ever consulted the model.

        The entries themselves come from ``button_counterpart_entries`` - the
        exact same values the model's own suggestion button produces - so this
        only changes *when* a model is applied, never what it books.

        Two guards keep it from making a transaction worse than leaving the
        remainder open:

        * a model already represented in ``counter_part_lines`` is skipped, so
          re-running this (every interactive action re-books the remainder) is
          idempotent and never stacks the same write-off twice;
        * a write-off is only taken when it points the same way as the
          remainder and doesn't overshoot it. A "fixed" amount is always
          positive as ``_get_counterpart_line_vals`` computes it, so on a
          money-out transaction it would otherwise widen the gap it was
          supposed to close rather than settle it.
        """
        self.ensure_one()
        remaining = self._get_remaining_amount(line_ids, counter_part_lines)
        if abs(remaining) < TOLERANCE:
            return []
        already_applied = {line.get('reconcile_model_id') for line in counter_part_lines
                           if line.get('reconcile_model_id')}
        if models is None:
            models = self.env['account.reconcile.model'].search(
                self._reconcile_model_domain(
                    ['&', ('trigger', '=', 'auto_reconcile'), ('line_ids', '!=', False),
                     '|', ('match_journal_ids', '=', False),
                     ('match_journal_ids', 'in', self.journal_id.id)]),
                order='sequence ASC')

            def _has_own_condition(model):
                return bool(model.match_amount or model.match_label or model.match_partner_ids
                            or model.match_journal_ids)

            # Same ordering rule as get_match_invoice: a model that actually
            # says something about what it's for is tried before a catch-all.
            specific_models = models.filtered(_has_own_condition)
            models = specific_models + (models - specific_models)
        for model in models:
            if model.id in already_applied:
                continue
            if not self.check_reconcile_statement_condition(model):
                continue
            entries = self.button_counterpart_entries(model.id)
            if not entries:
                continue
            booked = sum(entry.get('amount_residual', 0) for entry in entries)
            if booked * remaining <= 0 or abs(booked) > abs(remaining) + TOLERANCE:
                continue
            return entries
        return []

    def _get_partner_reconcile_account(self, use_payable):
        """Return the statement partner's payable (``use_payable``) or
        receivable account, refusing to hand back one that cannot legally
        carry a journal item.

        An archived account still reads back normally from the partner's
        property field, and nothing downstream would catch it either:
        ``validate_transaction`` writes ``line_ids`` on an already-posted
        move, which skips both ``account.move.line.write``'s archived-account
        check and the ``_post()`` constraint
        (``_check_constrains_account_id_journal_id``) that would otherwise
        raise. So the reconciliation has to be refused here, before it is
        built, or the money silently lands on the archived account.
        """
        self.ensure_one()
        partner = self.partner_id
        if not partner:
            raise ValidationError(_("Set a partner on the line first."))
        account = (partner.property_account_payable_id if use_payable
                   else partner.property_account_receivable_id)
        kind = _("Payable") if use_payable else _("Receivable")
        if not account:
            raise ValidationError(_(
                "%(partner)s has no %(kind)s account configured, so this "
                "transaction cannot be posted against it.",
                partner=partner.display_name, kind=kind))
        if not account.active:
            raise ValidationError(_(
                "The %(kind)s account %(account)s of %(partner)s is archived "
                "and cannot be reconciled against. Unarchive the account, or "
                "set a different %(kind)s account on the partner.",
                kind=kind, account=account.display_name,
                partner=partner.display_name))
        return account

    def _book_remaining_open_balance(self, line_ids, counter_part_lines):
        """Return counter_part_lines with whatever of the transaction
        isn't matched to anything booked away - split between the
        company's exchange gain/loss account (the portion attributable to
        currency-rate movement on a matched foreign-currency invoice/bill/
        payment, see _compute_total_exchange_difference) and the
        statement partner's receivable (money in) or payable (money out)
        account (whatever's left after that, a genuine unmatched business
        amount) - a no-op when nothing is left unmatched.

        Both kinds of entry a previous call already added (tagged
        ``is_exchange_difference`` / ``is_open_balance``) are dropped and
        recomputed from scratch rather than left in place and added to
        again, so repeating this several times in a row (e.g. dropping two
        matched invoices one after another) still leaves one consolidated
        line of each kind instead of one per action.

        Powers two cases where what's matched no longer adds up to the
        full transaction amount: reconciling against an invoice/bill
        smaller than the transaction (see action_apply_open_items), and
        dropping one of several already-matched invoices while keeping
        the others reconciled (see action_remove_other_line). Either way,
        whatever the gap turns out to be gets booked somewhere sensible
        instead of leaving the journal entry unbalanced.
        """
        self.ensure_one()
        counter_part_lines = self._drop_open_balance_line(counter_part_lines)
        counter_part_lines = self._drop_exchange_difference_line(counter_part_lines)
        remaining = self._get_remaining_amount(line_ids, counter_part_lines)
        if abs(remaining) < TOLERANCE:
            return counter_part_lines

        exchange_diff = self._compute_total_exchange_difference(line_ids)
        # Never let the FX estimate claim more than is actually left
        # unmatched, or flip its sign - it can only explain part (or all)
        # of the gap, never manufacture a bigger or opposite one.
        if remaining > 0:
            exchange_diff = min(max(exchange_diff, 0.0), remaining)
        else:
            exchange_diff = max(min(exchange_diff, 0.0), remaining)

        new_lines = list(counter_part_lines)
        if abs(exchange_diff) > TOLERANCE:
            exchange_account = (self.company_id.expense_currency_exchange_account_id
                                if exchange_diff < 0
                                else self.company_id.income_currency_exchange_account_id)
            if exchange_account:
                new_lines.append({
                    'account_id': [exchange_account.id, exchange_account.display_name],
                    # Kept out of translation deliberately, for a stable,
                    # recognizable label regardless of the current user's
                    # language (see EXCHANGE_DIFFERENCE_LINE_NAME) - not
                    # load-bearing for reconciliation itself, since this
                    # line's name will never equal any invoice/bill/
                    # payment's own name, so it's never picked up as
                    # anyone's counterpart (see validate_transaction's
                    # _reconcile_each_with_its_own_counterpart).
                    'payment_ref': f"{EXCHANGE_DIFFERENCE_LINE_NAME} "
                                   f"({format_amount(self.env, exchange_diff, self.currency_id)})",
                    'amount_residual': round(exchange_diff, 2),
                    'currency_id': self.currency_id.id,
                    'is_exchange_difference': True,
                })
            else:
                # No exchange account configured - fall back to treating
                # the whole gap as a genuine open balance below rather
                # than silently dropping the FX estimate.
                exchange_diff = 0.0

        open_balance = round(remaining - exchange_diff, 2)
        if abs(open_balance) < TOLERANCE:
            return new_lines
        if not self.partner_id:
            raise ValidationError(_(
                "%(amount)s of this transaction is not matched to anything. Set a "
                "partner on the line first so the remainder can be posted to their "
                "receivable/payable account.",
                amount=format_amount(self.env, open_balance, self.currency_id)))
        account = self._get_partner_reconcile_account(self.amount < 0)
        new_lines.append({
            'account_id': [account.id, f"{account.code} {account.name}"],
            'partner_id': [self.partner_id.id, self.partner_id.name],
            'payment_ref': f"{OPEN_BALANCE_LINE_NAME} ({format_amount(self.env, open_balance, self.currency_id)})",
            'amount_residual': open_balance,
            'currency_id': self.currency_id.id,
            'is_open_balance': True,
        })
        return new_lines

    def action_apply_account(self, account_id=False, use_partner_account=False, use_payable=False):
        """Book whatever is still open on this statement line against a
        single GL account and reconcile immediately.

        Powers the "Set Account" / "Receivable" / "Payable" actions: pass an
        explicit ``account_id`` for "Set Account", or ``use_partner_account``
        (with ``use_payable`` to pick the payable instead of the receivable
        account) for the one-click "Receivable"/"Payable" shortcuts.
        """
        self.ensure_one()
        if use_partner_account:
            account = self._get_partner_reconcile_account(use_payable)
        else:
            if not account_id:
                raise ValidationError(_("No account to reconcile the remaining amount against."))
            account = self.env['account.account'].browse(account_id).exists()
            if not account:
                raise ValidationError(_("No account to reconcile the remaining amount against."))
            # "Set Account" hides archived accounts, but the id still arrives
            # from the client - don't trust it to have been filtered.
            if not account.active:
                raise ValidationError(_(
                    "The account %(account)s is archived and cannot be "
                    "reconciled against. Unarchive it, or pick a different "
                    "account.", account=account.display_name))

        line_ids, counter_part_lines = self._get_current_reconcile_state()
        counter_part_lines = self._drop_open_balance_line(counter_part_lines)
        remaining = self._get_remaining_amount(line_ids, counter_part_lines)
        if abs(remaining) < TOLERANCE:
            raise ValidationError(_("This statement line is already fully matched."))

        counter_part_lines = counter_part_lines + [{
            'account_id': [account.id, f"{account.code} {account.name}"],
            'partner_id': [self.partner_id.id, self.partner_id.name] if self.partner_id else False,
            'payment_ref': self.payment_ref,
            'amount_residual': round(remaining, 2),
            'currency_id': self.currency_id.id,
        }]
        return self.validate_transaction(line_ids, counter_part_lines)

    def action_apply_open_items(self, move_line_ids):
        """Match this statement line against user-picked open account.move.line
        records (invoices, bills, existing payments...) and reconcile
        immediately. Powers the "Reconcile" search-dialog action."""
        self.ensure_one()
        line_ids, counter_part_lines = self._get_current_reconcile_state()
        counter_part_lines = self._drop_open_balance_line(counter_part_lines)
        remaining = self._get_remaining_amount(line_ids, counter_part_lines)
        statement_amount = self.amount / self.currency_rate if self.currency_rate else self.amount

        picked_lines = self.env['account.move.line'].browse(move_line_ids).read(
            self._get_move_line_read_fields)
        for move in picked_lines:
            if abs(remaining) < TOLERANCE:
                break
            line_amount = move.get('amount_residual', 0)
            if abs(remaining) >= abs(line_amount):
                used_amount = line_amount
            elif statement_amount > 0:
                used_amount = remaining if line_amount > 0 else -remaining
            else:
                used_amount = remaining if line_amount < 0 else -remaining

            currency_rate = move.get('currency_rate', 1)
            move_id_val = move.get('move_id', False)
            move_id_name = move_id_val[1] if isinstance(move_id_val, (list, tuple)) and len(move_id_val) > 1 else ''

            # Keep account_id/partner_id/move_id as the [id, display_name]
            # tuples .read() already returned: validate_transaction() unwraps
            # them itself, and the reconciliation screen uses the names to
            # display what each line matched against.
            line_ids = line_ids + [{
                'id': move.get('id'),
                'account_id': move.get('account_id'),
                'amount_residual': used_amount,
                'move_id': move_id_val,
                'partner_id': move.get('partner_id'),
                'name': move_id_name,
                'move_type': move.get('move_type', ''),
                'currency_id': move.get('currency_id'),
                'amount_currency': used_amount * currency_rate,
            }]
            remaining -= used_amount

        # The transaction may be larger than what was just picked (e.g. an
        # invoice fully paid off with money left over, or a rate move
        # between the invoice's own booking date and today): give an
        # Automated reconcile model first claim on that leftover, then split
        # whatever it didn't take between the exchange gain/loss account and
        # the partner's receivable/payable account instead of leaving the
        # journal entry unbalanced (see _book_remaining_open_balance).
        counter_part_lines = counter_part_lines + self._auto_reconcile_write_off_entries(
            line_ids, counter_part_lines)
        counter_part_lines = self._book_remaining_open_balance(line_ids, counter_part_lines)
        return self.validate_transaction(line_ids, counter_part_lines)

    def action_apply_reconcile_model(self, model_id):
        """Apply a reconcile model's write-off line(s) to the remaining
        balance and reconcile immediately. Powers the reconcile-model
        suggestion buttons (no more "stage it, then click Validate")."""
        self.ensure_one()
        new_entries = self.button_counterpart_entries(model_id)
        if not new_entries:
            return False
        line_ids, counter_part_lines = self._get_current_reconcile_state()
        counter_part_lines = self._drop_open_balance_line(counter_part_lines) + new_entries
        counter_part_lines = self._book_remaining_open_balance(line_ids, counter_part_lines)
        return self.validate_transaction(line_ids, counter_part_lines)

    def action_apply_batch_payment(self, batch_payment_id):
        """Match this statement line against a batch payment's adjusted move
        lines and reconcile immediately. Powers the "Batch Payment" action."""
        self.ensure_one()
        batch = self.env['batch.payment'].browse(batch_payment_id)
        adjusted_lines = batch.get_batch_reconcile_move_lines()
        if not adjusted_lines:
            return False
        line_ids, counter_part_lines = self._get_current_reconcile_state()
        counter_part_lines = self._drop_open_balance_line(counter_part_lines)
        line_ids = line_ids + adjusted_lines
        counter_part_lines = self._book_remaining_open_balance(line_ids, counter_part_lines)
        return self.validate_transaction(line_ids, counter_part_lines)

    def action_edit_other_line(self, kind, index, vals):
        """Edit one already-committed counterpart/other line in place and
        re-commit immediately. ``kind`` is 'line_ids' or 'counter_part_lines',
        ``index`` its position in that list (as returned by
        ``_get_current_reconcile_state``).

        Editing a 'line_ids' row's amount (a matched invoice/bill/payment -
        the edit dialog only allows its amount to change, not its account or
        partner) doesn't need to land on the exact previous total: whatever
        it leaves unmatched is parked as an open-balance line, the same way
        dropping one of several matched invoices is (see
        action_remove_other_line), instead of requiring the edit to keep the
        entry balanced on its own.

        A 'line_ids' row's stored amount_currency is always a fixed
        multiple of its amount_residual (amount_residual * the invoice's
        own currency_rate at the time it was matched - see
        action_apply_open_items). Reducing amount_residual alone without
        scaling amount_currency down the same way leaves a line claiming
        "the full foreign-currency amount, at less local-currency value" -
        Cyllo reads that as a currency-rate mismatch, not a partial
        payment, and silently books the gap as an automatic exchange-rate
        difference instead of leaving a genuine open balance. Scaling both
        together keeps the edit a clean partial match in both currencies.
        """
        self.ensure_one()
        line_ids, counter_part_lines = self._get_current_reconcile_state()
        target = line_ids if kind == 'line_ids' else counter_part_lines
        if 0 <= index < len(target):
            old = target[index]
            if kind == 'line_ids' and 'amount_residual' in vals and 'amount_currency' not in vals:
                old_residual = old.get('amount_residual') or 0
                if old_residual:
                    scale = vals['amount_residual'] / old_residual
                    vals = {**vals, 'amount_currency': round((old.get('amount_currency') or 0) * scale, 2)}
            target[index] = {**old, **vals}
        if kind == 'line_ids':
            counter_part_lines = self._drop_open_balance_line(counter_part_lines)
            counter_part_lines = self._book_remaining_open_balance(line_ids, counter_part_lines)
        return self.validate_transaction(line_ids, counter_part_lines)

    def action_remove_other_line(self, kind, index):
        """Drop one already-committed counterpart/other line and re-commit
        immediately. See ``action_edit_other_line``.

        Dropping one of several matched invoices/bills unreconciles just
        that one (validate_transaction rebuilds the move from scratch, so
        the deleted invoice's own line simply isn't re-reconciled) while
        the others stay matched - whatever amount that invoice used to
        cover is parked on the partner's receivable/payable account
        instead of leaving the entry unbalanced.
        """
        self.ensure_one()
        line_ids, counter_part_lines = self._get_current_reconcile_state()
        target = line_ids if kind == 'line_ids' else counter_part_lines
        if 0 <= index < len(target):
            del target[index]
        counter_part_lines = self._book_remaining_open_balance(line_ids, counter_part_lines)
        return self.validate_transaction(line_ids, counter_part_lines)

    @api.model
    def get_available_reconcile_model_per_statement_line(self, statement_line_ids):
        """Return, for each given statement line id, the manual-trigger
        reconcile models whose match conditions it satisfies - the
        suggestion buttons shown on its card."""
        lines = self.browse(statement_line_ids)
        models = self.env['account.reconcile.model'].search(
            [('trigger', '=', 'manual')], order='sequence')
        result = {}
        for line in lines:
            # These lines can span companies, so the company scoping has to
            # happen per line rather than in the search above.
            applicable = models.filtered(
                lambda model: model.company_id == line.company_id
                and line.check_reconcile_statement_condition(model))
            result[line.id] = [{'id': model.id, 'display_name': model.name} for model in applicable]
        return result

    def action_validate_bank_bank_statement_line(self):
        """Method to get matching lines for statement and validate.

        Each line is attempted on its own savepoint: one transaction that
        cannot be auto-reconciled - a partner whose receivable/payable
        account has been archived, say (see
        _get_partner_reconcile_account) - is logged and skipped, instead of
        aborting the rest of the batch and rolling back the lines already
        reconciled ahead of it.
        """
        for line in self:
            try:
                with self.env.cr.savepoint():
                    matching_moves, model = line.get_match_invoice()
                    if not matching_moves:
                        continue
                    if model:
                        # The match came from a *configured* reconcile model
                        # (get_match_invoice's "Primary" pass): only apply it
                        # automatically if that model opted into that - Cyllo 19
                        # replaced the `auto_reconcile` boolean with the
                        # `trigger` selection ('manual' / 'auto_reconcile').
                        model_record = self.env['account.reconcile.model'].browse(
                            model if isinstance(model, int) else getattr(model, 'id', False))
                        if not model_record or model_record.trigger != 'auto_reconcile':
                            continue
                        # What matched is the model's own write-off line(s), not
                        # a set of open invoices, so apply it through exactly the
                        # same path as that model's own suggestion button: it
                        # books whatever the write-off doesn't cover to the
                        # open-balance / exchange-difference accounts before
                        # committing. The generic accumulation loop below cannot
                        # serve this case - it requires the matched lines to add
                        # up to the full transaction amount and bails out
                        # otherwise, so an Automated model whose write-off only
                        # covers part of the transaction (a fixed fee booked
                        # against a larger payment, say) applied nothing at all.
                        #
                        # Gated on the same checks as every other automatic
                        # application of a model (see
                        # _auto_reconcile_write_off_entries): applying a write-off
                        # that points the wrong way would leave the transaction
                        # further from settled than doing nothing at all, and
                        # nobody asked for it here - unlike the button, which is
                        # someone explicitly saying "book this one anyway".
                        if not line._auto_reconcile_write_off_entries(
                                [], [], models=model_record):
                            continue
                        line.action_apply_reconcile_model(model_record.id)
                        continue
                    # else: a direct payment-reference/invoice-name match with
                    # no specific reconcile model involved (get_match_invoice's
                    # "Fallback" pass) - this mirrors Cyllo Enterprise's own
                    # bank-reconciliation auto-matching, where recognizing a
                    # statement's payment reference against an open invoice's
                    # own name/reference is an unconditional, built-in fast
                    # path, never gated behind any reconcile model's trigger.
                    # (Previously `if not matching_moves or not model: continue`
                    # discarded this case outright, so an exact payment-
                    # reference-to-invoice-name match with a matching amount
                    # never actually got auto-reconciled on create.)
                    move_lines = []
                    counterpart_lines = []
                    statement_amount = line.amount
                    total_amount = 0
                    for move in matching_moves:
                        date = move.get('date', False)
                        if date and hasattr(date, 'isoformat'):
                            move.update({
                                'date': date.isoformat()
                            })

                        if move.get('id', False):
                            remaining_amount = statement_amount - total_amount
                            line_amount = move.get('amount_residual', 0)
                            curr_id_raw = move.get('currency_id', False)
                            curr_id = curr_id_raw[0] if isinstance(curr_id_raw, (list, tuple)) else (curr_id_raw or self.env.company.currency_id.id)
                            currency_id = self.env['res.currency'].browse(curr_id)
                            currency_rate = move.get('currency_rate', 1)

                            if abs(remaining_amount) >= abs(line_amount):
                                used_amount = line_amount
                            else:
                                if statement_amount > 0:
                                    used_amount = remaining_amount if line_amount > 0 else -remaining_amount
                                else:
                                    used_amount = remaining_amount if line_amount < 0 else -remaining_amount

                            move_id_val = move.get('move_id', False)
                            move_id_id = move_id_val[0] if isinstance(move_id_val, (list, tuple)) else (move_id_val or False)
                            move_id_name = move_id_val[1] if isinstance(move_id_val, (list, tuple)) and len(move_id_val) > 1 else (move.get('name') or '')
                            partner_id_val = move.get('partner_id', False)
                            account_id_val = move.get('account_id', False)
                            foreign_curr = move.get('foreign_currency_id', False)
                            foreign_curr_id = foreign_curr[0] if isinstance(foreign_curr, (list, tuple)) else (foreign_curr or False)

                            move_lines.append({
                                'id': move.get('id', False),
                                # Keep account_id/partner_id as the [id,
                                # display_name] tuples .read() already
                                # returned - same convention as
                                # action_apply_open_items. validate_transaction
                                # never reads these back for the actual GL
                                # posting (it re-browses the invoice/bill/
                                # payment line directly instead), so they're
                                # only ever used for the reconciliation
                                # screen's own Account/Partner columns - which
                                # need the display name, not just the id.
                                'account_id': account_id_val,
                                'amount_residual': used_amount,
                                'move_id': move_id_id,
                                'partner_id': partner_id_val,
                                'name': move_id_name,
                                'move_type': move.get('move_type', ''),
                                'amount_formatted': format_amount(
                                    self.env,
                                    used_amount,
                                    currency_id
                                ),
                                'foreign_currency_id': foreign_curr_id,
                                'currency_id': currency_id.id if hasattr(currency_id, 'id') else currency_id,
                                'amount_currency': used_amount * currency_rate,
                            })
                            move.update({
                                'amount_residual': used_amount
                            })
                            total_amount += used_amount

                            if abs(total_amount - statement_amount) < TOLERANCE:
                                break

                        else:
                            remaining_amount = statement_amount - total_amount
                            line_amount = move.get('amount_residual', 0)

                            if abs(remaining_amount) >= abs(line_amount):
                                used_amount = line_amount
                            else:
                                used_amount = remaining_amount

                            counterpart_lines.append({
                                'counterpart_id': move.get('counterpart_id', False),
                                'account_id': move.get('account_id', []),
                                'journal_label': move.get('journal_label', ''),
                                'payment_ref': move.get('payment_ref', ''),
                                'amount_residual': used_amount,
                                'amount_before_tax': move.get('amount_before_tax', 0),
                                'tax_amount': move.get('tax_amount', 0),
                                'partner_id': move.get('partner_id', []),
                                'analytic': move.get('analytic', ''),
                                'is_counterpart': move.get('is_counterpart', False),
                                'move_id': move.get('move_id', False),
                                'tax_ids': move.get('tax_ids', [])
                            })
                            move.update({
                                'amount_residual': used_amount
                            })
                            total_amount += used_amount

                            if abs(total_amount - statement_amount) < TOLERANCE:
                                break

                    # The matched invoice(s) may not cover the whole transaction.
                    # Let an Automated reconcile model book the difference before
                    # giving up on the line: a 150 transaction paying a 140
                    # invoice, with a "fixed 10" Automated model, settles itself
                    # instead of being abandoned here and left for someone to
                    # reconcile by hand.
                    auto_entries = line._auto_reconcile_write_off_entries(
                        move_lines, counterpart_lines)
                    if auto_entries:
                        counterpart_lines = counterpart_lines + auto_entries
                        total_amount += sum(entry.get('amount_residual', 0)
                                            for entry in auto_entries)

                    if abs(total_amount - statement_amount) > TOLERANCE:
                        _logger.warning(f"Amount mismatch for statement line {line.id}: "
                                        f"total={total_amount}, statement={statement_amount}")
                        continue

                    line.validate_transaction(move_lines, counterpart_lines)
            except Exception as e:
                _logger.error(
                    "Failed to validate statement line %s: %s", line.id, e)

    def cron_reconcile_bank_bank_statement_line(self):
        """Cron method to validate all reconciliable statements."""
        records = self.search([('is_reconciled', '=', False)])
        records.action_validate_bank_bank_statement_line()

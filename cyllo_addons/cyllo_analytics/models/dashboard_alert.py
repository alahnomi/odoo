# -*- coding: utf-8 -*-
#############################################################################
#
#    Cyllo Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cyllo(<https://www.cyllo.com>)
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
from odoo import models, fields, api, _
import logging
import ast
import json

_logger = logging.getLogger(__name__)


class DashboardAlertCondition(models.Model):
    """One condition row: which measure to watch, operator, and threshold."""
    _name = 'dashboard.alert.condition'
    _description = 'Dashboard Alert Condition'
    _order = 'sequence, id'

    alert_id = fields.Many2one('dashboard.alert', string='Alert', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)

    measure_alias = fields.Char(string='Measure Field (alias)', required=True,
                                help='SQL alias of the measure column in the query result')
    measure_label = fields.Char(string='Measure Label',
                                help='Human-readable label shown in the UI and notifications')

    condition = fields.Selection([
        ('gt', 'Greater Than'),
        ('lt', 'Less Than'),
        ('eq', 'Equals'),
        ('ge', 'Greater or Equal'),
        ('le', 'Less or Equal'),
    ], string='Condition', required=True, default='gt')

    value = fields.Float(string='Threshold Value', required=True)
    is_met = fields.Boolean(
        string='Condition Met Previously',
        default=False,
        help='Prevents repeat notifications until the condition resets below threshold.'
    )


class DashboardAlert(models.Model):
    _name = 'dashboard.alert'
    _description = 'Dashboard Alert'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Alert Name', required=True, copy=True)
    sheet_id = fields.Many2one('dashboard.sheet', string='Target Widget', required=True, ondelete='cascade', index=True)

    # ── Legacy single-condition fields (kept for backward compatibility) ──
    condition = fields.Selection([
        ('gt', 'Greater Than'),
        ('lt', 'Less Than'),
        ('eq', 'Equals'),
        ('ge', 'Greater or Equal'),
        ('le', 'Less or Equal'),
    ], string='Condition (legacy)', default='gt')
    value = fields.Float(string='Threshold Value (legacy)')

    # ── Multi-measure conditions ──
    condition_ids = fields.One2many(
        'dashboard.alert.condition', 'alert_id',
        string='Measure Conditions',
        help='Alert triggers when ANY of these conditions is met.'
    )

    # ── Dimension-level filter ──
    dimension_filter = fields.Boolean(
        string='Filter by Dimension Value',
        default=False,
        help='If enabled, only rows where the selected dimension equals the specified value are checked.'
    )
    dimension_alias = fields.Char(
        string='Dimension Field (alias)',
        help='SQL alias of the X-axis dimension column'
    )
    dimension_label = fields.Char(string='Dimension Label')
    dimension_value = fields.Char(
        string='Dimension Value to Watch',
        help='E.g. "Customer A" — only rows matching this dimension value are evaluated.'
    )

    user_id = fields.Many2one('res.users', string='Person to Notify',
                              default=lambda self: self.env.user, required=True)
    notify_user_ids = fields.Many2many('res.users', 'dashboard_alert_res_users_rel',
                                       'alert_id', 'user_id', string='Additional Recipients')

    trigger_model_id = fields.Many2one('ir.model', string='Trigger Model')
    last_run = fields.Datetime(string='Last Checked')
    is_condition_met = fields.Boolean(string='Condition Met Previously', default=False)
    send_email = fields.Boolean(string='Send Email', default=False)
    screen_notification = fields.Boolean(string='Show Screen Warning', default=True)


    automation_ids = fields.Many2many('base.automation', string='Automated Actions')
    pending_evaluation = fields.Boolean(
        copy=False,
        help="Set when data the alert watches changed and the alert is waiting "
             "for the queued-alerts cron to evaluate it.")

    _sheet_user_unique = models.Constraint(
        'unique(sheet_id, user_id)',
        "An alert for this chart already exists!",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('trigger_model_id') and vals.get('sheet_id'):
                sheet = self.env['dashboard.sheet'].browse(vals['sheet_id'])
                if sheet and sheet.table_ids:
                    main_table = sheet.table_ids.filtered(lambda x: not x.linked)
                    vals['trigger_model_id'] = main_table[0].model_id.id if main_table else sheet.table_ids[0].model_id.id
                elif sheet and sheet.query:
                    query_low = sheet.query.lower()
                    if any(x in query_low for x in ['sale_order', 'sale_order_line', 'sale_report']):
                        vals['trigger_model_id'] = self.env['ir.model']._get('sale.order').id
                    elif any(x in query_low for x in ['account_move', 'account_move_line', 'account_invoice']):
                        vals['trigger_model_id'] = self.env['ir.model']._get('account.move').id
                    elif any(x in query_low for x in ['purchase_order', 'purchase_order_line', 'purchase_report']):
                        vals['trigger_model_id'] = self.env['ir.model']._get('purchase.order').id
                    elif any(x in query_low for x in ['product_product', 'product_template']):
                        vals['trigger_model_id'] = self.env['ir.model']._get('product.product').id
                    elif 'stock_picking' in query_low:
                        vals['trigger_model_id'] = self.env['ir.model']._get('stock.picking').id

        records = super().create(vals_list)
        for record in records:
            record._update_automation()
        return records

    def write(self, vals):
        if self.env.context.get('skip_alert_sync'):
            return super().write(vals)

        if any(k in vals for k in ['value', 'condition', 'condition_ids',
                                   'dimension_filter', 'dimension_alias', 'dimension_value']):
            vals['is_condition_met'] = False

        res = super().write(vals)
        if any(k in vals for k in ['trigger_model_id', 'value', 'condition',
                                   'sheet_id', 'condition_ids']):
            for record in self:
                record._update_automation()
        return res

    def _watched_models(self):
        """The models whose changes can alter this alert's sheet result."""
        self.ensure_one()
        IrModel = self.env['ir.model']
        if not self.sheet_id:
            return IrModel
        sheet = self.sheet_id
        axes = sheet.axis_ids
        table_models = sheet.table_ids.mapped('model')
        measures = axes.filtered(lambda x: x.type == 'measure')
        models_to_watch = IrModel

        # 1. Preset model support
        for sheet_axis in axes.filtered(lambda a: a.preset_id):
            preset = sheet_axis.preset_id
            if preset.model_id:
                models_to_watch = models_to_watch | preset.model_id
            if sheet_axis.variable_configs:
                try:
                    configs = json.loads(sheet_axis.variable_configs)
                    for cfg in configs:
                        col = cfg.get('original_column') or cfg.get('column') or ""
                        if '.' in col:
                            field_name = col.split('.')[-1].replace('(', '').replace(')', '')
                            f_rec = self.env['ir.model.fields'].sudo().search([
                                ('name', '=', field_name),
                                ('model', 'in', table_models)
                            ], limit=1)
                            if f_rec:
                                models_to_watch = models_to_watch | f_rec.model_id
                except Exception:
                    pass

        # 2. Measure field model support: one search for all the measure columns
        # (it used to be one search per measure).
        measure_fields = {
            msr.column.split('.')[-1].replace('(', '').replace(')', '')
            for msr in measures if msr.column
        }
        if measure_fields:
            field_recs = self.env['ir.model.fields'].sudo().search([
                ('model', 'in', table_models),
                ('name', 'in', list(measure_fields)),
            ])
            for f_rec in field_recs:
                table = sheet.table_ids.filtered(lambda x: x.model == f_rec.model)
                if table:
                    models_to_watch = models_to_watch | table.model_id

        if not models_to_watch:
            models_to_watch = sheet.table_ids.filtered(lambda x: not x.linked).mapped('model_id')
        return models_to_watch

    def _update_automation(self):
        """Keep one watchdog automation per model the sheet reads.

        A change to a watched model only *queues* the alert (see _queue_evaluation);
        it used to run the sheet's whole aggregate query inside the transaction of
        whoever wrote the record. The automations are also reconciled in place now:
        before, every edit deleted them all and created fresh ones, and each
        base.automation create/unlink re-registers the model patches and makes
        every worker reload its registry. Deleting an automation does not delete
        its server action either, so each rebuild also leaked the old actions.
        """
        self.ensure_one()
        wanted = self._watched_models()
        code = f"env['dashboard.alert'].browse({self.id})._queue_evaluation()"
        existing = self.automation_ids.sudo()

        keep = existing.filtered(lambda auto: auto.model_id in wanted)
        stale = existing - keep
        if stale:
            stale_actions = stale.action_server_ids
            stale.unlink()
            stale_actions.exists().unlink()

        for automation in keep:
            for action in automation.action_server_ids:
                if action.code != code:
                    action.write({'code': code})

        new_automations = self.env['base.automation']
        for model in wanted - keep.model_id:
            action_name_save = f"Watchdog (Create/Write): {self.name} [{model.model}]"
            action_save = self.env['ir.actions.server'].sudo().create({
                'name': action_name_save, 'model_id': model.id,
                'state': 'code', 'code': code,
            })
            new_automations |= self.env['base.automation'].sudo().create({
                'name': action_name_save, 'model_id': model.id,
                'trigger': 'on_create_or_write', 'action_server_ids': [(6, 0, [action_save.id])],
            })

        if stale or new_automations:
            self.with_context(skip_alert_sync=True).write(
                {'automation_ids': [(6, 0, (keep | new_automations).ids)]})

    def _queue_evaluation(self):
        """Ask for these alerts to be evaluated soon, outside the caller's transaction.

        This is what the watchdog automations call when a watched record is
        created or written. It only sets a flag and triggers the queue cron, so
        the writer pays for a couple of cheap statements rather than the alert's
        aggregate query, notifications and bus messages.
        """
        alerts = self.sudo().exists().filtered(lambda a: not a.pending_evaluation)
        if not alerts:
            return
        alerts.with_context(skip_alert_sync=True).write({'pending_evaluation': True})
        cron = self.env.ref('cyllo_analytics.ir_cron_dashboard_alert_pending',
                            raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger()

    @api.model
    def _rewrite_legacy_automations(self):
        """Point watchdog actions made by older versions at the queued evaluator.

        They called ``_evaluate_alert()`` directly, i.e. ran the query inline on
        every write. Idempotent: a rewritten action no longer matches.
        """
        self.env.cr.execute(
            """
            UPDATE ir_act_server
               SET code = REPLACE(code, '._evaluate_alert()', '._queue_evaluation()')
             WHERE state = 'code'
               AND code LIKE %s
            """,
            ["env['dashboard.alert'].browse(%)._evaluate_alert()"])
        if self.env.cr.rowcount:
            self.env['ir.actions.server'].invalidate_model(['code'])

    @api.model
    def _evaluate_all_alerts(self):
        """Hourly sweep: evaluate every alert (catches anything a queued run missed)."""
        self.search([])._evaluate_batch(refresh=False)

    @api.model
    def _evaluate_pending_alerts(self):
        """Evaluate the alerts whose watched data changed since they last ran.

        Run by the "Evaluate Queued Alerts" cron, which _queue_evaluation triggers.
        The flag is cleared before evaluating so a change that lands while this
        runs queues the alert again instead of being lost.
        """
        alerts = self.sudo().search([('pending_evaluation', '=', True)])
        if not alerts:
            return
        alerts.with_context(skip_alert_sync=True).write({'pending_evaluation': False})
        alerts._evaluate_batch(refresh=True)

    def _evaluate_batch(self, refresh=True):
        """Evaluate several alerts, running each distinct query only once."""
        self._evaluate_alert(query_cache={}, refresh=refresh)

    def _alert_rows(self, query, query_cache=None):
        """Rows of an alert query, shared between alerts that read the same query.

        Alerts are unique per (sheet, user), so one sheet can carry many of them,
        and the sweep used to run its aggregate query once for each. Failures are
        cached too, so a broken query is not retried for every alert on it.
        """
        if query_cache is not None and query in query_cache:
            cached = query_cache[query]
            if isinstance(cached, Exception):
                raise cached
            return cached
        try:
            # Same bounded, savepointed runner the dashboards use (row cap and
            # statement timeout), so a bad query cannot abort the whole sweep.
            rows = self.env['dashboard.config']._run_dashboard_query(query, None)
        except Exception as error:
            if query_cache is not None:
                query_cache[query] = error
            raise
        if query_cache is not None:
            query_cache[query] = rows
        return rows

    def _dashboard_config_for_sheet(self, query_cache=None):
        """The dashboard holding this alert's sheet (looked up once per sheet per run)."""
        self.ensure_one()
        key = ('config', self.sheet_id.id)
        if query_cache is not None and key in query_cache:
            return query_cache[key]
        config = self.env['dashboard.config'].search(
            [('sheet_ids', 'in', self.sheet_id.ids)], limit=1)
        if query_cache is not None:
            query_cache[key] = config
        return config

    def _evaluate_alert(self, query_cache=None, refresh=True):
        """Evaluate alert: supports multi-measure conditions and optional dimension-level filtering.

        Each alert runs in its own savepoint, so one failing alert cannot leave the
        transaction aborted for the ones after it (or for the caller's own work).
        """
        self = self.sudo().exists()
        if not self:
            return
        for alert in self:
            try:
                with self.env.cr.savepoint():
                    alert._evaluate_one(query_cache, refresh)
            except Exception as e:
                _logger.error(f"Watchdog Error: {str(e)}")

    def _evaluate_one(self, query_cache=None, refresh=True):
        """Evaluate this one alert; see _evaluate_alert."""
        self.ensure_one()
        alert = self
        query = alert.sheet_id.query
        if not query:
            return

        res = self._alert_rows(query, query_cache)

        if not res:
            alert.is_condition_met = False
            return

        # ── Optional: narrow rows to a specific dimension value ──
        if alert.dimension_filter and alert.dimension_alias and alert.dimension_value:
            dim_alias = alert.dimension_alias
            dim_val = alert.dimension_value
            res = [
                row for row in res
                if str(row.get(dim_alias, '')).strip() == str(dim_val).strip()
            ]

        # ── Build effective conditions list ──
        # Use new condition_ids if populated; fall back to legacy single condition.
        effective_conditions = []
        if alert.condition_ids:
            for cond in alert.condition_ids:
                effective_conditions.append({
                    'alias': cond.measure_alias,
                    'label': cond.measure_label or cond.measure_alias,
                    'op': cond.condition,
                    'threshold': cond.value,
                })
        elif alert.condition and alert.value is not None:
            # Legacy fallback: use the first numeric measure
            measure_keys = []
            try:
                measure_keys = ast.literal_eval(alert.sheet_id.measure) if alert.sheet_id.measure else []
            except Exception:
                pass
            if not measure_keys and res:
                measure_keys = [k for k, v in res[0].items() if isinstance(v, (int, float))]
            alias = measure_keys[0] if measure_keys else None
            effective_conditions.append({
                'alias': alias,
                'label': alias or 'measure',
                'op': alert.condition,
                'threshold': alert.value,
            })

        if not effective_conditions:
            return

        def _check(op, val, threshold):
            if op == 'gt': return val > threshold
            if op == 'ge': return val >= threshold
            if op == 'lt': return val < threshold
            if op == 'le': return val <= threshold
            if op == 'eq': return val == threshold
            return False

        # ── Evaluate each condition independently ──
        # Each condition tracks its own is_met flag.
        # However, we collect ALL new notifications for this run into ONE fused message.
        triggered_summaries = []
        
        if alert.condition_ids:
            for cond_rec in alert.condition_ids:
                alias     = cond_rec.measure_alias
                threshold = cond_rec.value
                op        = cond_rec.condition
                hit_value = None

                for row in res:
                    current_value = row.get(alias)
                    if current_value is None:
                        current_value = next(
                            (v for v in row.values() if isinstance(v, (int, float))), None
                        )
                    if current_value is not None and _check(op, current_value, threshold):
                        hit_value = current_value
                        break

                if hit_value is not None:          # condition is currently breached
                    if not cond_rec.is_met:        # only include if not already notified
                        triggered_summaries.append(f"{cond_rec.measure_label or alias}: {hit_value}")
                        cond_rec.with_context(skip_alert_sync=True).write({'is_met': True})
                else:
                    if cond_rec.is_met:
                        cond_rec.with_context(skip_alert_sync=True).write({'is_met': False})

        else:
            # ── Legacy fallback ──
            triggered = False
            trigger_info = []
            for cond in effective_conditions:
                alias, threshold, op = cond['alias'], cond['threshold'], cond['op']
                for row in res:
                    val = row.get(alias)
                    if val is not None and _check(op, val, threshold):
                        triggered = True
                        trigger_info.append(f"{cond['label']}: {val}")
                        break
            if triggered and not alert.is_condition_met:
                triggered_summaries = trigger_info
                alert.is_condition_met = True
            elif not triggered:
                alert.is_condition_met = False

        if triggered_summaries:
            try:
                alert._send_notification("; ".join(triggered_summaries))
            except Exception as e:
                _logger.error(f"Notification Error: {str(e)}")

        # Real-time graph refresh signal. An evaluation queued by a data change
        # sends it so the open dashboard follows the data; the hourly sweep only
        # sends it when an alert actually changed state, instead of making every
        # owner's dashboard re-query all its tiles each hour for nothing.
        if refresh or triggered_summaries:
            try:
                dashboard_config = self._dashboard_config_for_sheet(query_cache)
                alert.env['bus.bus']._sendone(alert.user_id, 'notification', {
                    'type': 'refresh_graph',
                    'dashboard_id': dashboard_config.id if dashboard_config else 0,
                    'sheet_id': alert.sheet_id.id,
                    'clear_cache': True,
                })
            except Exception:
                pass

        super(DashboardAlert, alert).write({'last_run': fields.Datetime.now()})

    def _send_notification(self, trigger_summary):
        """Send inbox + optional email notification."""
        self.ensure_one()
        subject = _("Dashboard Alert: %s") % self.name
        dashboard_config = self.env['dashboard.config'].search(
            [('sheet_ids', 'in', self.sheet_id.ids)], limit=1)
        action_id = self.env.ref('cyllo_analytics.cyllo_dashboard_action').id
        base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url')

        dashboard_uri = (
            f"/web#action={action_id}&id={dashboard_config.id}&sheet_id={self.sheet_id.id}"
            if dashboard_config else "#"
        )
        full_url = f"{base_url}{dashboard_uri}"

        plain_body = _("Alert '%s' triggered: %s") % (self.name, trigger_summary)
        link_body = (
            f'<a href="{full_url}" style="font-weight:bold; text-decoration:none; color:#71639e;">'
            f'{plain_body}</a>'
        )

        odoobot_id = self.env.ref('base.partner_root').id

        # ── Recipients ──
        recipients = self.user_id | self.notify_user_ids
        recipient_partners = recipients.mapped('partner_id')

        # ── 1. Create Odoo Inbox Message ──
        msg = self.env['mail.message'].sudo().create({
            'author_id': odoobot_id,
            'model': 'dashboard.config',
            'res_id': dashboard_config.id if dashboard_config else 0,
            'body': link_body,
            'subject': subject,
            'message_type': 'comment',
            'subtype_id': self.env.ref('mail.mt_comment').id,
            'partner_ids': [(6, 0, recipient_partners.ids)],
        })

        # ── 2. Create Notifications & Bus signals for each recipient ──
        # Let Odoo build the `mail.message/inbox` notification, including the
        # `store_data` payload the web client needs. Sending that channel by
        # hand with just `{id, body, ...}` made the mail store handler look up
        # a message that was never inserted and crash on `message.thread`.
        recipients_data = [{
            'id': partner.id,
            'uid': partner.sudo().user_ids[:1].id or False,
            'notif': 'inbox',
        } for partner in recipient_partners]
        if recipients_data:
            self._notify_thread_by_inbox(msg, recipients_data)


        for partner in recipient_partners:
            for user in partner.user_ids:
                # Real-time Screen Warning
                if self.screen_notification:
                    payload = {
                        'id': dashboard_config.id if dashboard_config else 0,
                        'sheet_id': self.sheet_id.id,
                        'title': subject,
                        'message': plain_body,
                        'type': 'warning',
                        'sticky': True,
                    }
                    self.env['bus.bus']._sendone(user, 'cyllo_analytics_alert', payload)

                # Refresh Graph Signal
                self.env['bus.bus']._sendone(user, 'notification', {
                    'type': 'refresh_graph',
                    'dashboard_id': dashboard_config.id if dashboard_config else 0,
                    'sheet_id': self.sheet_id.id,
                    'clear_cache': True,
                })

        # ── 3. Send Emails ──
        if self.send_email:
            # Aggregate all emails into one mail record or send individually to ensure deliverability
            # To avoid Nathan getting it twice, we ensure unique recordset
            unique_recipients = recipients.sudo()
            mails = []
            for user in unique_recipients:
                if not user.email:
                    _logger.warning(f"Cyllo Alert: Skipping user {user.name} - no email configured.")
                    continue
                mails.append({
                    'subject': subject,
                    'body_html': f"<div>{plain_body}</div><br/><small>Ref: {self.name}</small>",
                    'email_to': user.email,
                    'recipient_ids': [(4, user.partner_id.id)],
                    'auto_delete': True,
                })
            # Queued, and sent by the standard mail-queue cron. Calling .send() here
            # opened an SMTP connection per recipient inside the transaction, so the
            # request that triggered the alert waited on the mail server.
            if mails:
                self.env['mail.mail'].sudo().create(mails)

    def unlink(self):
        automations = self.mapped('automation_ids').sudo()
        # Deleting an automation leaves its server action behind; remove those too.
        actions = automations.action_server_ids
        automations.unlink()
        actions.exists().unlink()
        return super().unlink()

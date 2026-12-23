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
#############################################################################
"""Tests for the changes made from doc/PERFORMANCE_AUDIT.md.

Each test pins a behaviour that a performance fix must keep (or a limit it adds),
not the timing itself.
"""
import base64
import os
from unittest.mock import patch

from odoo import Command
from odoo.addons.base.models.ir_model import IrModelFields
from odoo.addons.cyllo_analytics.controllers import dashboard_public_share as share
from odoo.addons.cyllo_analytics.models import dashboard_sheet as sheet_module
from odoo.tests import HttpCase, TransactionCase, tagged

# 1x1 transparent PNG
PNG_1X1 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


@tagged('-at_install', 'post_install')
class TestSqlExecuteBounds(TransactionCase):
    """dashboard.config.sql_execute: row cap, statement timeout, no debug side effects."""

    def setUp(self):
        super().setUp()
        self.config = self.env['dashboard.config']
        self.params = self.env['ir.config_parameter'].sudo()

    def _statement_timeout(self):
        self.env.cr.execute("SHOW statement_timeout")
        return self.env.cr.fetchone()[0]

    def test_rows_are_capped(self):
        self.params.set_str('cyllo_analytics.max_rows', '3')
        rows = self.config.sql_execute("SELECT generate_series(1, 10) AS n")
        self.assertEqual([row['n'] for row in rows], [1, 2, 3])

    def test_cap_can_be_disabled(self):
        self.params.set_str('cyllo_analytics.max_rows', '0')
        rows = self.config.sql_execute("SELECT generate_series(1, 10) AS n")
        self.assertEqual(len(rows), 10)

    def test_trailing_semicolon_is_tolerated(self):
        self.params.set_str('cyllo_analytics.max_rows', '2')
        rows = self.config.sql_execute("SELECT generate_series(1, 5) AS n;")
        self.assertEqual(len(rows), 2)

    def test_timeout_fails_the_query_but_not_the_transaction(self):
        before = self._statement_timeout()
        self.params.set_str('cyllo_analytics.query_timeout_ms', '100')
        result = self.config.sql_execute("SELECT pg_sleep(3)")
        self.assertTrue(result.get('__query_error__'))
        # The transaction is still usable and the timeout did not leak out of it.
        self.env.cr.execute("SELECT 1")
        self.assertEqual(self._statement_timeout(), before)

    def test_timeout_is_restored_after_a_normal_query(self):
        before = self._statement_timeout()
        self.params.set_str('cyllo_analytics.query_timeout_ms', '5000')
        rows = self.config.sql_execute("SELECT 1 AS x")
        self.assertEqual(rows, [{'x': 1}])
        self.assertEqual(self._statement_timeout(), before)

    def test_bad_query_returns_error_dict_without_aborting(self):
        result = self.config.sql_execute("SELECT * FROM table_that_does_not_exist_x")
        self.assertTrue(result.get('__query_error__'))
        self.env.cr.execute("SELECT 1")  # would raise InFailedSqlTransaction if poisoned

    def test_no_debug_file_is_written(self):
        path = '/tmp/dashboard_sql_debug.txt'
        before = os.path.getmtime(path) if os.path.exists(path) else None
        self.config.sql_execute("SELECT 1 AS x")
        after = os.path.getmtime(path) if os.path.exists(path) else None
        self.assertEqual(before, after)

    def test_bus_publishing_helpers_are_gone(self):
        for name in ('sql_execute_multi', 'execute_query_d', 'process_query'):
            self.assertFalse(hasattr(self.config, name), name)


@tagged('-at_install', 'post_install')
class TestSheetFixes(TransactionCase):

    def setUp(self):
        super().setUp()
        self.Sheet = self.env['dashboard.sheet']

    def test_stored_fields_metadata_matches_fields_get(self):
        model = self.env['ir.model']._get('res.partner')
        expected = {
            name: meta for name, meta in self.env['res.partner'].fields_get().items()
            if meta.get('store')
        }
        first = self.Sheet.get_data(model.id)
        second = self.Sheet.get_data(model.id)  # served from the cache
        self.assertEqual(first['fields'], expected)
        self.assertEqual(second['fields'], expected)
        self.assertEqual(first['table'], 'res_partner')

    def test_table_model_id_is_resolved(self):
        sheet = self.Sheet.create({
            'name': 'S',
            'table_ids': [
                Command.create({'name': 'Partner', 'model': 'res.partner', 'join': 'res_partner'}),
                Command.create({'name': 'Nope', 'model': 'x.does.not.exist', 'join': 'nope'}),
            ],
        })
        partner, missing = sheet.table_ids.sorted('id')
        self.assertEqual(partner.model_id, self.env['ir.model']._get('res.partner'))
        self.assertFalse(missing.model_id)

    def test_update_data_keeps_unchanged_color_mappings_and_annotations(self):
        sheet = self.Sheet.create({'name': 'S'})
        payload = {
            'id': sheet.id,
            'color_mappings': [{
                'measure_alias': 'amount', 'min_value': 1, 'max_value': '10',
                'color': '#ffffff', 'indicator': 'good', 'notes': '',
            }],
            'annotations': [{'measure_alias': 'amount', 'dimension_label': 'Jan', 'notes': 'peak'}],
        }
        self.Sheet.update_data(dict(payload))
        mapping_ids, note_ids = sheet.color_mapping_ids.ids, sheet.annotation_ids.ids
        self.assertEqual(len(mapping_ids), 1)
        self.assertEqual(len(note_ids), 1)

        # Same payload again: the rows are left alone (same ids, not recreated).
        self.Sheet.update_data(dict(payload))
        self.assertEqual(sheet.color_mapping_ids.ids, mapping_ids)
        self.assertEqual(sheet.annotation_ids.ids, note_ids)

        # A real change still rewrites them.
        changed = dict(payload, annotations=[
            {'measure_alias': 'amount', 'dimension_label': 'Jan', 'notes': 'edited'}])
        self.Sheet.update_data(changed)
        self.assertEqual(sheet.annotation_ids.mapped('notes'), ['edited'])
        self.assertEqual(sheet.color_mapping_ids.ids, mapping_ids)

    def test_update_data_links_sheet_to_each_dashboard_once(self):
        configs = self.env['dashboard.config'].create([{'name': 'A'}, {'name': 'B'}])
        sheet = self.Sheet.create({'name': 'S'})
        data = {'id': sheet.id, 'configs': [{'id': c.id} for c in configs]}
        self.Sheet.update_data(dict(data))
        self.Sheet.update_data(dict(data))
        for config in configs:
            self.assertEqual(config.sheet_ids, sheet)

    def test_update_data_creates_new_filters_in_one_batch_and_reports_ids(self):
        sheet = self.Sheet.create({'name': 'S'})
        result = self.Sheet.update_data({
            'id': sheet.id,
            'where': [
                {'id': 'new-1', 'name': 'one', 'domain': 'a = 1', 'active': True,
                 'domain_py_expression': []},
                {'id': 'new-2', 'name': 'two', 'domain': 'b = 2', 'active': False,
                 'domain_py_expression': []},
            ],
        })
        reported = result['sheet_filter']
        self.assertEqual([f['name'] for f in reported], ['one', 'two'])
        self.assertEqual([f['id'] for f in reported], sheet.filter_ids.sorted('id').ids)

    def test_update_data_updates_existing_global_option(self):
        config = self.env['dashboard.config'].create({'name': 'C'})
        global_filter = config.global_filter_ids[:1]
        sheet = self.Sheet.create({'name': 'S'})
        option = {'global_filter_id': global_filter.id, 'field': 'a.b', 'name': 'first'}
        self.Sheet.update_data({'id': sheet.id, 'options': {'k': dict(option)}})
        self.Sheet.update_data({'id': sheet.id, 'options': {'k': dict(option, name='second')}})
        self.assertEqual(len(sheet.sheet_filter_ids), 1)
        self.assertEqual(sheet.sheet_filter_ids.name, 'second')

    def test_get_dashboard_sheet_skips_image_binaries(self):
        sheet = self.Sheet.create({'name': 'Original', 'type': 'bar', 'limit': 5})
        data = sheet.get_dashboard_sheet()[0]
        self.assertEqual(data['name'], 'Original (COPY)')
        self.assertFalse(any(key.startswith('image_') for key in data))
        duplicate = self.Sheet.browse(sheet.duplicate_sheet())
        self.assertEqual((duplicate.type, duplicate.limit), ('bar', 5))

    def test_prompt_cut_matches_the_linear_search_it_replaced(self):
        sheet = self.Sheet.create({'name': 'S'})
        data = 'x' * 6000
        limit = 2500
        cuts = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.91, 0.92, 0.93, 0.94, 0.95, 0.96, 0.97,
                0.98, 0.99, 0.991, 0.992, 0.993, 0.994, 0.995, 0.996, 0.997, 0.998, 0.999]
        # Token count = characters, so the expected cut is easy to compute by hand.
        with patch.object(sheet_module.DashboardSheet, 'count_gpt_tokens', staticmethod(len)), \
                patch.object(sheet_module, 'GPT_TOKN_LMT', limit):
            prompt, kept, tokens = sheet.base_prompt_generator(data)
            expected = None
            for cut in cuts:
                candidate = sheet.get_base_prompt(data[int(len(data) * cut):])
                if len(candidate) <= limit:
                    expected = (candidate, 1 - cut, len(candidate))
                    break
            self.assertEqual((prompt, kept, tokens), expected)
            self.assertLessEqual(tokens, limit)
            # Short data is returned whole, as a 3-tuple.
            whole = sheet.base_prompt_generator('abc')
            self.assertEqual((whole[1], len(whole)), (1, 3))
            # Nothing fits: the smallest slice is returned, still a 3-tuple.
            with patch.object(sheet_module, 'GPT_TOKN_LMT', 10):
                self.assertEqual(len(sheet.base_prompt_generator(data)), 3)


@tagged('-at_install', 'post_install')
class TestFetchSheetDataFilters(TransactionCase):
    """fetch_sheet_data looks the global-filter links of all sheets up in one search."""

    def setUp(self):
        super().setUp()
        Sheet = self.env['dashboard.sheet']
        self.config = self.env['dashboard.config'].create({'name': 'Filters'})
        self.start = self.config.global_filter_ids.filtered(lambda f: f.code == 'start-date')
        self.sheets = Sheet.create([
            {'name': 'filtered', 'query_gen': 'SELECT res_partner.id AS id FROM res_partner'},
            {'name': 'plain', 'query_gen': 'SELECT res_partner.id AS id FROM res_partner'},
        ])
        self.config.write({'sheet_ids': [Command.set(self.sheets.ids)]})
        # Only the first sheet is wired to the dashboard's "Start Date" filter.
        self.env['dashboard.sheet.global'].create({
            'sheet_id': self.sheets[0].id, 'global_filter_id': self.start.id,
            'field': 'res_partner.create_date', 'name': 'created'})

    def _filters(self, value):
        return {
            str(sheet.id): {'config_id': self.config.id, 'values': {'start-date': value}}
            for sheet in self.sheets
        }

    def test_filter_applies_only_to_the_sheet_linked_to_it(self):
        result = self.sheets.fetch_sheet_data(self.sheets.ids, self._filters('2999-01-01'))
        self.assertEqual(result[str(self.sheets[0].id)], [])         # excluded by the filter
        self.assertTrue(result[str(self.sheets[1].id)])               # no link: unfiltered

    def test_no_filter_values_means_unfiltered(self):
        result = self.sheets.fetch_sheet_data(self.sheets.ids)
        self.assertTrue(result[str(self.sheets[0].id)])
        self.assertTrue(result[str(self.sheets[1].id)])

    def test_passing_links_gives_the_same_condition_as_searching(self):
        sheet = self.sheets[0]
        values = {'start-date': '2000-01-01'}
        searched = sheet._global_filter_where(self.config.id, values)
        links = self.env['dashboard.sheet.global'].search([('sheet_id', '=', sheet.id)])
        self.assertEqual(sheet._global_filter_where(self.config.id, values, links=links), searched)
        self.assertIn('res_partner.create_date >=', searched)


@tagged('-at_install', 'post_install')
class TestAlertFixes(TransactionCase):

    def setUp(self):
        super().setUp()
        self.Alert = self.env['dashboard.alert']
        self.sheet = self.env['dashboard.sheet'].create({
            'name': 'Alert sheet',
            'table_ids': [Command.create(
                {'name': 'Partner', 'model': 'res.partner', 'join': 'res_partner'})],
        })
        self.sheet.query = "SELECT 1500.0 AS m"
        self.pending_cron = self.env.ref('cyllo_analytics.ir_cron_dashboard_alert_pending')

    def _legacy_alert(self, user=None):
        return self.Alert.create({
            'name': 'A', 'sheet_id': self.sheet.id,
            'user_id': (user or self.env.user).id,
            'condition': 'gt', 'value': 1000.0,
        })

    def _triggers(self):
        return self.env['ir.cron.trigger'].sudo().search_count(
            [('cron_id', '=', self.pending_cron.id)])

    def test_queue_sets_flag_and_triggers_cron_once(self):
        alert = self._legacy_alert()
        before = self._triggers()
        alert._queue_evaluation()
        self.assertTrue(alert.pending_evaluation)
        self.assertEqual(self._triggers(), before + 1)
        alert._queue_evaluation()  # already pending: nothing more to do
        self.assertEqual(self._triggers(), before + 1)

    def test_queueing_does_not_run_the_query(self):
        alert = self._legacy_alert()
        config_model = type(self.env['dashboard.config'])
        with patch.object(config_model, '_run_dashboard_query') as run:
            alert._queue_evaluation()
        run.assert_not_called()
        self.assertFalse(alert.is_condition_met)

    def test_pending_alerts_are_evaluated_and_cleared(self):
        alert = self._legacy_alert()
        alert._queue_evaluation()
        self.Alert._evaluate_pending_alerts()
        self.assertFalse(alert.pending_evaluation)
        self.assertTrue(alert.is_condition_met)

    def test_watchdog_automations_queue_instead_of_evaluating_inline(self):
        alert = self._legacy_alert()
        automations = alert.automation_ids
        self.assertTrue(automations)
        for action in automations.action_server_ids:
            self.assertIn('._queue_evaluation()', action.code)
            self.assertNotIn('._evaluate_alert()', action.code)

    def test_automations_are_reconciled_in_place(self):
        alert = self._legacy_alert()
        automation_ids = alert.automation_ids.ids
        action_count = self.env['ir.actions.server'].sudo().search_count([])
        alert._update_automation()
        alert._update_automation()
        self.assertEqual(alert.automation_ids.ids, automation_ids)
        self.assertEqual(self.env['ir.actions.server'].sudo().search_count([]), action_count)

    def test_deleting_an_alert_removes_its_server_actions(self):
        alert = self._legacy_alert()
        actions = alert.automation_ids.action_server_ids
        self.assertTrue(actions)
        alert.unlink()
        self.assertFalse(actions.exists())

    def test_legacy_inline_actions_are_rewritten(self):
        action = self.env['ir.actions.server'].sudo().create({
            'name': 'legacy', 'model_id': self.env['ir.model']._get_id('res.partner'),
            'state': 'code', 'code': "env['dashboard.alert'].browse(123)._evaluate_alert()",
        })
        self.Alert._rewrite_legacy_automations()
        action.invalidate_recordset()
        self.assertEqual(
            action.code, "env['dashboard.alert'].browse(123)._queue_evaluation()")
        self.Alert._rewrite_legacy_automations()  # idempotent
        action.invalidate_recordset()
        self.assertIn('_queue_evaluation()', action.code)

    def test_alerts_on_one_query_share_a_single_execution(self):
        other_user = self.env['res.users'].create({
            'name': 'Other', 'login': 'other_alert_user', 'email': 'o@example.com'})
        alerts = self._legacy_alert() | self._legacy_alert(other_user)
        config_model = type(self.env['dashboard.config'])
        original = config_model._run_dashboard_query
        queries = []

        def spy(model, query, params):
            queries.append(query)
            return original(model, query, params)

        with patch.object(config_model, '_run_dashboard_query', spy):
            alerts._evaluate_batch()
        self.assertEqual(len(queries), 1)
        self.assertTrue(all(alerts.mapped('is_condition_met')))

    def test_failing_alert_does_not_poison_the_transaction(self):
        self.sheet.query = "SELECT * FROM table_that_does_not_exist_x"
        alert = self._legacy_alert()
        with self.assertLogs('odoo.addons.cyllo_analytics.models.dashboard_alert', 'ERROR'):
            alert._evaluate_alert()
        self.env.cr.execute("SELECT 1")  # raises if the transaction was aborted

    def test_hourly_sweep_only_refreshes_on_state_change(self):
        alert = self._legacy_alert()
        bus = type(self.env['bus.bus'])
        with patch.object(bus, '_sendone') as sendone:
            alert._evaluate_alert(refresh=False)   # first run: state changes -> notified
            first = sendone.call_count
            sendone.reset_mock()
            alert._evaluate_alert(refresh=False)   # nothing changed -> no refresh signal
        self.assertGreater(first, 0)
        self.assertEqual(sendone.call_count, 0)


@tagged('-at_install', 'post_install')
class TestPresentationFixes(TransactionCase):

    def setUp(self):
        super().setUp()
        self.deck = self.env['dashboard.presentation.deck'].create({'name': 'Deck'})
        self.Slide = self.env['dashboard.presentation.slide']
        self.Item = self.env['dashboard.presentation.item']

    def test_has_image_flag_without_loading_the_image(self):
        slide = self.Slide.create({'deck_id': self.deck.id})
        with_image = self.Item.create({'slide_id': slide.id, 'item_type': 'image', 'image': PNG_1X1})
        text = self.Item.create({'slide_id': slide.id, 'item_type': 'text', 'content_html': '<p>x</p>'})
        items = {
            item['id']: item
            for item in self.deck.get_presentation_slides()['slides'][0]['items']
        }
        self.assertTrue(items[with_image.id]['has_image'])
        self.assertFalse(items[text.id]['has_image'])

    def test_reorder_slides_numbers_in_dragged_order_and_ignores_foreign_slides(self):
        s1, s2, s3 = (self.Slide.create({'deck_id': self.deck.id, 'sequence': seq})
                      for seq in (10, 20, 30))
        foreign = self.Slide.create({
            'deck_id': self.env['dashboard.presentation.deck'].create({'name': 'Other'}).id,
            'sequence': 99})
        self.Item.reorder_slides(self.deck.id, [s3.id, s1.id, foreign.id, s2.id])
        self.assertEqual((s3.sequence, s1.sequence, s2.sequence), (10, 20, 40))
        self.assertEqual(foreign.sequence, 99)

    def test_save_layout_updates_moved_items_only(self):
        slide = self.Slide.create({'deck_id': self.deck.id})
        moved = self.Item.create({'slide_id': slide.id, 'item_type': 'text', 'x': 0, 'y': 0, 'w': 2, 'h': 2})
        same = self.Item.create({'slide_id': slide.id, 'item_type': 'text', 'x': 3, 'y': 1, 'w': 2, 'h': 2})
        with patch.object(type(self.Item), 'write', autospec=True,
                          side_effect=type(self.Item).write) as write:
            self.Item.save_layout(slide.id, [
                {'id': moved.id, 'x': 5, 'y': 4, 'w': 3, 'h': 1},
                {'id': same.id, 'x': 3, 'y': 1, 'w': 2, 'h': 2},
            ])
        written = [call.args[0] for call in write.call_args_list]
        self.assertEqual([r.id for r in written], [moved.id])
        self.assertEqual((moved.x, moved.y, moved.w, moved.h), (5, 4, 3, 1))


@tagged('-at_install', 'post_install')
class TestSheetRulesAndCrons(TransactionCase):

    def test_multi_record_write_applies_the_limit_rule_per_sheet(self):
        Type = self.env['dashboard.sheet.type']
        pie, bar = (Type.search([('ttype', '=', ttype)], limit=1) for ttype in ('pie', 'bar'))
        sheets = self.env['dashboard.sheet'].create([
            {'name': 'pie', 'type': 'pie', 'sheet_type_id': pie.id},
            {'name': 'bar', 'type': 'bar', 'sheet_type_id': bar.id},
        ])
        sheets.write({'limit': 100})   # used to read one sheet's type for the whole set
        self.assertEqual(sheets[0].limit, 30)     # pie-like charts are capped
        self.assertEqual(sheets[1].limit, 100)

    def test_aggregated_measure_query_is_built_once_and_stable(self):
        sheet = self.env['dashboard.sheet'].create({
            'name': 'agg',
            'table_ids': [Command.create({'name': 'Partner', 'model': 'res.partner', 'join': 'res_partner'})],
            'axis_ids': [
                Command.create({'type': 'dimension', 'alias': 'name', 'column': 'res_partner.name',
                                'query': 'res_partner.name AS name'}),
                Command.create({'type': 'measure', 'alias': 'cnt', 'column': 'res_partner.id',
                                'query': 'res_partner.id AS cnt', 'aggregate_func': 'COUNT'}),
                Command.create({'type': 'group', 'alias': 'name', 'column': 'res_partner.name'}),
            ],
        })
        sheet.query                 # computing the sheet query normalises the measure
        measure = sheet.axis_ids.filtered(lambda a: a.type == 'measure')
        self.assertEqual(measure.query, 'COUNT(res_partner.id) AS cnt')
        sheet.limit = 5            # recomputes the sheet query again
        self.assertEqual(measure.query, 'COUNT(res_partner.id) AS cnt')
        self.assertIn('COUNT(res_partner.id) AS cnt', sheet.query)
        self.assertTrue(sheet.query.endswith('LIMIT 5'))

    def test_expired_share_links_are_deactivated_by_a_scheduled_job(self):
        cron = self.env.ref('cyllo_analytics.ir_cron_dashboard_share_link_purge')
        self.assertIn('purge_expired_links', cron.code)
        config = self.env['dashboard.config'].create({'name': 'Shared'})
        Link = self.env['dashboard.share.link']
        expired = Link.create({'dashboard_id': config.id, 'expiry_date': '2000-01-01 00:00:00'})
        current = Link.create({'dashboard_id': config.id})
        Link.purge_expired_links()
        self.assertFalse(expired.is_active)
        self.assertTrue(current.is_active)


@tagged('-at_install', 'post_install')
class TestPresentationNoteSources(TransactionCase):

    def setUp(self):
        super().setUp()
        self.Deck = self.env['dashboard.presentation.deck']
        self.config = self.env['dashboard.config'].create({'name': 'C'})
        self.sheet = self.env['dashboard.sheet'].create({'name': 'S'})
        self.config.write({'sheet_ids': [Command.set([self.sheet.id])]})
        Note = self.env['dashboard.sheet.note']
        base = {'sheet_id': self.sheet.id, 'config_id': self.config.id}
        self.used = Note.create(dict(base, filter_key='a', note_html='<p>%s</p>' % ('x' * 500)))
        self.unused = Note.create(dict(base, filter_key='b',
                                       note_html='<p>Short <b>note</b>&nbsp;here</p>'))
        self.deck = self.Deck.create({'name': 'D', 'dashboard_config_ids': [Command.set(self.config.ids)]})
        slide = self.env['dashboard.presentation.slide'].create({'deck_id': self.deck.id})
        self.env['dashboard.presentation.item'].create(
            {'slide_id': slide.id, 'item_type': 'note', 'note_id': self.used.id})

    def test_bodies_are_sent_only_for_notes_the_deck_uses(self):
        notes = {n['id']: n for n in self.Deck.presentation_sources(self.deck.id)['notes']}
        self.assertEqual(notes[self.used.id]['note_html'], self.used.note_html)
        self.assertNotIn('note_html', notes[self.unused.id])
        self.assertTrue(notes[self.unused.id]['has_html'])

    def test_every_note_gets_a_short_plain_text_summary(self):
        notes = {n['id']: n for n in self.Deck.presentation_sources(self.deck.id)['notes']}
        self.assertEqual(notes[self.unused.id]['summary'], 'Short note here')
        self.assertLessEqual(len(notes[self.used.id]['summary']), self.Deck.NOTE_SUMMARY_LENGTH + 1)

    def test_a_body_can_be_fetched_on_demand(self):
        bodies = self.Deck.presentation_note_html([self.unused.id, self.used.id])
        self.assertEqual(bodies[str(self.unused.id)], self.unused.note_html)
        self.assertEqual(set(bodies), {str(self.unused.id), str(self.used.id)})
        self.assertEqual(self.Deck.presentation_note_html(['not-an-id']), {})

    def test_a_deck_with_no_dashboard_lists_every_note_without_bodies_except_used(self):
        orphan_deck = self.Deck.create({'name': 'No dashboard'})
        notes = {n['id']: n for n in self.Deck.presentation_sources(orphan_deck.id)['notes']}
        self.assertIn(self.unused.id, notes)
        self.assertNotIn('note_html', notes[self.unused.id])


@tagged('-at_install', 'post_install')
class TestMiscFixes(TransactionCase):

    def test_record_count_matches_a_plain_count(self):
        partner_model = self.env['ir.model']._get('res.partner')
        registry = self.env['custom.imported.table'].create(
            {'name': 'Partners', 'model_id': partner_model.id})
        self.assertEqual(registry.record_count, self.env['res.partner'].sudo().search_count([]))

    def test_record_count_survives_a_missing_table(self):
        model = self.env['ir.model'].sudo().create({'name': 'Ghost', 'model': 'x_ghost_table'})
        registry = self.env['custom.imported.table'].create({'name': 'Ghost', 'model_id': model.id})
        registry.invalidate_recordset()
        self.assertEqual(registry.record_count, 0)

    def test_theme_colours_keep_their_order(self):
        theme = self.env['dashboard.theme'].create({
            'name': 'T',
            'theme_color_ids': [Command.create({'name': name}) for name in ('#111', '#222', '#333')],
        })
        self.assertEqual(theme.read_theme()['theme_color_ids'], ['#111', '#222', '#333'])

    def test_menu_tree_is_built_from_one_query(self):
        Menu = self.env['ir.ui.menu'].sudo()
        root = Menu.create({'name': 'Root'})
        child = Menu.create({'name': 'Child', 'parent_id': root.id, 'sequence': 2})
        first = Menu.create({'name': 'First', 'parent_id': root.id, 'sequence': 1})
        grandchild = Menu.create({'name': 'Grandchild', 'parent_id': child.id})
        tree = self.env['dashboard.config'].get_app_menus(root.id)
        self.assertEqual([c['id'] for c in tree['children']], [first.id, child.id])
        self.assertEqual(tree['children'][1]['children'][0]['id'], grandchild.id)

    def test_post_init_hook_backfills_table_names(self):
        from odoo.addons.cyllo_analytics.hooks import cyllo_d_post_init_hook
        self.env.cr.execute("UPDATE ir_model SET table_name = 'wrong' WHERE model = 'res.partner'")
        self.env['ir.model'].invalidate_model(['table_name'])
        cyllo_d_post_init_hook(self.env)
        self.assertEqual(self.env['ir.model']._get('res.partner').table_name, 'res_partner')


@tagged('-at_install', 'post_install')
class TestImportWizardFixes(TransactionCase):

    def _wizard(self, label, rows):
        csv_text = "Name,Qty,Price\n" + "\n".join("%s,%s,1.5" % row for row in rows)
        wizard = self.env['import.xlsx.wizard'].create({
            'file': base64.b64encode(csv_text.encode()).decode(),
            'file_name': 'data.csv',
            'table_label': label,
        })
        wizard._onchange_table_label()
        wizard.action_analyze_file()
        return wizard

    def test_all_columns_are_created_in_one_call(self):
        wizard = self._wizard('Perf Cols', [('a', 1)])
        # Patch the class that defines create(): the registry class only inherits it.
        fields_model = IrModelFields
        original = fields_model.create
        calls = []

        def spy(model, vals_list, *args, **kwargs):
            calls.append([vals['name'] for vals in vals_list] if isinstance(vals_list, list) else [vals_list['name']])
            return original(model, vals_list, *args, **kwargs)

        with patch.object(fields_model, 'create', spy):
            wizard.action_import_data_confirm()
        # x_name already exists on a new model, so the imported columns that need
        # creating (x_qty, x_price) must arrive together in a single create() call.
        carrying_columns = [names for names in calls if 'x_qty' in names or 'x_price' in names]
        self.assertEqual(len(carrying_columns), 1)
        self.assertEqual(sorted(carrying_columns[0]), ['x_price', 'x_qty'])

    def test_rows_are_imported_in_chunks(self):
        rows = [('row%d' % i, i) for i in range(7)]
        wizard = self._wizard('Perf Chunks', rows)
        module = 'odoo.addons.cyllo_analytics.wizard.import_xlsx_wizard.IMPORT_CHUNK_SIZE'
        with patch(module, 3):
            wizard.action_import_data_confirm()
        imported = self.env['x_perf_chunks'].sudo().search([], order='id')
        self.assertEqual(imported.mapped('x_name'), [row[0] for row in rows])


class TestShareCacheUnit(TransactionCase):

    def setUp(self):
        super().setUp()
        share._share_cache.clear()
        self.addCleanup(share._share_cache.clear)

    def test_entries_expire(self):
        with patch.object(share.time, 'monotonic', return_value=1000.0):
            share._share_cache_put('k', '{}')
            self.assertEqual(share._share_cache_get('k'), '{}')
        with patch.object(share.time, 'monotonic', return_value=1000.0 + share.SHARE_CACHE_TTL + 1):
            self.assertIsNone(share._share_cache_get('k'))

    def test_oldest_entry_is_evicted_when_full(self):
        for i in range(share.SHARE_CACHE_MAX_ENTRIES):
            with patch.object(share.time, 'monotonic', return_value=float(i)):
                share._share_cache_put(i, 'x')
        with patch.object(share.time, 'monotonic', return_value=500.0):
            share._share_cache_put('new', 'x')
        self.assertNotIn(0, share._share_cache)
        self.assertIn('new', share._share_cache)
        self.assertEqual(len(share._share_cache), share.SHARE_CACHE_MAX_ENTRIES)

    def test_oversized_payloads_are_not_kept(self):
        share._share_cache_put('big', 'x' * (share.SHARE_CACHE_MAX_BYTES + 1))
        self.assertNotIn('big', share._share_cache)


@tagged('-at_install', 'post_install')
class TestShareEndpointCache(HttpCase):

    def test_second_request_is_served_from_the_cache(self):
        share._share_cache.clear()
        self.addCleanup(share._share_cache.clear)
        config = self.env['dashboard.config'].create({'name': 'Shared'})
        link = self.env['dashboard.share.link'].create({'dashboard_id': config.id})
        controller = share.DashboardPublicShare
        original = controller._build_share_payload
        builds = []

        def spy(self_, share_link):
            builds.append(share_link.id)
            return original(self_, share_link)

        with patch.object(controller, '_build_share_payload', spy):
            first = self.url_open('/dashboard/share/data/%s' % link.access_token)
            second = self.url_open('/dashboard/share/data/%s' % link.access_token)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()['name'], 'Shared')
        self.assertEqual(second.json()['name'], 'Shared')
        self.assertEqual(len(builds), 1)

    def test_revoked_link_is_refused_even_when_cached(self):
        share._share_cache.clear()
        self.addCleanup(share._share_cache.clear)
        config = self.env['dashboard.config'].create({'name': 'Shared'})
        link = self.env['dashboard.share.link'].create({'dashboard_id': config.id})
        self.url_open('/dashboard/share/data/%s' % link.access_token)
        link.revoke()
        response = self.url_open('/dashboard/share/data/%s' % link.access_token)
        self.assertEqual(response.json().get('error'), 'Unauthorized or Expired')

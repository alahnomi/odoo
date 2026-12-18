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
from odoo.tests.common import TransactionCase
from unittest.mock import MagicMock, patch
from lxml import etree

class TestIrUiView(TransactionCase):
    """
    Test cases for 'ir.ui.view' customizations in Studio, covering view flags
    and security post-processing in Studio mode.
    """

    def setUp(self):
        """
        Setup test environment for view-related tests.
        """
        super(TestIrUiView, self).setUp()
        self.View = self.env['ir.ui.view']

    def test_is_studio_field(self):
        """
        Test the verification of the 'is_studio' flag on UI views.
        """
        view = self.View.create({
            'name': 'Test Studio View',
            'type': 'form',
            'model': 'res.partner',
            'arch': '<form><sheet><field name="name"/></sheet></form>',
            'is_studio': True,
        })
        self.assertTrue(view.is_studio)

    def test_postprocess_access_rights(self):
        """
        Test the modification of view architecture to handle access rights in Studio mode.
        """
        # Odoo 19 contract change: _postprocess_access_rights no longer looks at a
        # raw groups="..." attribute. The view pipeline pops that earlier
        # (ir_ui_view.py:1635) and leaves __groups_key__ behind, which is what core
        # matches on (ir_ui_view.py:1338). A hand-built arch therefore has to carry
        # the key for this method to do anything.
        group_defs = self.env['res.groups']._get_group_definitions()
        # ...and core decides membership from self.env.user._get_group_ids()
        # (ir_ui_view.py:1329), NOT from has_group(), so patching has_group no
        # longer influences it. Use a group the test user genuinely lacks.
        # The two halves need OPPOSITE memberships:
        #   - not a member  -> core must drop the node (non-studio path)
        #   - a member      -> the studio path must keep it
        key_denied = group_defs.parse('base.group_portal').key        # user lacks it
        key_granted = group_defs.parse('base.group_erp_manager').key  # user has it
        arch = etree.fromstring(
            '<form><field name="name" __groups_key__="%s"/></form>' % key_denied)

        mock_request = MagicMock()
        mock_request.session = {'studio': None}
        mock_request.env = self.env
        
        self.patch_erp_manager = patch.object(self.env.user.__class__, 'has_group', return_value=False)
        self.patch_erp_manager.start()
        
        try:
            with patch('odoo.addons.cyllo_studio.models.ir_ui_view.request', mock_request):
                processed_tree = self.View._postprocess_access_rights(arch)
                fields = processed_tree.xpath('//field')
                self.assertEqual(len(fields), 0)

            mock_request.session = {'studio': '1'}
            self.patch_erp_manager.stop()
            self.patch_erp_manager = patch.object(self.env.user.__class__, 'has_group', return_value=True)
            self.patch_erp_manager.start()
            
            arch = etree.fromstring(
                '<form><field name="name" __groups_key__="%s"/></form>' % key_granted)
            with patch('odoo.addons.cyllo_studio.models.ir_ui_view.request', mock_request):
                processed_tree = self.View._postprocess_access_rights(arch)
                fields = processed_tree.xpath('//field')
                self.assertEqual(len(fields), 1)
                self.assertIsNotNone(fields[0].get('cy-xpath'))
        finally:
            self.patch_erp_manager.stop()


class TestStudioRibbons(TransactionCase):
    """Ribbon sync tests.

    The scenarios here are the ones the positional-xpath implementation could
    not satisfy: because ribbons used to be addressed by ``cy-xpath``
    (``/form/sheet/div[2]``), saving ribbon #1 and then ribbon #2 replayed the
    second change onto whichever node had drifted into that index. Ribbons now
    carry a stable ``cy-ribbon-id``, so order of operations is irrelevant.
    """

    def setUp(self):
        """Create a base form view and a Studio controller bound to this env."""
        super().setUp()
        from odoo.addons.cyllo_studio.controllers import main as studio_main

        self.studio_main = studio_main
        self.View = self.env['ir.ui.view']
        self.base_view = self.View.create({
            'name': 'cy ribbon base form',
            'model': 'res.partner',
            'type': 'form',
            'arch': '<form><sheet><field name="name"/></sheet></form>',
        })

        self.controller = studio_main.StudioMode()
        # The controller reaches for the HTTP request for env and the studio
        # session flag; neither exists in a TransactionCase.
        request_mock = MagicMock()
        request_mock.env = self.env
        request_mock.session = {'studio': '1'}
        patcher = patch.object(studio_main, 'request', request_mock)
        patcher.start()
        self.addCleanup(patcher.stop)
        studio_patcher = patch.object(
            studio_main.StudioMode, 'is_studio_user', lambda _self: True)
        studio_patcher.start()
        self.addCleanup(studio_patcher.stop)

    # -- helpers -------------------------------------------------------
    def _sync(self, ribbons):
        """Persist ``ribbons`` and return the saved list."""
        return self.controller._ribbon_sync(
            self.base_view.id, 'form', 'res.partner', ribbons, {})

    def _reload(self):
        """Re-read the ribbons straight from the saved arch.

        ``flush_all()`` before ``invalidate_all()`` matters: the arch write is
        still sitting in the ORM cache, and invalidating without flushing would
        simply throw it away, making every ribbon look like it never saved.
        """
        self.env.flush_all()
        self.env.invalidate_all()
        return self.controller._ribbon_list(
            self.base_view.id, 'res.partner', 'form')

    def _studio_arch(self):
        """Return the Studio view's saved arch as a string."""
        return self.controller.get_studio_view(
            self.base_view.id, 'res.partner', 'form').arch_base

    # -- tests ---------------------------------------------------------
    def test_add_two_ribbons_get_stable_ids(self):
        """Two ribbons are written as web_ribbon widgets with distinct ids."""
        saved = self._sync([
            {'id': None, 'string': 'One', 'color': 'text-bg-danger',
             'invisible': '', 'corner': 'tr', 'order': 0},
            {'id': None, 'string': 'Two', 'color': 'text-bg-info',
             'invisible': 'is_company', 'corner': 'tr', 'order': 1},
        ])
        self.assertEqual(len(saved), 2)
        self.assertNotEqual(saved[0]['id'], saved[1]['id'])
        arch = self._studio_arch()
        self.assertIn('web_ribbon', arch)
        self.assertEqual(arch.count('cy-ribbon-id'), 2)
        # identity, not position
        self.assertNotIn('position: absolute', arch)

    def test_sequential_edits_both_persist(self):
        """Edit 1st, then 2nd, then 1st again: every change survives a reload.

        This is the sequential-save bug: with index-based xpaths the second save
        replaced the wrong node and one ribbon silently reverted.
        """
        saved = self._sync([
            {'id': None, 'string': 'One', 'color': 'text-bg-danger',
             'invisible': '', 'corner': 'tr', 'order': 0},
            {'id': None, 'string': 'Two', 'color': 'text-bg-info',
             'invisible': 'is_company', 'corner': 'tr', 'order': 1},
        ])
        first_id, second_id = saved[0]['id'], saved[1]['id']

        ribbons = self._reload()
        ribbons[0]['string'] = 'One edited'
        self._sync(ribbons)

        ribbons = self._reload()
        self.assertEqual(ribbons[0]['string'], 'One edited')
        ribbons[1]['string'] = 'Two edited'
        self._sync(ribbons)

        ribbons = self._reload()
        self.assertEqual(ribbons[0]['string'], 'One edited')
        self.assertEqual(ribbons[1]['string'], 'Two edited')
        ribbons[0]['color'] = 'text-bg-success'
        self._sync(ribbons)

        ribbons = self._reload()
        self.assertEqual([r['string'] for r in ribbons],
                         ['One edited', 'Two edited'])
        self.assertEqual(ribbons[0]['color'], 'text-bg-success')
        # ids never changed through all of that
        self.assertEqual([r['id'] for r in ribbons], [first_id, second_id])

    def test_delete_middle_ribbon(self):
        """Deleting the middle ribbon leaves the other two untouched."""
        saved = self._sync([
            {'id': None, 'string': 'A', 'color': 'text-bg-danger',
             'invisible': '', 'corner': 'tr', 'order': 0},
            {'id': None, 'string': 'B', 'color': 'text-bg-info',
             'invisible': 'active', 'corner': 'tr', 'order': 1},
            {'id': None, 'string': 'C', 'color': 'text-bg-warning',
             'invisible': 'is_company', 'corner': 'tr', 'order': 2},
        ])
        keep = [saved[0]['id'], saved[2]['id']]
        ribbons = self._reload()
        ribbons[1]['hasDelete'] = True
        self._sync(ribbons)

        ribbons = self._reload()
        self.assertEqual([r['string'] for r in ribbons], ['A', 'C'])
        self.assertEqual([r['id'] for r in ribbons], keep)

    def test_reorder_ribbons(self):
        """Reordering rewrites document order without touching ids."""
        saved = self._sync([
            {'id': None, 'string': 'A', 'color': 'text-bg-danger',
             'invisible': '', 'corner': 'tr', 'order': 0},
            {'id': None, 'string': 'B', 'color': 'text-bg-info',
             'invisible': 'active', 'corner': 'tr', 'order': 1},
        ])
        ribbons = self._reload()
        ribbons[0]['order'], ribbons[1]['order'] = 1, 0
        self._sync(ribbons)

        ribbons = self._reload()
        self.assertEqual([r['string'] for r in ribbons], ['B', 'A'])
        self.assertEqual({r['id'] for r in ribbons},
                         {saved[0]['id'], saved[1]['id']})

    def test_reject_second_unconditioned_ribbon(self):
        """A second ribbon with no condition would stack on the first."""
        from odoo.exceptions import UserError
        with self.assertRaises(UserError):
            self._sync([
                {'id': None, 'string': 'A', 'color': 'text-bg-danger',
                 'invisible': '', 'corner': 'tr', 'order': 0},
                {'id': None, 'string': 'B', 'color': 'text-bg-info',
                 'invisible': '', 'corner': 'tr', 'order': 1},
            ])

    def test_reject_unsupported_corner(self):
        """web_ribbon only renders top-right, so 'tl' is refused."""
        from odoo.exceptions import UserError
        with self.assertRaises(UserError):
            self._sync([
                {'id': None, 'string': 'A', 'color': 'text-bg-danger',
                 'invisible': '', 'corner': 'tl', 'order': 0},
            ])

    def test_base_view_ribbon_is_readonly(self):
        """A ribbon owned by the base view is listed but never editable."""
        self.base_view.write({
            'arch': '<form><sheet>'
                    '<widget name="web_ribbon" title="FromBase"'
                    ' bg_color="text-bg-dark"/>'
                    '<field name="name"/></sheet></form>',
        })
        self._sync([
            {'id': None, 'string': 'Mine', 'color': 'text-bg-danger',
             'invisible': '', 'corner': 'tr', 'order': 0},
        ])
        ribbons = self._reload()
        by_label = {r['string']: r for r in ribbons}
        self.assertTrue(by_label['FromBase']['readonly'])
        self.assertFalse(by_label['Mine']['readonly'])
        # the read-only one is never rewritten into the Studio arch
        self.assertNotIn('FromBase', self._studio_arch())

    def test_master_toggle_round_trip_keeps_the_ribbon(self):
        """Switching Ribbons off and back on restores the same ribbon.

        The toggle used to delete every ribbon on the way down and create a
        blank one on the way up, so a user who had named and coloured a ribbon
        got an unrelated default back. Off now parks the node instead.
        """
        saved = self._sync([
            {'id': None, 'string': 'jio', 'color': 'text-bg-warning',
             'invisible': 'is_company', 'corner': 'tr', 'order': 0},
        ])
        ribbon_id = saved[0]['id']

        # toggle OFF: still there, flagged, and inert for end users
        self._sync([dict(saved[0], disabled=True)])
        arch = self._studio_arch()
        self.assertIn('cy-ribbon-off="1"', arch)
        self.assertIn('invisible="1"', arch)
        self.assertIn('cy-ribbon-invisible="is_company"', arch)

        parked = self._reload()
        self.assertEqual(len(parked), 1)
        self.assertTrue(parked[0]['disabled'])
        self.assertEqual(parked[0]['id'], ribbon_id)
        self.assertEqual(parked[0]['string'], 'jio')
        self.assertEqual(parked[0]['color'], 'text-bg-warning')
        self.assertEqual(parked[0]['invisible'], 'is_company')

        # toggle ON: same id, same everything
        self._sync([dict(parked[0], disabled=False)])
        restored = self._reload()
        self.assertEqual(len(restored), 1)
        self.assertFalse(restored[0]['disabled'])
        self.assertEqual(restored[0]['id'], ribbon_id)
        self.assertEqual(restored[0]['string'], 'jio')
        self.assertEqual(restored[0]['color'], 'text-bg-warning')
        self.assertEqual(restored[0]['invisible'], 'is_company')
        self.assertNotIn('cy-ribbon-off', self._studio_arch())

    def test_disabled_ribbon_does_not_block_a_new_one(self):
        """A parked unconditioned ribbon occupies no corner."""
        saved = self._sync([
            {'id': None, 'string': 'Parked', 'color': 'text-bg-danger',
             'invisible': '', 'corner': 'tr', 'order': 0},
        ])
        # Both unconditioned: allowed only because the first one is switched off.
        result = self._sync([
            dict(saved[0], disabled=True),
            {'id': None, 'string': 'Live', 'color': 'text-bg-info',
             'invisible': '', 'corner': 'tr', 'order': 1},
        ])
        self.assertEqual(len(result), 2)
        self.assertTrue(result[0]['disabled'])
        self.assertFalse(result[1]['disabled'])

    def test_kanban_ribbon_goes_before_the_card_content(self):
        """Kanban ribbons are the card's first node, as in every core kanban.

        Appending them instead left the ribbon trailing the card content, laid
        out as the last flex item of ``.o_kanban_record``, where it rendered
        under the card rather than across its corner.
        """
        kanban = self.View.create({
            'name': 'cy ribbon base kanban',
            'model': 'res.partner',
            'type': 'kanban',
            'arch': '<kanban><templates><t t-name="card">'
                    '<field name="name"/></t></templates></kanban>',
        })
        self.controller._ribbon_sync(kanban.id, 'kanban', 'res.partner', [
            {'id': None, 'string': 'Archived', 'color': 'text-bg-danger',
             'invisible': '', 'corner': 'tr', 'order': 0},
        ], {})
        arch = self.controller.get_studio_view(
            kanban.id, 'res.partner', 'kanban').arch_base
        self.assertIn('expr="//t[@t-name=\'card\']/*[1]"', arch)
        self.assertIn('position="before"', arch)

    def test_kanban_ribbon_falls_back_to_inside_on_an_empty_card(self):
        """A card with no children has no first child to sit before."""
        kanban = self.View.create({
            'name': 'cy ribbon empty kanban',
            'model': 'res.partner',
            'type': 'kanban',
            'arch': '<kanban><templates><t t-name="card"/></templates></kanban>',
        })
        self.controller._ribbon_sync(kanban.id, 'kanban', 'res.partner', [
            {'id': None, 'string': 'Archived', 'color': 'text-bg-danger',
             'invisible': '', 'corner': 'tr', 'order': 0},
        ], {})
        arch = self.controller.get_studio_view(
            kanban.id, 'res.partner', 'kanban').arch_base
        self.assertIn('position="inside"', arch)

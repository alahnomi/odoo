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
from datetime import date, datetime

from odoo.addons.cyllo_payroll_management.tests.common import (
    TestPayrollManagementBase,
)


class TestAttendanceWorkEntry(TestPayrollManagementBase):
    """Tests for attendance-based work entries on hr.version (Odoo 20: the
    entries are generated on the fly from validated attendances)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.att_employee = cls.env['hr.employee'].create({
            'name': 'Attendance Employee',
            'company_id': cls.env.company.id,
        })
        cls.att_version = cls.att_employee.version_id
        cls.att_version.write({
            'contract_date_start': date(2025, 1, 1),
            'wage': 4000.0,
            'attendance_based': True,
            'payroll_state': 'open',
            'employee_salary_structure_id': cls.salary_structure.id,
            'structure_type_id': cls.structure_type.id,
        })

    def _attendance(self, check_in, check_out):
        att = self.env['hr.attendance'].create({
            'employee_id': self.att_employee.id,
            'check_in': check_in,
            'check_out': check_out,
        })
        if check_out:
            att.action_validate()
        return att

    def test_attendance_based_version_is_not_static(self):
        """An attendance-based version does not take its work entries from the schedule."""
        self.assertFalse(self.att_version.has_static_work_entries())

    def test_generate_work_entries_from_attendances(self):
        """Generating work entries uses checked-out attendances and skips open ones."""
        self._attendance(datetime(2025, 1, 6, 9, 0, 0), datetime(2025, 1, 6, 17, 0, 0))
        # Open attendance should not generate a work entry
        self._attendance(datetime(2025, 1, 7, 9, 0, 0), False)
        entries = self.att_version.generate_work_entries(
            date(2025, 1, 1), date(2025, 1, 31)
        )
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['date'], date(2025, 1, 6))
        self.assertAlmostEqual(entries[0]['duration'], 8.0, places=2)

    def test_attendance_edit_and_unlink_updates_work_entries(self):
        """Entries are computed on the fly, so edits and deletions show up at once."""
        att = self._attendance(datetime(2025, 2, 3, 9, 0, 0), datetime(2025, 2, 3, 13, 0, 0))
        entries = self.att_version.generate_work_entries(date(2025, 2, 1), date(2025, 2, 28))
        self.assertAlmostEqual(entries[0]['duration'], 4.0, places=2)

        att.write({'check_out': datetime(2025, 2, 3, 15, 0, 0)})
        entries = self.att_version.generate_work_entries(date(2025, 2, 1), date(2025, 2, 28))
        self.assertEqual(len(entries), 1)
        self.assertAlmostEqual(entries[0]['duration'], 6.0, places=2)

        att.unlink()
        self.assertFalse(self.att_version.generate_work_entries(
            date(2025, 2, 1), date(2025, 2, 28)))

    def test_payslip_worked_days_from_attendance_source(self):
        """Payslip worked days reflect hours from attendance-generated work entries."""
        self._attendance(datetime(2025, 3, 10, 8, 0, 0), datetime(2025, 3, 10, 14, 0, 0))
        worked_lines = self.env['employee.payslip'].get_worked_day_lines(
            self.att_employee,
            date(2025, 3, 1),
            date(2025, 3, 31),
            self.att_version,
        )
        self.assertEqual(len(worked_lines), 1)
        self.assertAlmostEqual(worked_lines[0]['hour'], 6.0, places=2)

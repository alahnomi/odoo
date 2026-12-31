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
from odoo import fields, models, tools


class SalaryAttachmentReport(models.Model):
    """Pivot and summary report for payslip adjustments processed on payslips."""
    _name = 'salary.attachment.report'
    _description = 'Payslip Adjustment Report'
    _auto = False
    _order = 'start_date desc, employee_id'

    payslip_id = fields.Many2one('employee.payslip', string='Payslip', readonly=True)
    employee_id = fields.Many2one('hr.employee', string='Employee', readonly=True)
    department_id = fields.Many2one('hr.department', string='Department', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', readonly=True)
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True)
    other_input_id = fields.Many2one(
        'employee.payslip.other.input',
        string='Adjustment Type',
        readonly=True,
    )
    salary_rule_id = fields.Many2one(
        'employee.salary.rule',
        string='Salary Rule',
        readonly=True,
    )
    start_date = fields.Date(string='Date From', readonly=True)
    to_date = fields.Date(string='Date To', readonly=True)
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('done', 'Validated'),
            ('paid', 'Paid'),
            ('cancel', 'Cancelled'),
        ],
        string='Status',
        readonly=True,
    )
    amount = fields.Monetary(string='Amount', currency_field='currency_id', readonly=True)

    def init(self):
        """Create or replace the SQL view backing the Payslip Adjustment Report."""
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT
                    (pi.id * 2) AS id,
                    p.id AS payslip_id,
                    p.employee_id AS employee_id,
                    v.department_id AS department_id,
                    p.company_id AS company_id,
                    c.currency_id AS currency_id,
                    pi.type_id AS other_input_id,
                    COALESCE(
                        pi.salary_rule_id,
                        (
                            SELECT sr.id
                            FROM employee_salary_rule AS sr
                            WHERE sr.code = COALESCE(pi.code, oi.code)
                            ORDER BY sr.id
                            LIMIT 1
                        )
                    ) AS salary_rule_id,
                    p.start_date AS start_date,
                    p.to_date AS to_date,
                    p.state AS state,
                    pi.amount AS amount
                FROM employee_payslip_input AS pi
                JOIN employee_payslip AS p ON p.id = pi.payslip_id
                JOIN res_company AS c ON c.id = p.company_id
                LEFT JOIN hr_version AS v ON v.id = p.contract_id
                LEFT JOIN employee_payslip_other_input AS oi ON oi.id = pi.type_id
                WHERE (pi.is_attachment IS TRUE OR oi.available_in_attachments IS TRUE)
                  AND p.state IN ('done', 'paid')
                UNION ALL
                SELECT
                    (pl.id * 2 + 1) AS id,
                    p.id AS payslip_id,
                    p.employee_id AS employee_id,
                    v.department_id AS department_id,
                    p.company_id AS company_id,
                    c.currency_id AS currency_id,
                    NULL::integer AS other_input_id,
                    pl.employee_salary_rule_id AS salary_rule_id,
                    p.start_date AS start_date,
                    p.to_date AS to_date,
                    p.state AS state,
                    ABS(pl.total) AS amount
                FROM employee_payslip_line AS pl
                JOIN employee_payslip AS p ON p.id = pl.employee_payslip_id
                JOIN res_company AS c ON c.id = p.company_id
                LEFT JOIN hr_version AS v ON v.id = p.contract_id
                WHERE p.state IN ('done', 'paid')
                  AND EXISTS (
                      SELECT 1
                      FROM employee_payslip_employee_salary_attachment_rel AS rel
                      JOIN employee_salary_attachment AS sa ON sa.id = rel.employee_salary_attachment_id
                      WHERE rel.employee_payslip_id = p.id
                        AND sa.employee_payslip_other_input_id IS NULL
                        AND sa.salary_rule_id = pl.employee_salary_rule_id
                  )
                  AND NOT EXISTS (
                      SELECT 1
                      FROM employee_payslip_input AS pi2
                      WHERE pi2.payslip_id = p.id
                        AND pi2.is_attachment IS TRUE
                        AND pi2.salary_rule_id = pl.employee_salary_rule_id
                  )
            )
            """
        )

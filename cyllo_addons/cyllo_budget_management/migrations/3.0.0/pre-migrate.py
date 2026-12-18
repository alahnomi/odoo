"""Odoo 20 migration of cyllo_budget_management.

Odoo 20 no longer lets a model store its own ``display_name`` column: the
field is always the built-in computed one. The budget line label and the
debt reference therefore move to a regular ``name`` column. This script
keeps the existing values by renaming the old column before the ORM loads
the new field definitions.
"""
import logging

_logger = logging.getLogger(__name__)

TABLES = ('budget_lines', 'debt_management')


def _column_exists(cr, table, column):
    cr.execute(
        """SELECT 1 FROM information_schema.columns
            WHERE table_name = %s AND column_name = %s""",
        (table, column))
    return bool(cr.fetchone())


def migrate(cr, version):
    for table in TABLES:
        if not _column_exists(cr, table, 'display_name'):
            continue
        if not _column_exists(cr, table, 'name'):
            cr.execute(f'ALTER TABLE "{table}" RENAME COLUMN display_name TO name')
            _logger.info('%s: renamed column display_name to name', table)
        else:
            cr.execute(f"""UPDATE "{table}" SET name = display_name
                            WHERE name IS NULL AND display_name IS NOT NULL""")
            _logger.info('%s: copied %s display_name values to name', table, cr.rowcount)

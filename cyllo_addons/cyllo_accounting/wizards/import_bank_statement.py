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
from collections import defaultdict

import os
import pandas as pd
from datetime import datetime, date
from io import BytesIO, StringIO
from ofxparse import OfxParser
try:
    from PyQifParser.PyQifParser import PyQifParser
except ImportError:
    from qifparse.parser import QifParser

from odoo import _, fields, models
from odoo.exceptions import ValidationError


def _get_date_value(file_type, row):
    """
        Get the date value based on the file type.

        Args:
            file_type (str): The type of the file ('.xlsx', '.xls' or 'csv').
            row (pandas.Series): The row containing the data.

        Returns:
            datetime.date: The date value.

        Raises:
            ValueError: If an unsupported file type is provided.
    """
    val = row.get('Date')
    if pd.isna(val) or val is None or val == '':
        raise ValidationError(_("Required Value Date is Missing in your uploaded sheet"))
    if hasattr(val, 'date'):
        return val.date()
    if isinstance(val, date):
        return val
    val_str = str(val).strip()
    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%Y/%m/%d', '%d.%m.%Y'):
        try:
            return datetime.strptime(val_str, fmt).date()
        except ValueError:
            pass
    try:
        parsed_date = fields.Date.to_date(val_str)
        if parsed_date:
            return parsed_date
    except Exception:
        pass
    raise ValidationError(_("Invalid date format in row for Date: %s. Expected YYYY-MM-DD or DD/MM/YYYY.") % val_str)


def _validate_row_data(row, index):
    """
        Validate the data in a row.

        Args:
            row (pandas.Series): The row containing the data.
            index (int): The index of the row in the dataset.

        Raises:
            ValidationError: If a required field (Reference or Amount) is
            missing. Partner is optional for bank statement lines.
    """
    if pd.isna(row.get('Reference')):
        raise ValidationError(_("Required Value Reference is Missing in your uploaded sheet"))
    elif pd.isna(row.get('Amount')):
        raise ValidationError(_("Required Value Amount is Missing in your uploaded sheet"))


def validation_on_duplication_in_file(data_references, file):
    """
        Validate duplication in file references.

        Parameters:
        - data_references (list): List of references in the file.
        - file (str): File type ('.xlsx', '.xls', '.csv', '.ofx', '.qif').

        Raises:
        - ValidationError: If duplicate references are found.
    """
    reference_counts = defaultdict(int)
    if file in {'.xlsx', '.xls', '.csv'}:
        for record in data_references:
            reference = record['data']
            reference_counts[reference] += 1
        duplicate_references = [ref for ref, count in reference_counts.items() if count > 1]
        if duplicate_references:
            raise ValidationError(_(f"Duplicate reference error in your selected file: {duplicate_references}"))
    else:
        seen_references = set()
        duplicate_references = {record for record in data_references if
                                record in seen_references or seen_references.add(record)}
        if duplicate_references:
            raise ValidationError(
                _(f"Duplicate reference error in your selected file: {duplicate_references}"))


class ImportBankStatement(models.TransientModel):
    """ A class to import files as bank statement """
    _name = "import.bank.statement"
    _description = "Import button"
    _rec_name = "file_name"

    attachment = fields.Binary(string="File", required=True, help="Choose the file to import")
    file_name = fields.Char(help="Name of the file")
    journal_id = fields.Many2one('account.journal', string="Journal",
                                 help="Journal in which the file importing", required=True)

    def duplication_and_create_record(self, duplicate_keys, records_to_create):
        """
            Handle duplicate keys and create records.

            Args:
                duplicate_keys (list): List of duplicate keys.
                records_to_create (list): List of records to create.

            Raises:
                ValidationError: If there are duplicate keys, raise an error
                                with formatted duplicate keys. If there are
                                records to create, create them and save the
                                current database transaction.
        """
        if duplicate_keys:
            formatted_keys = ',\n'.join(key[0] for key in duplicate_keys)
            raise ValidationError(_(f"Duplicate key error:\n{formatted_keys}"))
        if records_to_create:
            # One create call; the request commits the transaction. (A bare
            # cr.savepoint() here left an unreleased savepoint in Odoo 20.)
            self.env['account.bank.statement'].create(records_to_create)

    def action_iterate_rows(self, file_type, data_file):
        """
           Process each row in the data file, validate, and create records.

           Args:
               file_type (str): The type of the file ('.xlsx' or '.xls' or
               '.csv').
               data_file (pandas.DataFrame): The DataFrame containing
               the data.

           Raises:
               ValidationError: If duplicate keys are found or if required data
               is missing.
       """
        duplicate_keys = []
        records_to_create = []
        data_file['Reference'] = data_file['Reference'].astype(str)
        for index, row in data_file.iterrows():
            query = "SELECT name FROM account_bank_statement WHERE name = %s"
            if row.get('Reference') != 'nan':
                self.env.cr.execute(query, (row['Reference'],))
            else:
                raise ValidationError(_("Required field value Reference is Missing in your uploaded sheet"))
            result = self.env.cr.fetchone()
            if result:
                duplicate_keys.append(result)
            else:
                _validate_row_data(row, index)
                # A bank statement line does not require a partner. Resolve
                # one only when the optional Partner column has a value; this
                # also lets sheets omit that column entirely.
                partner_name = row.get('Partner')
                partner = self.env['res.partner']
                if pd.notna(partner_name) and str(partner_name).strip() and str(partner_name).strip() != 'nan':
                    partner = self.env['res.partner'].search(
                        [('name', '=', str(partner_name).strip())], limit=1)
                file_type_suffix = (
                    '/xlsx file' if file_type == '.xlsx' else '/xls file' if file_type == '.xls' else '/csv file')
                payment_ref = f"import/Bnk/{_get_date_value(file_type, row).strftime('%Y-%m-%d')}{file_type_suffix}"
                # Collect data for creating a new record
                records_to_create.append({
                    'name': row.get('Reference'),
                    'line_ids': [fields.Command.create({
                        'date': _get_date_value(file_type, row),
                        'payment_ref': payment_ref,
                        'partner_id': partner.id if partner else False,
                        'journal_id': self.journal_id.id,
                        'amount': row.get('Amount')})]
                })
        self.duplication_and_create_record(duplicate_keys, records_to_create)

    def parse_transaction(self, transaction_str):
        """
           Parse a transaction string and extract relevant information.

           Args:
               transaction_str (str): The transaction string containing information in a specific format.

           Returns:
               dict: A dictionary containing parsed transaction information with keys:
                   - 'type': Transaction type.
                   - 'date': Transaction date.
                   - 'amount': Transaction amount.
                   - 'partner': Transaction partner.
                   - 'name': Transaction name.
                   - 'end': End of transaction.
       """
        final_vals = {}
        lines = transaction_str.split("\n")
        for line in lines:
            if line.startswith('!Type:'):
                transaction_type = line[6:]
                final_vals['type'] = (transaction_type.strip())
            elif line.startswith('D'):
                date = line[1:]
                final_vals['date'] = (date.strip())
            elif line.startswith('T'):
                amount = line[1:]
                final_vals['amount'] = (amount.strip())
            elif line.startswith('P'):
                partner = line[1:]
                final_vals['partner'] = (partner.strip())
            elif line.startswith('N'):
                name = line[1:]
                final_vals['name'] = (name.strip())
            elif line.startswith(' '):
                end = line.strip()
                final_vals['end'] = (end.strip())
        return final_vals

    def convert_date_format(self, date_str):
        """Convert various date formats to dd/mm/yyyy"""
        date_str = date_str.strip()

        formats_to_try = [
            '%m/%d/%y', '%m/%d/%Y', '%d/%m/%y', '%d/%m/%Y',
            '%d-%m-%y', '%d-%m-%Y', '%Y-%m-%d', '%m.%d.%y'
        ]

        for date_format in formats_to_try:
            try:
                date_obj = datetime.strptime(date_str, date_format)
                return date_obj.strftime('%m.%d.%y')
            except ValueError:
                continue
        return date_str

    def action_statement_import(self):
        """
            Import statements from various file formats, including CSV, XLSX,
            XLS, OFX, and QIF.

            Raises:
                ValidationError: If the file format is incorrect or if there
                are errors in the file content.
        """
        split_tup = os.path.splitext(self.file_name)
        if split_tup[1] in {'.csv', '.xlsx', '.ofx', '.qif', '.xls'}:
            if split_tup[1] in {'.csv', '.xlsx', '.xls'}:
                # Reading csv file
                # Odoo 20: a Binary field reads as a BinaryValue holding the
                # raw file bytes (no longer base64), so don't b64decode it.
                content = BytesIO(self.attachment.content)
                try:
                    data_file = pd.read_csv(content) if (
                            split_tup[1] == '.csv') else pd.read_excel(content)
                except Exception as error:
                    raise ValidationError(_(
                        "The file %(name)s could not be read. Make sure it is a valid %(ext)s "
                        "bank statement with the columns Date, Reference, Partner and Amount.\n\n"
                        "Details: %(error)s",
                        name=self.file_name, ext=split_tup[1], error=error,
                    )) from error
                data_file.columns = data_file.columns.astype(str).str.strip()
                if 'Reference' not in data_file.columns:
                    raise ValidationError(_("Required Value Reference is Missing in your uploaded sheet"))

                data_references = [{'index': index, 'data': rows['Reference']} for index, rows in data_file.iterrows()]
                validation_on_duplication_in_file(data_references, split_tup[1])
                self.action_iterate_rows(split_tup[1], data_file)
                return {
                    'type': 'ir.actions.act_window',
                    'name': 'Statements',
                    'view_mode': 'list',
                    'res_model': 'account.bank.statement',
                }
            elif split_tup[1] == '.ofx':
                # Parsing the file (from memory: no filestore path needed)
                try:
                    ofx_file = OfxParser.parse(BytesIO(self.attachment.content))
                except:
                    raise ValidationError(_("Wrong file format"))
                if not ofx_file.account.routing_number:
                    raise ValidationError(_("No Reference information found in OFX file."))
                if not ofx_file.account:
                    raise ValidationError(_("No account information found in OFX file."))
                if not ofx_file.account.statement:
                    raise ValidationError(_("No statement information found in OFX file."))
                statement_list = []
                validation_on_duplication_in_file({ofx_file.account.routing_number}, split_tup[1])
                # Reading the content from file
                for transaction in ofx_file.account.statement.transactions:
                    if transaction.amount == 0:
                        continue
                    payee = transaction.payee
                    amount = transaction.amount
                    date = transaction.date if transaction.date else (fields.Date.today())
                    partner = self.env['res.partner'].search([('name', '=', payee)], limit=1) if payee else self.env['res.partner']
                    statement_list.append([partner.id if partner else False, amount, date])
                self.action_ofx_or_qif(split_tup[1], statement_list, ofx_file)
                return {
                    'type': 'ir.actions.act_window',
                    'name': 'Statements',
                    'view_mode': 'list',
                    'res_model': 'account.bank.statement',
                }
            elif split_tup[1] == '.qif':
                # Parsing the qif file (from memory: no filestore path needed)
                try:
                    parser = QifParser()
                    qif = parser.parse(StringIO(self.attachment.content.decode()))
                except Exception:
                    raise ValidationError(_("Wrong file format"))
                file_item = str(qif).split('^')
                file_item[-1] = file_item[-1].rstrip('\n')
                if file_item[-1] == '':
                    file_item.pop()
                statement_list = []
                data_reference = []
                for item in file_item:
                    if not item.startswith('!Type:Bank'):
                        item = '!Type:Bank' + item

                    # Ensure all field names are present
                    field_vals = ['type', 'date', 'name', 'amount', 'partner', 'end']
                    field_names = {'type', 'date', 'name', 'amount'}
                    transaction_info = self.parse_transaction(item)
                    missing_fields = field_names - set(transaction_info.keys())
                    if missing_fields:
                        raise ValidationError(
                            f"Required Value {', '.join(missing_fields)} is Missing in your uploaded sheet ")
                    else:
                        try:
                            data_file = pd.DataFrame([item.split('\n')], columns=field_vals)
                            if pd.isna(data_file['amount'].iloc[0]):
                                raise ValidationError(_("Amount is not set"))
                            date_entry = data_file['date'].iloc[0][1:]
                            amount = float(data_file['amount'].iloc[0][1:])
                            payee = data_file['partner'].iloc[0][1:] if 'partner' in data_file and pd.notna(data_file['partner'].iloc[0]) else ""
                            name = data_file['name'].iloc[0][1:] if 'name' in data_file and pd.notna(data_file['name'].iloc[0]) else ""
                            if not date_entry:
                                date_entry = str(fields.Date.today())
                            date_object = datetime.strptime(date_entry, '%d/%m/%Y')
                            date = date_object.strftime('%Y-%m-%d')
                            statement_list.append([payee, amount, date, name])
                        except KeyError as e:
                            missing_field = str(e).split("'")[1]  # Extract missing field name
                            raise ValidationError(f"Missing field in QIF record: {missing_field}")
                        data_reference.append(name)
                # Creating record
                validation_on_duplication_in_file(data_reference, split_tup[1])
                self.action_ofx_or_qif(split_tup[1], statement_list)
                return {
                    'type': 'ir.actions.act_window',
                    'name': 'Statements',
                    'view_mode': 'list',
                    'res_model': 'account.bank.statement',
                }
        else:
            raise ValidationError(_("Choose correct file"))

    def action_ofx_or_qif(self, file_type, statement_list, ofx_file=False):
        """
           Process OFX or QIF statement data and create records.
           Args:
               file_type (str): File type, either '.ofx' or '.qif'.
               statement_list (list): List of statement data.
               ofx_file (OfxFile): OFX file object (default is False).
           Raises:
               ValidationError: If duplicate keys are found or if there are
               errors during record creation."""
        if statement_list:
            duplicate_keys = []
            records_to_create = []
            for item in statement_list:
                field_names = ['partner', 'amount', 'date'] if file_type == '.ofx' else \
                    ['partner', 'amount', 'date', 'name']
                data_file = pd.DataFrame([item], columns=field_names)
                key_value = ofx_file.account.routing_number if (file_type == '.ofx') else data_file['name'].iloc[0]
                query = """SELECT name FROM account_bank_statement WHERE name = %s"""
                self.env.cr.execute(query, (key_value,))
                result = self.env.cr.fetchone()
                if result:
                    duplicate_keys.append(result)
                else:
                    partner_val = data_file['partner'].iloc[0]
                    partner = self.env['res.partner'].search([('name', '=', partner_val)], limit=1) if partner_val else self.env['res.partner']
                    records_to_create.append({
                        'name': key_value,
                        'line_ids': [
                            fields.Command.create({
                                'date': data_file['date'].iloc[0],
                                'payment_ref': f"""import/Bnk/{data_file['date']
                                .iloc[0].strftime('%Y-%m-%d')}/ofx file""" if file_type == '.ofx'
                                else f"""import/Bnk/{data_file['date'].iloc[0]}/qif file""",
                                'partner_id': partner.id if partner else False,
                                'journal_id': self.journal_id.id,
                                'amount': data_file['amount'].iloc[0],
                            })]
                    })
            self.duplication_and_create_record(duplicate_keys, records_to_create)

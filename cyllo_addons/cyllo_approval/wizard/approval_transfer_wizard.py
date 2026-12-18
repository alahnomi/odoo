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
from odoo import _, fields, models
from odoo.exceptions import UserError


class ApprovalTransferWizard(models.TransientModel):
    _name = 'approval.transfer.wizard'
    _description = "Transfer Approval Wizard"

    request_id = fields.Many2one(
        'approval.request',
        required=True,
    )

    user_id = fields.Many2one(
        'res.users',
        string="Transfer To",
        required=True,
    )

    current_user_id = fields.Many2one('res.users')
    note = fields.Text('Reason', required=True, help="Reason for transferring the approval.")

    def action_transfer_approval(self):
        """Transfer approval from one user to another."""
        self.ensure_one()
        request = self.request_id

        if request.approver_id != self.current_user_id:
            raise UserError(
                _("Only the current approver can transfer this approval."))
        # current_user_id comes from the client; the acting user must really be
        # allowed to act on this request (the writes below are done as sudo).
        if not request.can_approve:
            raise UserError(
                _("You do not have permission to transfer this request."))

        # Everything below runs as sudo, exactly like approve/reject do. Once the
        # approver is changed the current user no longer matches the request's
        # access rule (requested_by / approver_id / approver group), so the
        # chatter post (and the write on the document) would otherwise fail
        # with an AccessError and roll the whole transfer back.
        request_sudo = request.sudo()
        request_sudo.write({
            'approver_id': self.user_id.id,
            'note': self.note,
        })

        approval_record = self.env[request.res_model].sudo().browse(request.res_id)
        approval_record.write({
            'x_current_approver_id': self.user_id.id,
        })

        # Chatter log
        request_sudo.message_post(
            author_id=self.env.user.partner_id.id,
            body=_("Approval transferred from %(from_user)s to %(to_user)s. Reason: %(reason)s",
                   from_user=self.current_user_id.name,
                   to_user=self.user_id.name,
                   reason=self.note),
        )

        return {'type': 'ir.actions.act_window_close'}

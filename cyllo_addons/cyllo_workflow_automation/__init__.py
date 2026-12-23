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
from odoo.fields import Command
from . import models
from . import controller


def _post_init_hook(env):
    workflow_group_id = env.ref("cyllo_workflow_automation.group_workflow_automation_admin")
    admin_group_id = env.ref("base.group_erp_manager")
    users = admin_group_id.user_ids.ids
    # The default administrator (res.users id=2) is always a workflow admin.
    admin_user = env.ref("base.user_admin", raise_if_not_found=False)
    if admin_user and admin_user.id not in users:
        users.append(admin_user.id)
    workflow_group_id.write(
        {
        'user_ids': [Command.link(user) for user in users],
        }
    )

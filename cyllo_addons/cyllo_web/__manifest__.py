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
{
    'name': "dcab Web",
    'summary': 'Module to change UI of login page and database manager',
    'description': """This module facilitates the alteration of the user interface (UI) and user experience (UX) 
    for various components, including the login page, password reset functionality, sign-up page, and database 
    manager""",
    'version': "3.0.0",
    'author': "Cyllo",
    'company': "Cyllo",
    'maintainer': "Cyllo",
    'website': "https://www.cyllo.com",
    'category': 'Hidden',
    'depends': ['web', 'auth_signup', 'mail'],
    'icon': '/cyllo_web/static/description/icon.svg',
    'data': [
        'security/ir.access.csv',
        'data/ir_module_module.xml',
        'data/onboarding_industry_data.xml',
        'views/auth_signup_fields.xml',
        'views/login_templates.xml',
        'views/auth_signup_login_templates.xml',
        'views/webclient_templates.xml',
        'views/res_users_views.xml',
        'views/onboarding_templates.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            ('before', 'web/static/src/scss/primary_variables.scss',
             'cyllo_web/static/src/scss/primary_variables.scss'),
            ('before', 'web/static/src/webclient/navbar/navbar.variables.scss',
             'cyllo_web/static/src/webclient/navbar/navbar.variables.scss'),
        ],
        'web.assets_frontend': [
            'cyllo_web/static/fonts/fonts.scss',
            'cyllo_web/static/fonts/webfonts.css',
            'cyllo_web/static/src/scss/login.scss',
            'cyllo_web/static/src/libs/remixicon/remixicon.css',
            'cyllo_web/static/src/scss/icon.scss',
            'cyllo_web/static/lib/carousel/owl.carousel.min.css',
            'cyllo_web/static/lib/carousel/owl.theme.default.min.css',
            'cyllo_web/static/src/public/login_page.css',
            'cyllo_web/static/src/public/login.js',
        ],
        'web.assets_backend': [
            'cyllo_web/static/fonts/fonts.scss',
            'cyllo_web/static/fonts/webfonts.css',
            'cyllo_web/static/src/libs/remixicon/remixicon.css',
            'cyllo_web/static/src/scss/icon.scss',
            'cyllo_web/static/src/scss/colors.scss',
            'cyllo_web/static/src/scss/style.scss',
            'cyllo_web/static/src/core/darkmode/**/*',
            # Loads the (lazy) dotlottie player when an animation first shows up.
            'cyllo_web/static/src/core/dotlottie/**/*',
            'cyllo_web/static/src/core/onboarding/**/*',
            'cyllo_web/static/src/core/commands/**/*',
            'cyllo_web/static/src/core/dialog/**/*',
            'cyllo_web/static/src/core/errors/error_dialogs.js',
            'cyllo_web/static/src/core/hotkeys/**/*',
            'cyllo_web/static/src/core/public_web/**/*',
            # Odoo 20 replaced the Discuss sidebar (store.inbox/starred/history,
            # discuss.chats/channels, DiscussSidebar) with MessagingMenu tab models
            # that load conversations server-side. The Cyllo sidebar and its mobile
            # tab patch are not ported yet and are kept out of the bundle.
            ('remove', 'cyllo_web/static/src/core/public_web/discuss_sidebar.js'),
            ('remove', 'cyllo_web/static/src/core/public_web/discuss_sidebar_patch.js'),
            ('remove', 'cyllo_web/static/src/core/public_web/discuss_sidebar.xml'),
            ('remove', 'cyllo_web/static/src/core/public_web/discuss_sidebar.scss'),
            ('remove', 'cyllo_web/static/src/core/public_web/messaging_menu_patch.js'),
            ('remove', 'cyllo_web/static/src/core/public_web/messaging_menu.xml'),
            'cyllo_web/static/src/core/popover/**/*',
            'cyllo_web/static/src/core/svg_icon_cache/**/*',
            'cyllo_web/static/src/core/browser/router.js',
            'cyllo_web/static/src/js/**/*',
            'cyllo_web/static/src/webclient/navbar/**/*',
            'cyllo_web/static/src/webclient/systray/**/*',
            'cyllo_web/static/src/webclient/loading_indicator/**/*',
            'cyllo_web/static/src/search/**/*',
            'cyllo_web/static/src/webclient/sidebar/**/*',
            'cyllo_web/static/src/webclient/launchpad/**/*',
            'cyllo_web/static/src/webclient/sticky_notes/**/*',
            'cyllo_web/static/src/views/**/*',
            ('remove', 'cyllo_web/static/src/**/*.dark.*'),
        ],
        # Heavy vendored libraries, kept out of web.assets_backend (about 3.8 MB of
        # JavaScript that most sessions never need) and loaded on demand with
        # loadBundle(): the Gantt view loads the first one when it opens, the
        # second one is loaded by core/dotlottie/dotlottie_loader.js the first
        # time a <dotlottie-player> is rendered. Animations are served from
        # static/src/animations.
        'cyllo_web.vis_timeline_lib': [
            'cyllo_web/static/src/lib/gantt/vis-timeline-graph2d.css',
            'cyllo_web/static/src/lib/gantt/vis-timeline-graph2d.js',
        ],
        'cyllo_web.dotlottie_lib': [
            'cyllo_web/static/src/lib/dotlottie/dotlottie-player.js',
        ],
        'cyllo_web.assets_backend_dark': [
            ('include', 'web.assets_web_dark'),
            ('before', 'web/static/src/scss/primary_variables.scss',
             'cyllo_web/static/src/scss/primary_variables.dark.scss'),
            ('before', 'web/static/src/scss/secondary_variables.scss',
             'cyllo_web/static/src/scss/secondary_variables.dark.scss'),
            'cyllo_web/static/src/**/*.dark.*',
            ('remove', 'cyllo_web/static/src/core/public_web/discuss_sidebar.dark.scss'),
        ],
        'web.assets_backend_lazy_dark': [
            # lazy views (activity, graph, pivot) need the same dark variables,
            # otherwise their SCSS compiles with the light palette
            ('before', 'web/static/src/scss/primary_variables.scss',
             'cyllo_web/static/src/scss/primary_variables.dark.scss'),
            ('before', 'web/static/src/scss/secondary_variables.scss',
             'cyllo_web/static/src/scss/secondary_variables.dark.scss'),
            'cyllo_web/static/src/views/activity/activity_controller.dark.scss',
            'cyllo_web/static/src/views/pivot/pivot_view.dark.scss',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'uninstall_hook': 'uninstall_hook',
    'auto_install': ['web'],
    'application': False,
}

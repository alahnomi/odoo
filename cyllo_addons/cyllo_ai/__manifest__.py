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
    "name": "Cyllo AI",
    "summary": "ERP Analytics Chatbot",
    "description": "Adds an AI chatbot that answers business questions in "
                   "natural language, running read-only queries and confirmed "
                   "record updates through a tool-based agent loop on the "
                   "configured LLM. It is also available as a dedicated "
                   "conversation inside Discuss.",
    'version': '3.0.0',
    'author': "Cyllo",
    'company': "Cyllo",
    'maintainer': "Cyllo",
    'website': "https://www.cyllo.com/cyllo-ai",
    "category": "Extra Tools",
    "depends": ['web', 'mail', 'sale', 'cyllo_web'],
    'external_dependencies': {
        'python': ['pymupdf', 'pymupdf4llm', 'pytesseract', 'PIL', 'pandas',
                   'openpyxl', 'xlrd', 'requests'],
        'bin': ['tesseract'],
    },
    'icon': '/cyllo_ai/static/description/icon.svg',
    'post_init_hook': 'post_init_hook',
    "data": [
            'security/cyllo_ai_security.xml',
            'security/ir.access.csv',
            'data/cyllo_llm_data.xml',
            'data/chatbot_session_data.xml',
            'data/cyllo_ai_discuss_data.xml',
            'data/cyllo_ai_skills_data.xml',
            'data/cyllo_ai_agent_data.xml',
            'data/cyllo_ai_document_data.xml',
            'views/cyllo_ai_config_views.xml',
            'views/cyllo_ai_skill_views.xml',
            'views/cyllo_ai_tool_views.xml',
            'views/cyllo_ai_agent_views.xml',
            'views/cyllo_ai_views.xml',
            'views/cyllo_ai_menus.xml',
            'views/cyllo_ai_document_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            # Vendored player; animations are served from static/src/animations.
            # 'cyllo_ai/static/src/lib/dotlottie/dotlottie-player.js',
            'cyllo_ai/static/src/lib/marked/marked.min.js',

            # Shared design tokens; must be listed before the component sheets.
            'cyllo_ai/static/src/scss/cyllo_ai_tokens.scss',

            # Floating chatbot (chatbot_templates.xml).
            'cyllo_ai/static/src/chatbot/chatbot.scss',
            'cyllo_ai/static/src/chatbot/chatbot.js',
            'cyllo_ai/static/src/chatbot/chatbot_templates.xml',

            # User turn (chat_user.xml).
            'cyllo_ai/static/src/chat_user/chat_user.scss',
            'cyllo_ai/static/src/chat_user/chat_user.js',
            'cyllo_ai/static/src/chat_user/chat_user.xml',

            # Assistant turn (chat_response.xml).
            'cyllo_ai/static/src/chat_response/chat_response.scss',
            'cyllo_ai/static/src/chat_response/chat_response.js',
            'cyllo_ai/static/src/chat_response/chat_response.xml',

            # History sidebar (chat_sidebar.xml).
            'cyllo_ai/static/src/chat_sidebar/chat_sidebar.scss',
            'cyllo_ai/static/src/chat_sidebar/chat_sidebar.js',
            'cyllo_ai/static/src/chat_sidebar/chat_sidebar.xml',
            'cyllo_ai/static/src/chat_sidebar/session_rename_dialog.js',
            'cyllo_ai/static/src/chat_sidebar/session_rename_dialog.xml',

            # Full-screen action (chatbot_screen.xml).
            'cyllo_ai/static/src/chatbot_screen/chatbot_screen.scss',
            'cyllo_ai/static/src/chatbot_screen/chatbot_screen.js',
            'cyllo_ai/static/src/chatbot_screen/chatbot_screen.xml',

            # Navbar launcher (ai_systray.xml).
            'cyllo_ai/static/src/systray/ai_systray.scss',
            'cyllo_ai/static/src/systray/ai_systray.js',
            'cyllo_ai/static/src/systray/ai_systray.xml',


            # Catch me up briefing (catch_me_up.xml).
            'cyllo_ai/static/src/catch_me_up/catch_me_up.scss',
            'cyllo_ai/static/src/catch_me_up/catch_me_up.js',
            'cyllo_ai/static/src/catch_me_up/catch_me_up.xml',

            # Skill form "Draft With AI" button, linked tags and the
            # agent/skill/tool registry views.
            'cyllo_ai/static/src/skill_draft/skill_draft.js',
            'cyllo_ai/static/src/skill_draft/skill_draft.xml',
            'cyllo_ai/static/src/skill_draft/skill_icon.js',
            'cyllo_ai/static/src/skill_draft/skill_icon.xml',
            'cyllo_ai/static/src/skill_draft/link_tags.js',
            'cyllo_ai/static/src/skill_draft/registry_views.scss',
        ],
        # cyllo_web replaces web.assets_web_dark with this bundle, which already
        # includes the light backend. Only the token overrides are appended,
        # after the light sheets, so dark values win the cascade.
        'cyllo_web.assets_backend_dark': [
            'cyllo_ai/static/src/scss/cyllo_ai_tokens.dark.scss',
            'cyllo_ai/static/src/chatbot_screen/chatbot_screen.dark.scss',
            'cyllo_ai/static/src/catch_me_up/catch_me_up.dark.scss',
        ],
    },
    'license': 'LGPL-3',
    "installable": True,
    "application": True,
    "auto_install": False
}

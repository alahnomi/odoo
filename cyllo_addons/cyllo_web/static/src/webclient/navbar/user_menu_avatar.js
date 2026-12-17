import { ImStatus } from "@mail/core/common/im_status";
import { UserMenu } from "@web/webclient/user_menu/user_menu";

// Used by the cyllo_web.UserMenu template extension (full avatar + status badge).
Object.assign(UserMenu.components, { ImStatus });

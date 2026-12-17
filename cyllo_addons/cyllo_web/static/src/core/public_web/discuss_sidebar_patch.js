/** @odoo-module **/

import { DiscussSidebar } from "@mail/core/public_web/discuss_sidebar";
import { CylloDiscussSidebar } from "./discuss_sidebar";

// The stock template is replaced by the Cyllo sidebar; expose the component
// to the original `mail.DiscussSidebar` template extension.
Object.assign(DiscussSidebar.components, { CylloDiscussSidebar });

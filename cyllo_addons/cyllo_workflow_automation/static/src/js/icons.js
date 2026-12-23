/** @odoo-module */

export const icons = {
    'Model': '/cyllo_workflow_automation/static/src/img/model-cl.svg',
    'Create': '/cyllo_workflow_automation/static/src/img/node-icons/Create.svg',
    'Search': '/cyllo_workflow_automation/static/src/img/node-icons/Search.svg',
    'Write': '/cyllo_workflow_automation/static/src/img/node-icons/write.svg',
    'Filter': '/cyllo_workflow_automation/static/src/img/node-icons/Filter.svg',
    'Iteration': '/cyllo_workflow_automation/static/src/img/node-icons/iteration.svg',
    'Condition': '/cyllo_workflow_automation/static/src/img/node-icons/condition.svg',
    'Button Click': '/cyllo_workflow_automation/static/src/img/node-icons/Button-click.svg',
    'Code': '/cyllo_workflow_automation/static/src/img/node-icons/code.svg',
    'Follower': '/cyllo_workflow_automation/static/src/img/node-icons/follower.svg',
    'Mail': '/cyllo_workflow_automation/static/src/img/node-icons/mail.svg',
    'SMS': '/cyllo_workflow_automation/static/src/img/node-icons/sms.svg',
    'WhatsApp': '/cyllo_workflow_automation/static/src/img/node-icons/whatsapp.svg',
    'Warning': '/cyllo_workflow_automation/static/src/img/node-icons/warning.svg',
    'Action': '/cyllo_workflow_automation/static/src/img/node-icons/trigger.svg',
    'Activity': '/cyllo_workflow_automation/static/src/img/routine-cl.svg',
    'Loop': '/cyllo_workflow_automation/static/src/img/node-icons/iteration.svg',
    'Window': '/cyllo_workflow_automation/static/src/img/node-icons/window.svg?v=2',
    'Duplicate': '/cyllo_workflow_automation/static/src/img/node-icons/duplicate.svg?v=2',
    'Webhook': '/cyllo_workflow_automation/static/src/img/node-icons/webhook.svg?v=2',
    'Try Catch': '/cyllo_workflow_automation/static/src/img/node-icons/try-catch.svg',
    'Reuse Automation': '/cyllo_workflow_automation/static/src/img/node-icons/reuse-automation.svg',
};

// Remix icon classes used by the canvas nodes and the sidebar block tiles
export const NODE_ICON_CLASSES = {
    model: 'ri-database-2-line',
    trigger: 'ri-flashlight-line',
    'Create': 'ri-add-circle-line',
    'Search': 'ri-search-line',
    'Write': 'ri-edit-line',
    'Condition': 'ri-git-merge-line',
    'Loop': 'ri-repeat-line',
    'Button Click': 'ri-cursor-line',
    'Code': 'ri-code-s-slash-line',
    'Warning': 'ri-error-warning-line',
    'Follower': 'ri-user-follow-line',
    'Mail': 'ri-mail-line',
    'SMS': 'ri-message-2-line',
    'WhatsApp': 'ri-whatsapp-line',
    'Activity': 'ri-calendar-check-line',
    'Reuse Automation': 'ri-recycle-line',
    'Window': 'ri-window-line',
    'Duplicate': 'ri-file-copy-line',
    'Webhook': 'ri-webhook-line',
    'Try Catch': 'ri-shield-check-line',
    default: 'ri-checkbox-blank-circle-line',
};

// Trigger tiles: by trigger type (create / write / unlink / time / field_change / button_click)
export const TRIGGER_ICON_CLASSES = {
    create: 'ri-add-circle-line',
    write: 'ri-edit-line',
    unlink: 'ri-link-unlink',
    time: 'ri-time-line',
    field_change: 'ri-focus-3-line',
    button_click: 'ri-cursor-line',
    default: 'ri-flashlight-line',
};

/** @odoo-module */
import { Dialog } from "@web/core/dialog/dialog";
import { MultiRecordSelector } from "@web/core/record_selectors/multi_record_selector";
import { RecordSelector } from "@web/core/record_selectors/record_selector";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Component, proxy, signal, onMounted, useEffect, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { CheckBox } from "@web/core/checkbox/checkbox";
import {_t} from "@web/core/l10n/translation";
import {ConfirmationDialog} from "@web/core/confirmation_dialog/confirmation_dialog";
import {CylloRecordSelector} from "@cyllo_studio/js/view_editor/dropdown/record_selector/record_selector";
import { CylloStudioDropdown } from "@cyllo_studio/js/view_editor/dropdown/CylloStudioDropdown";
import { rpc } from "@web/core/network/rpc";
const ICONCLASS = ['ri-time-line', 'ri-history-fill', 'ri-discuss-line', 'ri-roadster-line', 'ri-calendar-2-line', 'ri-line-chart-line', 'ri-folder-chart-line', 'ri-team-fill', 'ri-user-2-fill', 'ri-pie-chart-2-fill', 'ri-image-2-fill', 'ri-tools-fill', 'ri-store-2-fill', 'ri-notification-3-fill', 'ri-arrow-up-line', 'ri-arrow-right-up-line', 'ri-arrow-left-up-line', 'ri-arrow-up-down-fill', 'ri-medal-line', 'ri-store-3-fill', 'ri-database-line', 'ri-wallet-3-fill', 'ri-coupon-3-line', 'ri-thumb-up-line', 'ri-group-line', 'ri-contacts-book-line', 'ri-global-line', 'ri-funds-box-fill', 'ri-mail-line', 'ri-briefcase-4-line', 'ri-shake-hands-line', 'ri-megaphone-fill', 'ri-pencil-fill', 'ri-bank-card-line', 'ri-contacts-book-2-line', 'ri-book-fill', 'ri-customer-service-fill', 'ri-dashboard-3-line', 'ri-survey-line', 'ri-hand-heart-fill', 'ri-map-pin-line', 'ri-pushpin-fill', 'ri-truck-line', 'ri-filter-fill', 'ri-emotion-happy-line'];

/**
 * Component for creating a new menu item.
 * Handles form state, validation, and RPC calls to create the menu in the backend.
 */

export class MenuCreationDialog extends Component {
    setup() {
        var self = this
        this.orm = useService("orm");
        this.action = useService("action");
        this.menuService = useService("menu");
        this.rpc = rpc;
        this.menuRef = signal.ref()
        this.dialog = useService("dialog");
        this.state = proxy({
            resId: false,
            actionID: false,
            ActionType: false,
            ParentMenu: this.props.ParentMenu ? this.props.ParentMenu : this.menuService.getCurrentApp()?.id ?? false,
            group_ids: [],
            MenuParent: false,
            ActiveMenu: true,
            model_name: '',
            boxChecked : false,
            description : '',
            menuResId:false,
            IconImage: 'ri-time-line',
            types: '',
        })
        this.state.ParentMenus = this.orm.searchRead('ir.ui.menu',
            []
            , ['id', 'name', 'group_ids', 'active']).then(data => {});

        this.notification = useService("notification");

        onMounted(() => {
            const modalHeader = document.body.querySelector('.modal-header');
            modalHeader.setAttribute('class', 'modal-header-no-drag');
            const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'))
        })
    }
      /**
     * Updates the resId state for the selected menu item.
     */
    onUpdate(resId, self) {
        self.state.resId = resId
    }

    /**
     * Validates and handles user input for the model name.
     * Prevents special characters and updates the state for checkbox activation.
     */

    onInputModelName(ev) {
        var input_type = document.getElementById('model_name');
        if (input_type.value == '') {
            this.state.boxChecked = false
        }
        if (this.state.modelname != '' && this.state.description != '' && this.state.boxValue == true) {
            this.state.boxChecked = true
        }
        var specialCharPattern = /[!@#$%^&*(),?":{}|<>]/;
        if (input_type.value.length>0){
            input_type.style.borderBottom = '1px solid #353535';
        }
        if (specialCharPattern.test(input_type.value)) {
            this.notification.add(_t("Special characters are not allowed"), {
                type: "danger",
            });
        }
    }

    /**
     * Validates and handles user input for the menu description.
     * Prevents special characters and updates the checkbox state.
     */

    onInputDescription(ev) {
        var input_type = document.getElementById('name_desc');
        if (input_type.value == '') {
            this.state.boxChecked = false
        }
        if (this.state.modelname != '' && this.state.description != '' && this.state.boxValue == true) {
            this.state.boxChecked = true
        }
        if (input_type.value.length>0){
            input_type.style.borderBottom = '1px solid #353535';
        }
        var specialCharPattern = /[!@#$%^&*()?":{}|<>]/;
        if (specialCharPattern.test(input_type.value)) {
            this.notification.add(_t("Special characters are not allowed"), {
                type: "danger",
            });
        }
    }
    /**
     * Confirms menu creation via RPC and reloads the page.
     * If menu name is empty, shows an AlertDialog.
     */
    async OnclickConfirmDialogue(ev){
        if (document.querySelector('.menu-name').value) {
            const data = await this.rpc("/cyllo_studio/menuitem/confirm", {
                method: 'menu_confirm',
                args: [],
                kwargs: {
                    menuName: document.querySelector('.menu-name').value,
                    isParent: this.state.MenuParent,
                    ActiveMenu: this.state.ActiveMenu,
                    ParentMenu: this.state.ParentMenu,
                    groups: this.state.group_ids,
                    ActionType: this.state.ActionType,
                    ActionModel: this.state.actionID,
                    resId : this.state.resId,
                    model_name: this.state.model_name,
                    description : this.state.description,
                    menuResId: this.state.menuResId,
                    IconImage: this.state.IconImage
                }
            })
            this.props.close()
            if (this.props.onEmbeddedSave) {
                // Opened from the Edit Menu dialog: the menu is already
                // created server-side by the RPC above. Go back to Edit
                // Menu without refreshing the page; it reloads its tree
                // from the menu service and saves order on its Confirm.
                await this.props.onEmbeddedSave();
            } else {
                this.action.doAction('studio_reload')
                window.location.reload()
            }
            return data
        } else {
            var message = "Menu Name is required";
            this.dialog.add(AlertDialog, { body: message });
        }
    }
    /**
     * Opens a dialog to create a child menu item.
     */
    addChild(ev, ParentMenu) {
        if(!ParentMenu && !this.menuService.getCurrentApp()?.id){
            return this.notification.add({
                    title: _t("Validation Error"),
                    message: "Unable to complete the process.",
                    description: "You can't add menu to this model",
                    type: "notification_panel",
                    notificationType: "warning",
                });
        }
        var data = this.dialog.add(MenuCreationDialog, {
            isParent: "sibling",
            title: 'Menu Items Creation',
            ParentMenu: ParentMenu ? ParentMenu.id : this.menuService.getCurrentApp().id
        });
    }

    get actionTypeOptions() {
        return [
            { value: "", label: "Select an option" },
            { value: "new_model", label: "New Model" },
            { value: "existing_model", label: "Existing Model" },
        ];
    }

    static template = "cyllo_studio.MenuCreationDialog";
    props = useProps({
        title: t.any().optional("Menu Items Creation"),
        isParent: t.any().optional(),
        actionModel: t.any().optional(),
        ParentMenu: t.any().optional(),
        close: t.any().optional(),
        isCreate: t.any().optional(),
        onEmbeddedSave: t.any().optional(),
    });
    static components = { Dialog, MultiRecordSelector, RecordSelector, CheckBox, CylloRecordSelector, CylloStudioDropdown };
}

export class MenuConfigurationDialog extends Component {
    async setup() {
        var self = this
        this.orm = useService("orm");
        this.action = useService("action");
        this.rpc = rpc;
        this.menuService = useService("menu");
        this.data = {}
        this.menuRef = signal.ref()
        this.selectionValuesRef = signal.ref()
        this.dialogService = useService("dialog")
        this.notification = useService("effect")
        this.state = proxy({
            group_ids: [],
            menuName: this.props.menuName || "",
            ActiveMenu: this.props.Menu.active ? this.props.Menu.active : false,
            actionID: this.props.Menu.actionID || false,
            ActionType: this.props.Menu.actionModel || false,
            SiblingPosition: {},
            ParentChange: false,
            menuDetails: false,
            ChildParentMenu: false,
            ParentMenu: this.props.ParentMenu ? this.props.ParentMenu : this.menuService.getCurrentApp(),
            Parents: [],
            types:'',
            isParent: this.props.isParent,
        })

        onMounted(async() => {
    const modalHeader = document.body.querySelector('.modal-header');
    modalHeader.setAttribute('class', 'modal-header-no-drag');
    const menuData = await this.orm.read('ir.ui.menu', [this.props.Menu.id], ['group_ids']);
    this.state.group_ids = menuData[0].group_ids;
    if (this.selectionValuesRef()) {
        const container = this.selectionValuesRef();

        // Destroy existing sortable if any
        const existingSortable = Sortable.get(container);
        if (existingSortable) existingSortable.destroy();

        Sortable.create(container, {
            animation: 150,
            ghostClass: 'sortable-ghost',

            onEnd: function(evt) {
                var elements = container.querySelectorAll('.SiblingMenu');
                elements.forEach(function(element, index) {
                    var Fields = element.attributes.value ? element.attributes.value.value : [null];
                    self.state.SiblingPosition[index] = Fields;
                });
            },
        });
    }
})
        useEffect((ev)=> {
            this.selected_parent(ev, this.state.ParentMenu)
        }, ()=> [this.state.ParentMenu])
    }
    selected_parent(ev, ParentMenus) {
        if (!ParentMenus) {
            this.state.isParent = "sibling";
        }
    }
    get actionTypeOptions() {
        return [
            { value: "", label: "Select an option" },
            { value: "ir.actions.act_window", label: "ir.actions.act_window" },
            { value: "ir.actions.client", label: "ir.actions.client" },
            { value: "ir.actions.report", label: "ir.actions.report" },
            { value: "ir.actions.act_url", label: "ir.actions.act_url" },
            { value: "ir.actions.server", label: "ir.actions.server" },
        ];
    }

    _onActionTypeChange(ev) {
        const value = ev && ev.target ? ev.target.value : ev;
        const actionType = value === '' || value === undefined || value === null ? false : value;

        this.state.ActionType = actionType;

        this.props.Menu.actionModel = actionType;

        // Clear action ID when action type is cleared
        if (!actionType) {
            this.state.actionID = false;
            this.props.Menu.actionID = false;
        }
    }

    /**
     * Deletes a child menu item after confirmation.
 * @param {number} menuId - The ID of the menu to delete
 */
async deleteMenu(menuId) {
    const self = this;
    // Show confirmation dialog
    this.dialogService.add(ConfirmationDialog, {
        title: _t("Delete Menu"),
        body: _t("Are you sure want to delete this menu item? This action cannot be undone."),
        confirm: async () => {
            try {
                const result = await this.rpc("/cyllo_studio/menuitem/delete", {
                    method: 'delete_menu',
                    menuId: menuId
                });

                if (result.success) {
                 this.notification.add({
                    title: _t("Deleted"),
                    message: "Deleted Menu",
                    description: "Successfully Deleted Menu",
                    type: "notification_panel",
                    notificationType: "success",
                });

                    // Remove the menu from childrenTree
                    if (this.props.Menu.childrenTree) {
                        const index = this.props.Menu.childrenTree.findIndex(m => m.id === menuId);
                        if (index !== -1) {
                            this.props.Menu.childrenTree.splice(index, 1);
                        }
                    }
                } else {
                    this.notification.add(_t("Failed to delete menu"), {
                        type: "danger",
                    });
                }
            } catch (error) {
                console.error("Error deleting menu:", error);
                this.notification.add(_t("An error occurred while deleting the menu"), {
                    type: "danger",
                });
            }
        },
        cancel: () => {}
    });
}
    async OnclickConfirmDialogue(ev){
        var MenuPosition = this.state.SiblingPosition
        if (Object.entries(MenuPosition).length <= 1) {
            var elements = document.querySelectorAll('.SiblingMenu');
            elements.forEach(function(element, index) {
                var Fields = element.attributes.value ? element.attributes.value.value : [null]
                MenuPosition[index] =  Fields;
            })
        }
        const payload = {
            menuId: this.props.Menu.id,
            menuName: document.querySelector('.MenuName').value,
            MenuPosition,
            parentId: this.state.ParentMenu?.id ?? this.props.ParentMenu?.id ?? false,
            groups: [...this.state.group_ids],
            ActiveMenu: this.state.ActiveMenu,
            ActionType: this.state.ActionType === '' ? false : this.state.ActionType,
            actionID: this.state.actionID || false,
        };
        const result = await this.rpc("/cyllo_studio/move/childmenuitem", {
            method: 'move_child_menu',
            args: [],
            kwargs: {
                MenuName: payload.menuName,
                MenuPosition,
                ParentChange: this.state.ParentChange,
                Menu: this.props.Menu,
                ParentMenu: this.props.ParentMenu,
                groups: this.state.group_ids,
                ActiveMenu: this.state.ActiveMenu,
                ActionType: this.state.ActionType === '' ? false : this.state.ActionType,
                ActionModel: this.state.actionID || false,
                isCreate: this.props.isCreate
            }
        })
        this.props.close()
        if (this.props.onEmbeddedSave) {
            // Opened from the Edit Menu dialog: this menu is saved. Go
            // back to Edit Menu (no page refresh); it applies these
            // values to its staged tree and persists order/parent on
            // its own Confirm.
            await this.props.onEmbeddedSave(payload);
        } else {
            this.action.doAction('studio_reload')
            window.location.reload()
        }
    }
    addChild(ev, ParentMenu) {
        var data = this.dialogService.add(MenuCreationDialog, {
            isParent: "sibling",
            title: 'Menu Items Creation',
            ParentMenu: ParentMenu ? ParentMenu.id : this.menuService.getCurrentApp().id
        });
    }

    static template = "cyllo_studio.MenuConfigurationDialog";
    props = useProps({
        title: t.any().optional("Menu Items Configuration"),
        isParent: t.any().optional(),
        Menu: t.any().optional(),
        menuName: t.any().optional(),
        ParentMenu: t.any().optional(),
        ParentMenus: t.any().optional(),
        Siblings: t.any().optional(),
        close: t.any().optional(),
        onEmbeddedSave: t.any().optional(),
    });
    static components = { Dialog, RecordSelector, MultiRecordSelector, CheckBox, CylloRecordSelector, CylloStudioDropdown };

}

// new parent config
export class ParentMenuConfigurationDialog extends Component {
    props = useProps({
        isParent: t.any().optional(),
        title: t.any().optional("Parent Menu Items Configuration"),
        Menu: t.any().optional(),
        menuName: t.any().optional(),
        ParentMenu: t.any().optional(),
        ParentMenus: t.any().optional(),
        Siblings: t.any().optional(),
        close: t.any().optional(),
    });
    async setup() {
        var self = this
        this.orm = useService("orm");
        this.action = useService("action");
        this.rpc = rpc;
        this.menuService = useService("menu");
        this.inputRef = signal.ref();
        this.iconBoxRef = signal.ref()
        this.inputRefButton = signal.ref();
        this.state = proxy({
            group_ids: [],
            ActiveMenu: false,
            actionID: this.props.ParentMenu.actionID,
            ActionType: this.props.ParentMenu.actionModel,
            SiblingPosition: {},
            ParentChange: false,
            menuDetails: false,
            ChildParentMenu: false,
            Parents: [],
            iconVisible: false,
            iconSelectionVisible: false,
            iconToggle:false,
            uploadFile: false,

        })
        this.state.iconDefault = this.props.ParentMenu.webIconDataMimetype ? this.props.ParentMenu.webIconData : this.props.ParentMenu.webIcon

        onMounted(()=>{
            const modalHeader = document.body.querySelector('.modal-header');
            modalHeader.setAttribute('class', 'modal-header-no-drag');

            document.body.addEventListener('click', (el)=> {
                if(this.state.iconToggle && !this.iconBoxRef()?.contains(el.target)){
                    this.state.iconToggle = false
                }
                if(el.target.parentElement.parentElement.id==='iconButton'||el.target.parentElement.id){
                    this.state.iconToggle = true
                }
            })
        })

        this.state.menuDetails = await this.orm.read('ir.ui.menu',
            [
                this.props.ParentMenu.id
            ]
            , ['id', 'name', 'group_ids', 'active'])
            this.state.group_ids = this.state.menuDetails[0].group_ids
            this.state.ActiveMenu = this.state.menuDetails[0].active

    }
    get IconClass(){
        return ICONCLASS
    }

    get previewImageSrc(){
        if (this.state.imageUrl) {
            return this.state.imageUrl;
        }
        const data = this.props.ParentMenu?.webIconData;
        if (!data || typeof data !== 'string') {
            return false;
        }
        // Plain URLs / paths are used as they are.
        if (!data.startsWith('data:') && (data.startsWith('/') || data.startsWith('http'))) {
            return data;
        }
        // Either a full data URI or bare base64. Whatever label it carries
        // ("data:None;base64,", "data:image/png;base64," on SVG bytes, no label
        // at all), decide the mimetype from the payload itself: a wrong label
        // makes the browser draw nothing (broken image).
        const payload = (data.startsWith('data:') ? data.slice(data.indexOf(',') + 1) : data)
            .replace(/\s/g, '');
        const sniffed = payload.startsWith('PHN2') || payload.startsWith('PD94') ? 'image/svg+xml'
            : payload.startsWith('iVBOR') ? 'image/png'
            : payload.startsWith('/9j/') ? 'image/jpeg'
            : payload.startsWith('R0lGOD') ? 'image/gif'
            : payload.startsWith('UklGR') ? 'image/webp'
            : '';
        if (data.startsWith('data:') && !sniffed) {
            return data;
        }
        const mimetype = sniffed || this.props.ParentMenu?.webIconDataMimetype || 'image/png';
        return `data:${mimetype};base64,${payload}`;
    }

    /** The inline icon could not be drawn: fall back to the stored menu icon once. */
    onPreviewImageError(ev) {
        const id = this.props.ParentMenu?.id;
        const img = ev.target;
        if (!id || img.dataset.fallbackTried) {
            return;
        }
        img.dataset.fallbackTried = "1";
        img.src = `/web/image/ir.ui.menu/${id}/web_icon_data`;
    }

    get previewFontIcon(){
        if (this.previewImageSrc) {
            return false;
        }
        const candidate = this.state.iconDefault || this.props.ParentMenu?.webIcon;
        if (!candidate || typeof candidate !== 'string') {
            return false;
        }
        if (candidate.includes('/') || candidate.startsWith('data:')) {
            return false;
        }
        return candidate;
    }

    async AppIconUpload(ev) {
        const inputImage = this.inputRef()
        const inputRefButton = this.inputRefButton();

        let file_from_main;
        let file_from_upload;

        if (inputImage) {
            file_from_main = inputImage.files[0];
        }
        if (inputRefButton) {
            file_from_upload = inputRefButton.files[0];
        }

        this.state.iconDefault = ''
        var self = this

        if (file_from_main) {
            this.state.HideLabel = true
            this.state.imageUrl = URL.createObjectURL(file_from_main)
            const reader = new FileReader();
            reader.onload = async function(e) {
                const binaryData = e.target.result;
                const image = new Image();
                image.src = binaryData;
                self.state.IconImage = binaryData
                self.state.isImageUploaded = true;
            };
            reader.readAsDataURL(file_from_main);
        }

        if (file_from_upload) {
            this.state.imageLabel = true
            this.state.imageUrl = URL.createObjectURL(file_from_upload)
            this.state.HideLabel = true
            const reader = new FileReader();
            reader.onload = async function(e) {
                const binaryData = e.target.result;
                const image = new Image();
                image.src = binaryData;
                self.state.IconImage = binaryData
                self.state.isImageUploaded = true;
            };
            reader.readAsDataURL(file_from_upload);
            this.state.uploadFile = true
        }
    }

    onClickKpiIcon(){
        this.state.iconVisible = !this.state.iconVisible;
        this.state.iconSelectionVisible = !this.state.iconSelectionVisible;
    }
    onCloseKpiIcon(){
        this.state.iconSelectionVisible = !this.state.iconSelectionVisible;
    }
    selectIcon(className){
         this.state.iconSelectionVisible = !this.state.iconSelectionVisible;
         this.state.iconDefault = className
         this.props.ParentMenu.webIconDataMimetype = ''
         this.props.ParentMenu.webIconData = ''
         this.state.IconImage = ""
         this.state.imageUrl = ''
         this.state.iconToggle = false
         this.state.uploadFile = true;
    }
    handleIconVisible(){
        this.state.iconToggle = true
    }
    async OnclickConfirmDialogueParentMenu(ev){
        let iconImage = ''
        if(this.state.iconDefault!==this.props.ParentMenu.webIcon){
            iconImage = this.state.iconDefault ? this.state.iconDefault : this.state.IconImage
        }
        if (this.state.uploadFile === true) {
            const result = await this.rpc("/cyllo_studio/parentmenuitem", {
                method: 'parent_menu',
                args: [],
                kwargs: {
                    MenuName: document.querySelector('.MenuName').value,
                    IconImage: iconImage,
                    ParentMenu: this.props.ParentMenu,
                    groups: this.state.group_ids,
                    ActiveMenu: this.state.ActiveMenu,
                    ActionType: this.state.ActionType,
                    ActionModel: this.state.actionID
                }
            })
        } else {
            const result = await this.rpc("/cyllo_studio/parentmenuitem", {
                method: 'parent_menu',
                args: [],
                kwargs: {
                    MenuName: document.querySelector('.MenuName').value,
                    ParentMenu: this.props.ParentMenu,
                    groups: this.state.group_ids,
                    ActiveMenu: this.state.ActiveMenu,
                    ActionType: this.state.ActionType,
                    ActionModel: this.state.actionID
                }
            })
        }
        this.props.close()
        this.action.doAction('reload')
    }
}
// Define the template and components for the ParentMenuConfigurationDialog component
ParentMenuConfigurationDialog.template = "cyllo_studio.ParentMenuConfigurationDialog";
ParentMenuConfigurationDialog.components = { Dialog, MultiRecordSelector, RecordSelector, CheckBox, CylloRecordSelector };

/* ------------------------------------------------------------------ */
/* Edit Menu dialog (Studio top bar)                                   */
/*                                                                     */
/* Stages every change locally (create / rename / icon / re-parent /   */
/* reorder / delete) on a deep copy of the current app's menu tree.    */
/* Nothing is written until Confirm, which sends the final tree to     */
/* /cyllo_studio/menuitem/apply in one RPC; Discard just closes.       */
/* ------------------------------------------------------------------ */

const MENU_TREE_MAX_DEPTH = 3;

function _normalizeMenuNode(node) {
    const normalized = {
        id: node.id,
        name: node.name || "",
        webIcon: (node.webIcon || "").split(",")[0] || "",
        // Fields the legacy menu dialogs (MenuConfigurationDialog /
        // ParentMenuConfigurationDialog) read from their Menu prop.
        actionID: node.actionID || false,
        actionModel: node.actionModel || false,
        active: node.active !== undefined && node.active !== null ? node.active : true,
        xmlid: node.xmlid || "",
        appID: node.appID || false,
        webIconData: node.webIconData || false,
        webIconDataMimetype: node.webIconDataMimetype || false,
        isNew: false,
        children: (node.childrenTree || []).map((child) => _normalizeMenuNode(child)),
    };
    // Legacy dialogs/templates walk .childrenTree; keep it aliased to the
    // same array as .children so both views always agree.
    normalized.childrenTree = normalized.children;
    return normalized;
}

export class MenuEditRowDialog extends Component {
    setup() {
        this.state = proxy({
            name: this.props.name || "",
            webIcon: this.props.webIcon || "",
            parentValue: this.props.parentValue || "root",
        });
    }
    get IconClass() {
        return ICONCLASS;
    }
    selectIcon(className) {
        this.state.webIcon = className;
    }
    save() {
        const name = (this.state.name || "").trim();
        if (!name) {
            return;
        }
        this.props.onSave({
            name,
            webIcon: (this.state.webIcon || "").trim(),
            parentValue: this.state.parentValue,
        });
        this.props.close();
    }
    static template = "cyllo_studio.MenuEditRowDialog";
    props = useProps({
        title: t.any().optional("Edit Menu Item"),
        close: t.any().optional(),
        name: t.any().optional(),
        webIcon: t.any().optional(),
        parentValue: t.any().optional(),
        parents: t.any().optional(),
        onSave: t.any().optional(),
    });
    static components = { Dialog };
}

export class MenuEditNode extends Component {
    static template = "cyllo_studio.MenuEditNode";
    props = useProps();
}
// Self-registered after the class body (a static field cannot reference
// the class being defined) so the node template can recurse.
MenuEditNode.components = { MenuEditNode };

export class MenuEditDialog extends Component {
    setup() {
        this.menuService = useService("menu");
        this.dialogService = useService("dialog");
        this.notification = useService("notification");
        this.rpc = rpc;
        this.treeRef = signal.ref();

        const appTree = this.menuService.getMenuAsTree(this.props.appId);
        this.state = proxy({
            tree: ((appTree && appTree.childrenTree) || []).map(_normalizeMenuNode),
            deletedIds: [],
            counter: 0,
            version: 0,
            saving: false,
        });

        useEffect(() => {
            this.initSortables();
        }, () => [this.state.version]);
    }

    /* ---------------- tree helpers (operate on the local copy) ---------------- */

    findNode(id, list = this.state.tree) {
        for (const node of list) {
            if (String(node.id) === String(id)) {
                return node;
            }
            const hit = this.findNode(id, node.children || []);
            if (hit) {
                return hit;
            }
        }
        return null;
    }

    findParent(id, list = this.state.tree, parentKey = "root") {
        for (let i = 0; i < list.length; i++) {
            if (String(list[i].id) === String(id)) {
                return { list, index: i, parentKey, node: list[i] };
            }
            const hit = this.findParent(id, list[i].children || [], list[i].id);
            if (hit) {
                return hit;
            }
        }
        return null;
    }

    childrenOf(parentKey) {
        if (parentKey === "root") {
            return this.state.tree;
        }
        const parent = this.findNode(parentKey);
        return parent ? parent.children : this.state.tree;
    }

    subtreeHeight(node) {
        if (!node.children || !node.children.length) {
            return 1;
        }
        return 1 + Math.max(...node.children.map((c) => this.subtreeHeight(c)));
    }

    isDescendantOf(node, ancestorId) {
        if (!node) {
            return false;
        }
        if (String(node.id) === String(ancestorId)) {
            return true;
        }
        return (node.children || []).some((child) => child.id === ancestorId || this.isDescendantOf(child, ancestorId));
    }

    collectIds(node, acc = []) {
        if (typeof node.id === "number") {
            acc.push(node.id);
        }
        for (const child of node.children || []) {
            this.collectIds(child, acc);
        }
        return acc;
    }

    /* ---------------- actions ---------------- */

    addMenu() {
        // Creation goes through the legacy MenuCreationDialog (same popup
        // the inline "Add Menu" used). Opened from here it saves the new
        // menu immediately (its own RPC, as before) but does NOT refresh
        // the page: it closes, we reload the menu service and merge the
        // new menu into the staged tree, and the Edit Menu Confirm then
        // saves order/positions.
        this.dialogService.add(MenuCreationDialog, {
            isParent: "sibling",
            title: 'Menu Items Creation',
            ParentMenu: this.props.appId,
            isCreate: true,
            onEmbeddedSave: async () => {
                await this.refreshTreePreservingStaged();
            },
        });
    }

    /** Apply a legacy MenuConfigurationDialog save to the staged tree. */
    applyConfigPayload(realNode, menuClone, payload, isParentMenu) {
        realNode.name = payload.menuName;
        realNode.active = payload.ActiveMenu;
        realNode.actionID = payload.actionID;
        realNode.actionModel = payload.ActionType;
        realNode.group_ids = payload.groups;
        if (isParentMenu) {
            // Children add/delete/reorder done in the old popup (on the
            // clone) becomes the staged children list.
            const byId = new Map((realNode.children || []).map((c) => [String(c.id), c]));
            realNode.children = (menuClone.childrenTree || [])
                .map((c) => byId.get(String(c.id)))
                .filter(Boolean);
        } else {
            let targetParentKey = "root";
            if (payload.parentId && String(payload.parentId) !== String(realNode.id)) {
                targetParentKey = String(payload.parentId) === String(this.props.appId)
                    ? "root"
                    : payload.parentId;
            }
            const current = this.findParent(realNode.id);
            if (current && String(current.parentKey) !== String(targetParentKey)) {
                const [moved] = current.list.splice(current.index, 1);
                this.childrenOf(targetParentKey).push(moved);
            }
            const order = new Map();
            Object.entries(payload.MenuPosition || {}).forEach(([index, id]) => {
                order.set(String(id), parseInt(index, 10));
            });
            if (order.size) {
                const list = this.childrenOf(targetParentKey);
                list.sort((a, b) =>
                    (order.get(String(a.id)) ?? 999) - (order.get(String(b.id)) ?? 999));
            }
        }
        realNode.childrenTree = realNode.children;
        this.state.version++;
    }

    /** Reload menus from the server (after an embedded legacy popup saved)
     *  and merge the fresh tree with the staged order/parents/deletions. */
    async refreshTreePreservingStaged() {
        const stagedInfo = new Map();
        const walkStaged = (list, parentKey) => {
            (list || []).forEach((node, index) => {
                if (typeof node.id === "number") {
                    stagedInfo.set(node.id, { parentKey: String(parentKey), index });
                }
                walkStaged(node.children || [], node.id);
            });
        };
        walkStaged(this.state.tree, "root");

        await this.menuService.reload();
        const appTree = this.menuService.getMenuAsTree(this.props.appId);
        const fresh = ((appTree && appTree.childrenTree) || []).map(_normalizeMenuNode);

        const freshById = new Map();
        const freshParent = new Map(); // id -> {list, parentKey}
        const rebuildIndex = () => {
            freshById.clear();
            freshParent.clear();
            const walk = (list, parentKey) => {
                (list || []).forEach((node) => {
                    freshById.set(node.id, node);
                    freshParent.set(node.id, { list, parentKey: String(parentKey) });
                    walk(node.children || [], node.id);
                });
            };
            walk(fresh, "root");
        };
        rebuildIndex();

        // Staged deletions are not on the server yet: drop them from fresh.
        for (const deletedId of this.state.deletedIds) {
            const loc = freshParent.get(deletedId);
            if (loc) {
                const index = loc.list.findIndex((n) => String(n.id) === String(deletedId));
                if (index >= 0) {
                    loc.list.splice(index, 1);
                }
            }
        }
        rebuildIndex();

        // Staged re-parents.
        for (const [id, info] of stagedInfo) {
            const node = freshById.get(id);
            const loc = freshParent.get(id);
            if (!node || !loc || String(loc.parentKey) === String(info.parentKey)) {
                continue;
            }
            loc.list.splice(loc.list.indexOf(node), 1);
            const targetList = info.parentKey === "root"
                ? fresh
                : (freshById.get(Number(info.parentKey))?.children || fresh);
            targetList.splice(Math.min(info.index, targetList.length), 0, node);
            rebuildIndex();
        }

        // Staged sibling order (fresh-only nodes keep server order at the end).
        const sortList = (list) => {
            list.forEach((node, index) => { node._serverIndex = index; });
            list.sort((a, b) => {
                const ai = stagedInfo.get(a.id)?.index ?? (1000 + a._serverIndex);
                const bi = stagedInfo.get(b.id)?.index ?? (1000 + b._serverIndex);
                return ai - bi;
            });
            list.forEach((node) => {
                delete node._serverIndex;
                node.childrenTree = node.children;
                sortList(node.children || []);
            });
        };
        sortList(fresh);
        this.state.tree = fresh;
        this.state.version++;
    }

    /** Rebuild the local tree from the dragged DOM.
     *
     * SortableJS physically moves the row element; the indices in its
     * events proved unreliable (evt.to can be undefined on some drops,
     * which silently left the staged state in the old order while the
     * screen showed the new one — so Confirm saved the wrong position).
     * The DOM is what the user sees, so after every drop we re-read the
     * tree from it and keep the staged state in sync WITHOUT re-rendering
     * (no version bump), preserving the visible order as-is. */
    syncStateFromDom() {
        const root = this.treeRef();
        if (!root) {
            return;
        }
        // Index every staged node BEFORE reassigning any children array.
        // Looking nodes up in the live tree while rebuilding it dropped
        // cross-parent moves: once the source parent (processed earlier
        // in DOM order) was rebuilt without the moved node, findNode()
        // could no longer find it under the target parent (e.g. a newly
        // created menu at the end of the tree), so it vanished from the
        // staged state and Confirm never sent it to the server.
        const byId = new Map();
        const indexNodes = (list) => {
            (list || []).forEach((node) => {
                byId.set(String(node.id), node);
                indexNodes(node.children || []);
            });
        };
        indexNodes(this.state.tree);
        const read = (listEl) => {
            if (!listEl) {
                return [];
            }
            return [...listEl.querySelectorAll(':scope > .menu-tree-node')].map((wrapper) => {
                const node = byId.get(String(wrapper.dataset.menuId));
                if (!node) {
                    return null;
                }
                node.children = read(wrapper.querySelector(':scope > .menu-tree-list'));
                node.childrenTree = node.children;
                return node;
            }).filter(Boolean);
        };
        const rootList = root.querySelector(':scope > .menu-tree-list');
        const synced = read(rootList);
        if (synced.length) {
            this.state.tree = synced;
        }
    }

    deleteNode(node) {
        this.dialogService.add(ConfirmationDialog, {
            title: _t("Delete Menu"),
            body: _t("Are you sure you want to delete this menu item? This action cannot be undone."),
            confirm: () => {
                const located = this.findParent(node.id);
                if (!located) {
                    return;
                }
                const [removed] = located.list.splice(located.index, 1);
                for (const id of this.collectIds(removed)) {
                    if (!this.state.deletedIds.includes(id)) {
                        this.state.deletedIds.push(id);
                    }
                }
                this.state.version++;
            },
            cancel: () => {},
        });
    }

    openEdit(node) {
        // Editing a row opens the legacy popups, exactly as the inline
        // pencil in the old editable strip did:
        //  - node with children (a parent/main menu): the
        //    MenuConfigurationDialog "children" variant
        //    (ParentMenuCust in studio_menu_sidebar.js), which also lists
        //    its children with add/delete.
        //  - leaf/sub-menu: the MenuConfigurationDialog "sibling" variant
        //    (ChildMenuCust), with its sibling drag list.
        // (The app root itself still uses ParentMenuConfigurationDialog —
        // e.g. the launchpad's edit-app tile — unchanged.)
        //
        // The dialogs receive deep clones (they mutate their props): their
        // Confirm saves that menu through its own RPC as before, but
        // instead of refreshing the page it closes and hands the saved
        // values back via onEmbeddedSave, so we return to this Edit Menu
        // dialog and its Confirm persists order/parent for the whole tree.
        const clone = (obj) => JSON.parse(JSON.stringify(obj));
        const menuClone = clone(node);
        const located = this.findParent(node.id);
        const isParentMenu = (node.children || []).length > 0;
        const onEmbeddedSave = async (payload) => {
            this.applyConfigPayload(node, menuClone, payload, isParentMenu);
        };
        if (isParentMenu) {
            this.dialogService.add(MenuConfigurationDialog, {
                isParent: "children",
                title: 'Menu Items Configuration',
                Menu: menuClone,
                menuName: node.name,
                ParentMenu: menuClone,
                ParentMenus: this.state.tree,
                onEmbeddedSave,
            });
        } else {
            const parentReal = located && located.parentKey !== "root"
                ? this.findNode(located.parentKey)
                : this.menuService.getMenuAsTree(this.props.appId);
            this.dialogService.add(MenuConfigurationDialog, {
                isParent: "sibling",
                title: 'Menu Items Configuration',
                Menu: menuClone,
                menuName: node.name,
                ParentMenu: clone(parentReal),
                ParentMenus: this.state.tree,
                onEmbeddedSave,
            });
        }
    }

    initSortables() {
        const root = this.treeRef();
        if (!root || !window.Sortable) {
            return;
        }
        root.querySelectorAll(".menu-tree-list").forEach((list) => {
            Sortable.get(list)?.destroy();
            Sortable.create(list, {
                animation: 150,
                ghostClass: "sortable-ghost",
                handle: ".menu-tree-drag",
                draggable: "> .menu-tree-node",
                group: "cy-menu-tree",
                onMove: (evt) => {
                    if (!evt.to || !evt.dragged) {
                        return false;
                    }
                    const dragged = evt.dragged;
                    if (dragged.contains(evt.to)) {
                        return false;
                    }
                    const targetDepth = parseInt(list.dataset.depth || "1", 10);
                    const node = this.findNode(dragged.dataset.menuId);
                    if (!node) {
                        return true;
                    }
                    return targetDepth + this.subtreeHeight(node) - 1 <= MENU_TREE_MAX_DEPTH;
                },
                onEnd: (evt) => {
                    // Re-read the tree from the DOM Sortable just produced;
                    // do NOT bump state.version (no re-render), so the
                    // visible order is preserved exactly as dropped.
                    this.syncStateFromDom();
                },
            });
        });
    }

    flatten() {
        const entries = [];
        const walk = (list, parentId, depth) => {
            list.forEach((node, index) => {
                entries.push({
                    id: node.id,
                    name: node.name,
                    parent_id: parentId,
                    sequence: (index + 1) * 10,
                    depth,
                    web_icon: node.webIcon || null,
                });
                walk(node.children || [], node.id, depth + 1);
            });
        };
        walk(this.state.tree, this.props.appId, 1);
        return entries;
    }

    async confirm() {
        if (this.state.saving) {
            return;
        }
        this.state.saving = true;
        try {
            this.syncStateFromDom();
            const result = await this.rpc("/cyllo_studio/menuitem/apply", {
                menus: this.flatten(),
                deleted_ids: [...this.state.deletedIds],
            });
            if (!result || !result.success) {
                throw new Error("Menu save failed");
            }
            await this.menuService.reload();
            this.props.close();
        } catch (err) {
            console.error("Edit Menu: save failed", err);
            this.notification.add(_t("Failed to save menus. No changes were confirmed."), { type: "danger" });
        } finally {
            this.state.saving = false;
        }
    }

    discard() {
        this.props.close();
    }

    static template = "cyllo_studio.MenuEditDialog";
    props = useProps({
        title: t.any().optional("Edit Menu"),
        close: t.any().optional(),
        appId: t.any().optional(),
        appName: t.any().optional(),
    });
    static components = { Dialog, MenuEditNode };
}

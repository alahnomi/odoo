(function () {
    'use strict';

    localStorage.setItem('mainMenuVisibility', 'true');
    localStorage.setItem('cy_selected_app', false);
    localStorage.setItem('isSidebarOn', true);
})();

document.addEventListener("DOMContentLoaded", function () {
    document.body.addEventListener("mousedown", function (ev) {
        if (ev.target.classList.contains("cy_eye")) {
            ev.target.classList.toggle("ri-eye-fill");
            ev.target.classList.toggle("ri-eye-off-fill");
        }
    });

    /**
     * Loading state of the database manager actions (create, restore, backup,
     * duplicate, delete, master password, ...).
     *
     * When an action is submitted, every button and field of the page is
     * disabled and a loading spinner is displayed on the button that started
     * the action.
     */
    const ACTION_LABELS = {
        "/web/database/create": "Creating...",
        "/web/database/restore": "Restoring...",
        "/web/database/duplicate": "Duplicating...",
        "/web/database/drop": "Deleting...",
        "/web/database/change_password": "Saving...",
        "/web/database/backup": "Backing up...",
    };
    // A backup is a file download: the page is not reloaded, so the UI has to
    // be released once the browser has had time to start the download.
    const BACKUP_ACTION = "/web/database/backup";
    const BACKUP_RELEASE_DELAY = 10000;

    const forms = document.querySelectorAll('form[action^="/web/database/"]');
    let loading = null;

    function getAction(form) {
        return (form.getAttribute("action") || "").split("?")[0];
    }

    function remember(element) {
        loading.elements.push({ element, disabled: element.disabled });
    }

    function startLoading(form, submitter, action) {
        loading = { form, button: null, buttonContent: "", elements: [] };

        // Spinner on the button that triggered the action
        const button = submitter || form.querySelector('button[type="submit"], input[type="submit"]');
        if (button && button.tagName === "BUTTON") {
            loading.button = button;
            loading.buttonContent = button.innerHTML;
            const spinner = document.createElement("span");
            spinner.className = "spinner-border spinner-border-sm cy_db_btn_spinner";
            spinner.setAttribute("role", "status");
            spinner.setAttribute("aria-hidden", "true");
            const label = document.createElement("span");
            label.className = "cy_db_btn_label";
            label.textContent = ACTION_LABELS[action] || "Loading...";
            button.replaceChildren(spinner, label);
            button.classList.add("cy_db_submit_loading");
            button.setAttribute("aria-busy", "true");
            remember(button);
            button.disabled = true;
        } else if (button) {
            remember(button);
            button.disabled = true;
        }

        // Disable every other button of the page (other actions, modal triggers, close, ...)
        for (const element of document.querySelectorAll("button")) {
            if (element !== button && !element.disabled) {
                remember(element);
                element.disabled = true;
            }
        }

        document.body.classList.add("cy_db_action_loading");
        form.classList.add("cy_db_form_loading");

        // Disable the fields in a new task so that their values are still part
        // of the submitted form data.
        window.setTimeout(function () {
            if (!loading) {
                return;
            }
            for (const element of document.querySelectorAll("input, select, textarea")) {
                if (!element.disabled) {
                    remember(element);
                    element.disabled = true;
                }
            }
        }, 0);
    }

    function stopLoading() {
        if (!loading) {
            return;
        }
        for (const { element, disabled } of loading.elements) {
            element.disabled = disabled;
        }
        if (loading.button) {
            loading.button.classList.remove("cy_db_submit_loading");
            loading.button.removeAttribute("aria-busy");
            loading.button.innerHTML = loading.buttonContent;
        }
        document.body.classList.remove("cy_db_action_loading");
        for (const form of forms) {
            form.classList.remove("cy_db_form_loading");
        }
        loading = null;
    }

    for (const form of forms) {
        form.addEventListener("submit", function (ev) {
            if (loading) {
                ev.preventDefault();
                return;
            }
            if (typeof form.checkValidity === "function" && !form.checkValidity()) {
                return;
            }
            // Keep the modal open so that the spinner stays visible while the
            // action is running.
            ev.stopPropagation();
            const action = getAction(form);
            startLoading(form, ev.submitter, action);
            if (action === BACKUP_ACTION) {
                window.setTimeout(stopLoading, BACKUP_RELEASE_DELAY);
            }
        });
    }

    // Release the form when the page is restored from the back/forward cache.
    window.addEventListener("pageshow", function (ev) {
        if (ev.persisted) {
            stopLoading();
        }
    });
});

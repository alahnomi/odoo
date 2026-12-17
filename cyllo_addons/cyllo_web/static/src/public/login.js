/** @odoo-module **/
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";


const MAX_TOASTS = 2;

function showToast(message, type = 'error', duration = 3500) {
    const container = document.getElementById('cy_toast_container');
    if (!container) return;

    const existing = [...container.querySelectorAll('.cy_toast')].find(
        t => t.querySelector('.cy_toast__msg')?.textContent === message
    );
    if (existing) {
        clearTimeout(existing._dismissTimer);
        existing.classList.add('cy_toast__shake');
        existing.addEventListener('animationend', () =>
            existing.classList.remove('cy_toast__shake'), { once: true });
        existing._dismissTimer = setTimeout(() => dismissToast(existing), duration);
        return;
    }

    const current = container.querySelectorAll('.cy_toast');
    if (current.length >= MAX_TOASTS) {
        dismissToast(current[0]);
    }

    const iconMap = { error: '<i class="ri-error-warning-line"></i>', success: '<i class="ri-checkbox-circle-line"></i>', warning: '<i class="ri-alert-line"></i>' };

    const toast = document.createElement('div');
    toast.className = `cy_toast cy_toast__${type}`;
    toast.innerHTML = `
        <span class="cy_toast__icon">${iconMap[type] || '<i class="ri-information-line"></i>'}</span>
        <span class="cy_toast__msg">${message}</span>
        <button class="cy_toast__close" aria-label="Close">✕</button>
    `;

    toast.querySelector('.cy_toast__close').addEventListener('click', () => dismissToast(toast));
    container.appendChild(toast);

    requestAnimationFrame(() => toast.classList.add('cy_toast__visible'));

    toast._dismissTimer = setTimeout(() => dismissToast(toast), duration);
}

function dismissToast(toast) {
    clearTimeout(toast._dismissTimer);
    toast.classList.remove('cy_toast__visible');
    toast.addEventListener('transitionend', () => toast.remove(), { once: true });
}


class LoginBehavior extends Interaction {
    static selector = '.cy_instance_login';

    start() {
        this.isAlreadyLoggedIn = this.el.dataset.alreadyLoggedIn === '1';
        this.emailInput = this.el.querySelector('#login');
        this.continueButton = this.el.querySelector('#continue_button');

        if (this.isAlreadyLoggedIn) {
            this.emailInput?.setAttribute('disabled', true);
            showToast('You are already logged in. Please log out before logging in again.', 'warning');
        }

        const serverError = document.getElementById('cy_server_error');
        if (serverError && !this.isAlreadyLoggedIn) {
            const msg = serverError.textContent.trim() || 'Invalid username or password';
            showToast(msg, 'error');
        }

        if (this.continueButton) {
            this.addListener(this.continueButton, 'click', (ev) => this._onContinueButtonClick(ev));
        }
        if (this.emailInput) {
            this.addListener(this.emailInput, 'keydown', (event) => {
                if (event.key === "Enter") {
                    event.preventDefault();
                    if (this.isAlreadyLoggedIn) {
                        return;
                    }
                    this._onContinueButtonClick(event);
                }
            });
        }
    }

    _onContinueButtonClick(ev) {
        ev.preventDefault();

        if (this.isAlreadyLoggedIn) {
            showToast('You are already logged in. Please log out before logging in again.', 'warning');
            return;
        }

        const emailInput = this.emailInput;
        const passwordGroup = this.el.querySelector('#password_group');
        const loginButton = this.el.querySelector('#login_button');

        const email = (emailInput?.value || '').trim();

        if (!email) {
            showToast('Email is required', 'error');
            emailInput?.classList.add('cy_input__error');
            emailInput?.focus();
            return;
        }

        passwordGroup?.classList.add('fade_in');
        loginButton?.classList.remove('cy_hidden');
        this.continueButton?.classList.add('cy_hidden');
        this.el.querySelector('#password')?.focus();
    }
}

class Signup extends Interaction {
    static selector = '.cy_instance_signup';

    start() {
        const serverError = document.getElementById('cy_server_error');
        if (serverError) {
            const msg = serverError.textContent.trim();
            if (msg) {
                showToast(msg, 'error');
            }
        }
        const signupButton = this.el.querySelector('#signup_button');
        if (signupButton) {
            this.addListener(signupButton, 'click', (ev) => this._onButtonClick(ev));
        }
    }

    _onButtonClick(ev) {
        ev.preventDefault();

        const emailInput = this.el.querySelector('#login');
        const nameInput = this.el.querySelector('#name');
        const passwordInput = this.el.querySelector('#password');
        const confirmPasswordInput = this.el.querySelector('#confirm_password');
        const errorDisplay = this.el.querySelector('.cy_password_error');

        const email = emailInput?.value ? emailInput.value.trim() : '';
        const name = nameInput?.value ? nameInput.value.trim() : '';
        const password = passwordInput?.value || '';
        const confirm_password = confirmPasswordInput?.value || '';

        if (errorDisplay) {
            errorDisplay.textContent = '';
            errorDisplay.classList.remove('cy_input_error');
            errorDisplay.style.display = 'none';
        }
        this.el.querySelectorAll('.cy_input').forEach((el) => el.classList.remove('cy_input__error'));

        if (!email) {
            showToast('Email is required', 'error');
            emailInput?.classList.add('cy_input__error');
            emailInput?.focus();
            return;
        }

        if (!name) {
            showToast('Name is required', 'error');
            nameInput?.classList.add('cy_input__error');
            nameInput?.focus();
            return;
        }

        if (!password) {
            showToast('Password is required', 'error');
            passwordInput?.classList.add('cy_input__error');
            passwordInput?.focus();
            return;
        }

        if (password !== confirm_password) {
            showToast('Passwords do not match', 'error');
            confirmPasswordInput?.classList.add('cy_input__error');
            confirmPasswordInput?.focus();
            return;
        }

        const form = this.el.querySelector('form[role="form"]');
        if (form) {
            form.submit();
        }
    }
}

class ResetPassword extends Interaction {
    static selector = '.cy_instance_reset_password';

    start() {
        const loginInput = this.el.querySelector('#login');

        const serverError = document.getElementById('cy_server_error');
        if (serverError) {
            const msg = serverError.textContent.trim();
            if (msg) {
                loginInput?.classList.add('cy_input__error');
                loginInput?.focus();
                showToast(msg, 'error');
            }
        }
        const resetButton = this.el.querySelector('#reset_password_button');
        if (resetButton) {
            this.addListener(resetButton, 'click', (ev) => this._onButtonClick(ev));
        }
    }

    _onButtonClick(ev) {
        ev.preventDefault();

        const loginInput = this.el.querySelector('#login');
        if (loginInput) {
            const login = loginInput.value ? loginInput.value.trim() : '';
            if (!login) {
                showToast('Email is required', 'error');
                loginInput.classList.add('cy_input__error');
                loginInput.focus();
                return;
            }
        }

        const form = this.el.querySelector('form[role="form"]');
        if (form) {
            form.submit();
        }
    }
}

registry.category("public.interactions")
    .add("cyllo_web.login_behavior", LoginBehavior)
    .add("cyllo_web.signup", Signup)
    .add("cyllo_web.reset_password", ResetPassword);

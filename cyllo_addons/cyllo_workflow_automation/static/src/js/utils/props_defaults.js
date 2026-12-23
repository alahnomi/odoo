/** @odoo-module **/


export function withDefaults(props, defaults) {
    return new Proxy(props, {
        get(target, key, receiver) {
            const value = Reflect.get(target, key, receiver);
            return value === undefined && Object.hasOwn(defaults, key) ? defaults[key] : value;
        },
        has(target, key) {
            return Object.hasOwn(defaults, key) || Reflect.has(target, key);
        },
    });
}

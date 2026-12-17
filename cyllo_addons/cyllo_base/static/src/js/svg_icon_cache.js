/** @odoo-module **/

// App icon SVG markup keyed by path, shared by every sidebar variant
// (Studio's MenuSideBar and the regular simple sidebar both show the same
// installed apps) — fetch each one at most once per session instead of
// once per component instance.
const svgIconCache = new Map();

export function getCachedSvgText(svgPath) {
    // The leading slash is load-bearing. web_icon is stored as
    // "module,static/src/icons/x.svg", and joining it without one yields a
    // RELATIVE url. In 17 the backend lived at /web#action=... so the path was
    // always /web and a relative url still resolved against the root. Odoo 19
    // puts the action in the PATH (/odoo/sales, /cyllo/sales), so the same
    // string resolves to /cyllo/cyllo_base/static/... on any page but the root
    // and 404s -- which is why the app icons were there right after an upgrade
    // (you land on the root url) and vanished on the next refresh of a deep one.
    const [module, assetPath] = svgPath.split(',');
    const iconSvgPath = `/${module}/${assetPath}`;
    if (!svgIconCache.has(iconSvgPath)) {
        svgIconCache.set(
            iconSvgPath,
            fetch(iconSvgPath).then((res) => {
                if (!res.ok) {
                    // Don't cache a failed response — a transient failure
                    // (e.g. during the fullscreen mount/unmount churn of
                    // Shop Floor) would otherwise poison the cache with
                    // `null` forever, leaving that icon permanently blank.
                    svgIconCache.delete(iconSvgPath);
                    return null;
                }
                return res.text();
            })
        );
    }
    return svgIconCache.get(iconSvgPath).catch((error) => {
        svgIconCache.delete(iconSvgPath);
        console.error('Error fetching SVG:', error);
        return null;
    });
}

/** @odoo-module **/

const svgIconCache = new Map();

export function getCachedSvgText(svgPath) {
    const [module, assetPath] = svgPath.split(',');
    const iconSvgPath = `/${module}/${assetPath}`;
    if (!svgIconCache.has(iconSvgPath)) {
        svgIconCache.set(
            iconSvgPath,
            fetch(iconSvgPath).then((res) => {
                if (!res.ok) {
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

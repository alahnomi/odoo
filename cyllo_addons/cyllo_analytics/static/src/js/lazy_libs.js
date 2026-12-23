/** @odoo-module **/

/**
 * On-demand loaders for the heavy third-party libraries.
 *
 * None of these are part of web.assets_backend any more: they used to be
 * downloaded, parsed and evaluated on every backend page of every user, although
 * each is only needed on one screen (PDF/PNG export, the presentation player,
 * the AI chat, regression charts, the SQL editor). See doc/PERFORMANCE_AUDIT.md
 * (B1) for the reasoning.
 *
 * Each library is its own asset bundle declared in __manifest__.py
 * ('cyllo_analytics.lib_*') and fetched with Odoo's loadBundle(), the same
 * mechanism core uses for web.ace_lib / web.chartjs_lib, so the bundles get
 * hashed URLs, minification and browser caching from the asset pipeline.
 *
 * Every loader resolves with the library's global, loads it once per page, and
 * clears its cached promise on failure so the next call can retry.
 */
import { loadBundle, loadCSS } from "@web/core/assets";

const cache = new Map();

function once(key, loader) {
    if (!cache.has(key)) {
        const promise = loader().catch((error) => {
            cache.delete(key);
            throw error;
        });
        cache.set(key, promise);
    }
    return cache.get(key);
}

/** html2canvas: DOM -> canvas, for PNG/PDF export and chart snapshots. */
export function loadHtml2canvas() {
    return once("html2canvas", async () => {
        if (!window.html2canvas) {
            // html2canvas and jsPDF share one bundle: both are export tools.
            await loadBundle("cyllo_analytics.lib_export");
        }
        return window.html2canvas;
    });
}

/**
 * jsPDF: PDF export. Resolves with an object exposing the constructor as `.jsPDF`.
 * The bundled build is jsPDF 1.5.x, which defines only `window.jsPDF`; newer UMD
 * builds define `window.jspdf = {jsPDF}`. Both shapes are handled here so call
 * sites can always write `const { jsPDF } = await loadJsPdf()`.
 */
export function loadJsPdf() {
    return once("jspdf", async () => {
        if (!window.jspdf && !window.jsPDF) {
            await loadBundle("cyllo_analytics.lib_export");
        }
        return window.jspdf?.jsPDF ? window.jspdf : { jsPDF: window.jsPDF };
    });
}

/** reveal.js (4.1.0) with its base and "white" theme stylesheets. */
export function loadReveal() {
    return once("reveal", async () => {
        if (!window.Reveal) {
            const LAZY = "/cyllo_analytics/static/lib/lazy/reveal";
            await Promise.all([
                loadCSS(`${LAZY}/reveal.css`),
                loadCSS(`${LAZY}/theme/white.css`),
                loadBundle("cyllo_analytics.lib_reveal"),
            ]);
        }
        return window.Reveal;
    });
}

/** markdown-it (12.2.0): renders the AI answers. Resolves with `window.markdownit`. */
export function loadMarkdownIt() {
    return once("markdown-it", async () => {
        if (!window.markdownit) {
            await loadBundle("cyllo_analytics.lib_markdown_it");
        }
        return window.markdownit;
    });
}

/** ecStat (1.2.0): statistical transforms (regression) for ECharts. */
export function loadEcStat() {
    return once("ecStat", async () => {
        if (!window.ecStat) {
            await loadBundle("cyllo_analytics.lib_ecstat");
        }
        return window.ecStat;
    });
}

/** CodeMirror with its SQL mode and stylesheets. Resolves with `window.CodeMirror`. */
export function loadCodeMirror() {
    return once("codemirror", async () => {
        if (!window.CodeMirror) {
            await loadBundle("cyllo_analytics.lib_codemirror");
        }
        return window.CodeMirror;
    });
}

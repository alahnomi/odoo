/** @odoo-module */
import { Component, proxy, onWillStart, markup, signal, useProps } from "@odoo/owl";
import {loadMarkdownIt} from "@cyllo_analytics/js/lazy_libs";
import { useLayoutEffect } from "@web/owl2/utils";

export const scrollToView = (selector, args = {}) => {
    const element = document.querySelector(selector);
    // Nothing to scroll to (the dialog may be closing, or not drawn yet) is
    // not an error: this runs on every tick of the typing effect.
    if (element) {
        element.scrollIntoView({
            behavior: 'smooth',
            block: 'start' ,
            ...args
        });
    }
}

// markdown-it is loaded on demand (lazy_libs.js) and ONE instance renders every
// answer: building an instance compiles all of its rules, and it used to be
// built again on every render of every message.
let markdownRenderer = null;

/**
 * Load markdown-it and create the shared renderer. Components call this from
 * onWillStart so that the synchronous parseExplain() of their templates finds
 * it ready.
 * @returns {Promise<object>} the markdown-it instance
 */
export async function loadMarkdownRenderer() {
    if (!markdownRenderer) {
        const markdownit = await loadMarkdownIt();
        markdownRenderer = markdownRenderer || markdownit();
    }
    return markdownRenderer;
}

/** The shared renderer; throws if loadMarkdownRenderer() has not finished. */
export function getMarkdownRenderer() {
    if (!markdownRenderer) {
        throw new Error("markdown-it is not loaded");
    }
    return markdownRenderer;
}

/**
 * A render function for answers: markdown to markup, remembering its last
 * input so that a re-render with unchanged text (every unrelated state change
 * of the dialog) does not parse it again.
 */
export function makeMarkdownParser() {
    let lastText;
    let lastMarkup;
    let failureLogged = false;
    return (text) => {
        if (lastMarkup !== undefined && text === lastText) {
            return lastMarkup;
        }
        let parsedHTML = "";
        try {
            parsedHTML = getMarkdownRenderer().render(text);
        } catch (e) {
            if (!failureLogged) {
                failureLogged = true;
                console.error(e);
            }
            parsedHTML = "<div>Oops!! No Internet Connection</div>";
        }
        lastText = text;
        lastMarkup = markup(parsedHTML);
        return lastMarkup;
    };
}

/**
 * Show `text` word by word in `stateRef[key]`, the way a reply "types".
 * @returns {() => void} stops the typing; call it when the owner goes away.
 */
export const setStringByLetter = (stateRef, key, text, footer= ".proxy-bottom") => {
    const words = text.split(" ");
    let index = 0;

    const intervalId = setInterval(() => {
        if (index < words.length) {
            stateRef[key] += words[index] + " ";
            index++;
        } else {
            clearInterval(intervalId);
        }
        scrollToView(footer)
    }, 50);
    return () => clearInterval(intervalId);
}

export class ChatThread extends Component {
    props = useProps();
    static template = "ChatThread";
    setup() {
        this.root = signal.ref()
        this.state = proxy({
            explain: this.chat.content || "",
            copied: false,
        })
        this.parseMarkdown = makeMarkdownParser()
        onWillStart(() => loadMarkdownRenderer().catch((e) => console.error(e)))
        let isFirstTime = true
        useLayoutEffect((content) => {
            if (isFirstTime) {
                isFirstTime = false
                return
            }
            // The cleanup stops the typing if the content changes again or the
            // thread goes away before the reply has finished.
            return setStringByLetter(this.state, 'explain', content)
        }, () => [this.props.chat.content])
    }

    get chat() {
        return this.props.chat;
    }

    parseExplain(explanation) {
        return this.parseMarkdown(explanation);
    }

    copyToClip() {
        this.state.copied = true
        const text = this.root().querySelector(".text").innerText
        const tempInput = document.createElement('textarea');
        tempInput.value = text;
        document.body.appendChild(tempInput);
        tempInput.select();
        document.execCommand('copy');
        document.body.removeChild(tempInput);
        setTimeout(() => this.state.copied = false, 1000)
    }
}
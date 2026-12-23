/** @odoo-module **/
import { Component, onMounted, onWillStart, onWillUnmount, proxy, status, signal, useProps } from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {GraphTile} from "@cyllo_analytics/js/presentation/components/graph_tile";
import {ThemeMaker} from "../theme_maker";
import {SelectUser} from "./components/select_user";
import {useService} from "@web/core/utils/hooks";
import {chatHistory} from "./chatHistory";
import {
    ChatThread, loadMarkdownRenderer, makeMarkdownParser, scrollToView, setStringByLetter,
} from "./components/chatThread"
import { _t } from "@web/core/l10n/translation";
import { loadHtml2canvas, loadJsPdf } from "../lazy_libs";
import { parseMeasureList } from "@cyllo_analytics/js/mixin/cy_dashboard_mixin";

/**
 * Converts a data URL to a Blob.
 *
 * @param {string} data - The data URL to be converted.
 * @param {string} type - The MIME type of the data.
 * @returns {Blob} A Blob representing the converted data.
 */
function dataUrlToBlob(data, type) {
    const binData = window.atob(data);
    const uiArr = new Uint8Array(binData.length);
    uiArr.forEach((_, index) => (uiArr[index] = binData.charCodeAt(index)));
    return new Blob([uiArr], {type});
}

function htmlToText(html) {
    const doc = new DOMParser().parseFromString(html, 'text/html');
    return doc.body.textContent || "";
}

/**
 * @class
 * @extends {Component}
 */
export class ExplainAIModal extends Component {
    props = useProps();
    setup() {
        this.dialogService = useService("dialog")
        this.actionService = useService("action")
        this.ui = useService("ui")
        this.orm = useService("orm")
        this.rootRef = signal.ref()
        this.messageRef = signal.ref()
        this.mailStore = useService("mail.store");
        this.attachmentUploadService = useService("mail.attachment_upload");
        this.state = proxy({
            imgSrc: "",
            name: "",
            explainByLetter: "",
            explanation: false,
            error: true,
            data: false,
            apiError: false,
            settingsAction: false,
            cut: 100,
            chatMode: false,
            chat: "",
            isResponding: false,
        })
        this.chatHistory = proxy(new chatHistory())
        if (this.props.anomalyPoint) {
            // The constructor's generic chart greeting doesn't fit a
            // single-point question.
            this.chatHistory.allChatHistory[0].content =
                `Why is the point at ${this.props.anomalyPoint.dimension_label} unusual?`;
        }
        var theme_maker = new ThemeMaker(this.props.theme)
        theme_maker.getTheme()
        // The answers' markdown renderer: loaded on demand, one instance, and
        // the parser remembers its last input (see chatThread.js).
        this.parseMarkdown = makeMarkdownParser()
        onWillStart(async () => {
            const markdownReady = loadMarkdownRenderer().catch((e) => console.error(e))
            if (this.props.chartData) {
                // Already-built GraphTile props from the chart the user just
                // clicked an anomaly on — no need to re-run the query.
                this.state.data = this.props.chartData.data || [];
            } else {
                const {query} = this.props.options
                this.state.data = await this.orm.call("dashboard.config", "sql_execute", [query])
            }
            await markdownReady
        })
        onMounted(async () => {
            this.state.explanation = this.props.anomalyPoint
                ? await this.explainAnomalyWithAi()
                : await this.explainWithAi()
        })
        // Stop the typing effect if the dialog closes before the reply is shown.
        onWillUnmount(() => this._stopTyping())
    }

    /**
     * Type `text` into state.explainByLetter. The previous run (a Regenerate
     * clicked mid-typing) is stopped first so two of them never write into the
     * same text, and nothing starts once the dialog is gone.
     */
    _startTyping(text) {
        this._stopTyping()
        if (status(this) === "destroyed") return
        this._cancelTyping = setStringByLetter(this.state, 'explainByLetter', text, '.explain-footer')
    }

    _stopTyping() {
        if (this._cancelTyping) {
            this._cancelTyping()
            this._cancelTyping = null
        }
    }
    goToSettings() {
        this.actionService.doAction(this.state.settingsAction)
        this.dismiss()
    }
    get chartProps() {
        // One object per result set. The dialog re-renders on every tick of the
        // typing effect, and a new object each time re-rendered the chart tile
        // (props are compared by identity) on each of them.
        const data = this.state.data
        if (this._chartProps && this._chartPropsData === data) {
            return this._chartProps
        }
        this._chartPropsData = data
        this._chartProps = this._buildChartProps(data)
        return this._chartProps
    }

    _buildChartProps(data) {
        if (this.props.chartData) {
            // Reuse the chart exactly as already rendered (same anomaly
            // points included), instead of re-deriving it from options.
            return { ...this.props.chartData, data };
        }
        const {options} = this.props
        return {
            data,
            name: options.name || '',
            measures: parseMeasureList(options.measure),
            dimension: options.dimension,
            dimension_axis: options.dimension_axis,
            type: options.type,
            color_mappings: options.color_mappings || [],
            annotations: options.annotations || [],
        }
    }

    async _sendMessage(userId) {
        const thread = await this.mailStore.getChat({userId})
        const postData = {...this.postData}
        const attachment = await this.uploadData(thread)
        if (attachment.id) {
            postData.attachments = [attachment]
        }
        const text = htmlToText(this.explain);
        await thread.post(text, postData)
    }

    dismiss() {
        this.props.close();
    }

    getImageFile() {
        const name = this.state.name;
        const data = this.chartImage().split(",")[1];
        const type = 'image/png'
        return new File([dataUrlToBlob(data, type)], name, {type});
    }

    async uploadData(thread) {
        return await this.attachmentUploadService.upload(thread, undefined, this.getImageFile())
    }

    async handleSendToUser(event) {
        const {currentValue} = event
        currentValue.map(async (user) => await this._sendMessage(user[0]))
    }

    get postData() {
        return {
            attachments: [],
            isNote: false,
            mentionedChannels: [],
            mentionedPartners: [],
            cannedResponseIds: [],
            parentId: null,
        }
    }

    setImage(image, name) {
        // The chart hands over a function; the PNG is only built when the
        // answer is shared or downloaded, not on every paint.
        this._getImage = image;
        this.state.name = name;
    }

    /** The chart as a PNG data URL ("" until the chart has painted). */
    chartImage() {
        const image = this._getImage;
        return (typeof image === "function" ? image() : image) || "";
    }

    get explain() {
        return this.state.explanation ? this.state.explanation : ""
    }

    shareToUser() {
        if (this.state.error) return;
        this.dialogService.add(SelectUser, {
            handleSendToUser: this.handleSendToUser.bind(this)
        })
    }

    parseExplain(explanation) {
        return this.parseMarkdown(explanation);
    }

    async explainWithAi(retry = false) {
        const { color_mappings, annotations } = this.props.options;
        let promptData = [...this.state.data];
        
        let extraContext = {};
        if (color_mappings && color_mappings.length) {
            extraContext.color_mappings = color_mappings;
        }
        if (annotations && annotations.length) {
            extraContext.annotations = annotations;
        }
        if (Object.keys(extraContext).length > 0) {
            promptData.push({ chart_metadata: extraContext });
        }

        const requestId = this.chatHistory.addInitialMessage(promptData, 0)
        const chatId = this.chatHistory.addMessage({role: "assistant", content: ""}, 0)
        const {is_error, api_error, settings_action, cut, explanation, request_token, response_token} = await this.orm.call("dashboard.sheet", "explain_with_ai", [promptData, retry])
        this.chatHistory.updateToken(request_token, requestId)
        this.chatHistory.updateMessageNToken(explanation, response_token, chatId)
        this.state.error = is_error
        this.state.cut = Math.ceil(cut * 100)
        this.state.apiError = api_error
        this.state.settingsAction = settings_action || false
        this.state.explanation = ""
        this.state.explainByLetter = ""
        this._startTyping(explanation)
        return this.parseExplain(explanation)
    }
    /**
     * Same first-message flow as explainWithAi(), but seeded from one
     * flagged anomaly point (grounded in its records/seasonality — see
     * dashboard.sheet.explain_anomaly_point) instead of the whole chart.
     * Follow-up chat after this still goes through the normal chat_with_ai.
     */
    async explainAnomalyWithAi() {
        const point = this.props.anomalyPoint
        // Hidden from the thread (show:false, like addInitialMessage) — only
        // seeds conversationHistory so follow-up chat has accurate context,
        // instead of the generic "explain this whole chart" framing.
        this.chatHistory.addMessage({
            role: "user",
            content: `Why is this one flagged point unusual? Point: ${JSON.stringify({
                measure: point.measure_name,
                at: point.dimension_label,
                actual: point.actual,
                expected_low: point.expected_low,
                expected_high: point.expected_high,
                direction: point.direction,
            })}`,
        }, 0, false)
        const chatId = this.chatHistory.addMessage({role: "assistant", content: ""}, 0)
        const {is_error, api_error, cut, explanation, response_token} = await this.orm.call(
            "dashboard.sheet", "explain_anomaly_point", [{
                measure_name: point.measure_name,
                measure_alias: point.measure_alias,
                dimension_label: point.dimension_label,
                actual: point.actual,
                expected_low: point.expected_low,
                expected_mid: point.expected_mid,
                expected_high: point.expected_high,
                deviation_pct: point.deviation_pct,
                z_score: point.z_score,
                direction: point.direction,
                neighbors: point.neighbors || [],
                sheet_id: point.sheet_id,
                series: point.series || [],
                index: point.index,
            }]
        )
        this.chatHistory.updateMessageNToken(explanation, response_token, chatId)
        this.state.error = is_error
        this.state.cut = Math.ceil((cut || 1) * 100)
        this.state.apiError = api_error
        this.state.settingsAction = false
        this.state.explanation = ""
        this.state.explainByLetter = ""
        this._startTyping(explanation)
        return this.parseExplain(explanation)
    }

    openChatMode() {
        this.state.chatMode = true
    }

    async retry() {
        if (this.state.error) return;
        this.state.explanation = ""
        this.state.explainByLetter = ""
        this.state.explanation = this.props.anomalyPoint
            ? await this.explainAnomalyWithAi()
            : await this.explainWithAi(true)
    }

    showActionMessage(message) {
        var messageContainer = this.messageRef().querySelector("#messageContainer");
        messageContainer.innerText = message;
        messageContainer.classList.add("show");
        setTimeout(function () {
            messageContainer.classList.remove("show");
        }, 1000);
    }

    async copyToClip() {
        if (this.state.error) return;
        const message = _t("Copied to Clipboard!")
        this.showActionMessage(message)
        var textArea = document.createElement("textarea");
        textArea.value = htmlToText(this.explain);
        document.body.appendChild(textArea);
        textArea.select();
        var successful = document.execCommand('copy');
        document.body.removeChild(textArea)
        return successful;
    }

    async download() {
        if (this.state.error) return;

        // Rendering via html2canvas/jsPDF can take a moment; block the UI
        // (overlay + spinner, no interaction) until the PDF is saved.
        // Every exit path below unblocks: lib-load failure, success, error.
        this.ui.block({ message: _t("Preparing your PDF download…") });

        // The export libraries are not part of the backend bundle.
        let html2canvas, JsPDF;
        try {
            [html2canvas] = await Promise.all([loadHtml2canvas(), loadJsPdf()]);
            // jsPDF 1.5.x publishes window.jsPDF; newer builds window.jspdf.jsPDF.
            JsPDF = window.jspdf?.jsPDF || window.jsPDF;
            if (!html2canvas || !JsPDF) {
                throw new Error("export libraries are not available");
            }
        } catch (error) {
            console.error("AI insights: export libraries could not be loaded", error);
            this.showActionMessage(_t("The export tools could not be loaded."));
            this.ui.unblock();
            return;
        }

        // 1. Create the global print wrapper
        var printDiv = document.createElement('div');
        printDiv.style.position = 'absolute';
        printDiv.style.left = '-9999px';
        printDiv.style.top = '0';
        printDiv.style.width = '1000px';
        printDiv.style.backgroundColor = '#ffffff';
        printDiv.style.color = '#333';
        printDiv.style.fontFamily = 'Arial, sans-serif';

        // 2. Build the Purple Header (Matches your image exactly)
       var header = document.createElement('div');
        // Fetch the primary theme color from the dashboard's current theme properties
        header.style.backgroundColor = this.props.theme.theme_color_ids ? this.props.theme.theme_color_ids[0] : '#6a0dad';
        header.style.color = 'white';
        header.style.padding = '20px 40px';
        header.style.display = 'flex';
        header.style.justifyContent = 'space-between';
        header.style.alignItems = 'center';

        var leftHeader = document.createElement('div');
        leftHeader.innerHTML = '<span style="font-size:20px; margin-right:8px;">❖</span><b style="font-size: 20px; letter-spacing: 2px;">AI Insights</b>';

        var rightHeader = document.createElement('div');
        rightHeader.innerText = this.state.name || 'AI Insight';
        rightHeader.style.fontSize = '14px';

        header.appendChild(leftHeader);
        header.appendChild(rightHeader);
        printDiv.appendChild(header);

        // 3. Create a wrapper for the body content purely for padding
        var contentWrapper = document.createElement('div');
        contentWrapper.style.padding = '10px 40px 40px 40px';
        printDiv.appendChild(contentWrapper);

        // 4. Insert the Chart Image cleanly at the top
        const chartImage = this.chartImage();
        if (chartImage) {
            var img = document.createElement('img');
            img.src = chartImage;
            img.style.width = '100%';
            img.style.height = 'auto';
            img.style.display = 'block';
            img.style.marginBottom = '20px';
            contentWrapper.appendChild(img);
        }

        // 5. Add the Horizontal Separator Line below the chart
        var hr = document.createElement('hr');
        hr.style.border = 'none';
        hr.style.borderTop = '2px solid #e0e0e0'; // Light grey line
        hr.style.marginBottom = '30px';
        contentWrapper.appendChild(hr);

        // 6. Clone the styled AI Explanation Text below the line
        var textContainer = this.rootRef().querySelector('.explain-text-container');
        if (textContainer) {
            var clonedText = textContainer.cloneNode(true);

            // Remove the interactive button tools
            var footerTools = clonedText.querySelector('.explain-footer');
            if (footerTools) footerTools.remove();

            // Ensure no scrollbars cut off bullets
            clonedText.style.height = 'max-content';
            clonedText.style.overflow = 'visible';
            clonedText.style.fontSize = '15px';
            clonedText.style.lineHeight = '1.8';
            clonedText.style.color = '#000000';
            clonedText.querySelectorAll('*').forEach(el => {el.style.color = '#000000';});
            contentWrapper.appendChild(clonedText);
        }

        document.body.appendChild(printDiv);

        // 7. Capture the assembled beauty with html2canvas
        await html2canvas(printDiv, { scale: 2 }).then(async (canvas) => {

            document.body.removeChild(printDiv);

            var imgData = canvas.toDataURL('image/png');
            var pdf = new JsPDF('p', 'mm', 'a4');

            var pageWidth = pdf.internal.pageSize.getWidth();
            var pageHeight = pdf.internal.pageSize.getHeight();

            var imgWidth = pageWidth;
            var imgHeight = (canvas.height * imgWidth) / canvas.width;

            // Calculate exact total pages realistically for the footer
            var totalPages = Math.ceil(imgHeight / pageHeight);
            var currentPage = 1;

            var heightLeft = imgHeight;
            var position = 0;

            // Stamp Page 1
            pdf.addImage(imgData, 'PNG', 0, position, imgWidth, imgHeight);

            // Add native "Page 1 of X" text to the absolute bottom of PDF Page 1
            pdf.setFontSize(9);
            pdf.setTextColor(150); // Muted grey
            pdf.text(`Page ${currentPage} of ${totalPages}`, pageWidth / 2, pageHeight - 8, { align: 'center' });

            heightLeft -= pageHeight;

            // Mathematically slice remaining pages in loop
            while (heightLeft > 0) {
                position = heightLeft - imgHeight;
                pdf.addPage();

                currentPage++;

                pdf.addImage(imgData, 'PNG', 0, position, imgWidth, imgHeight);

                // Add "Page X of Y" to subsequent pages
                pdf.text(`Page ${currentPage} of ${totalPages}`, pageWidth / 2, pageHeight - 8, { align: 'center' });

                heightLeft -= pageHeight;
            }

            pdf.save(`${this.state.name || 'AI Insight'}.pdf`);
            this.showActionMessage("Downloaded");
        }).catch((error) => {
            console.error("AI insights: PDF download failed", error);
            if (document.body.contains(printDiv)) {
                document.body.removeChild(printDiv);
            }
            this.showActionMessage(_t("The PDF download failed. Please try again."));
        }).finally(() => {
            this.ui.unblock();
        });
    }


    async handleChatKeydown(ev) {
        if(!this.state.isResponding && !ev.shiftKey && ev.key === "Enter" && this.state.chat.trim()) {
            ev.preventDefault()
            await this.makeResponse()
        }
    }

    async makeResponse() {
        const chat = this.state.chat
        this.state.chat = ""
        this.state.isResponding = true
        await this.getResponse(chat)
    }

    async getResponse(chat) {
        const requestId = this.chatHistory.addMessage({role: "user", content: chat}, 0)
        const chatId = this.chatHistory.addMessage({role: "assistant", content: ""}, 0)
        setTimeout(() => scrollToView('.proxy-bottom'), 200)
        const {is_error, api_error, cut, explanation, request_token, response_token} = await this.orm.call("dashboard.sheet", "chat_with_ai", [chat, this.chatHistory.conversationHistory])
        this.chatHistory.updateToken(request_token, requestId)
        this.chatHistory.updateMessageNToken(explanation, response_token, chatId)
        this.state.isResponding = false
    }

    get style() {
        // Constant, and one object: see chartProps.
        return this._style ||= {
            height: `40vh;`,
            width: `100%;`,
        }
    }
    // No default for isDarkMode: left unset, the chart follows the active color scheme.
}

ExplainAIModal.template = "ExplainAIModal";
ExplainAIModal.components = {
    Dialog, GraphTile, ChatThread
}
/** @odoo-module **/
import { loadCodeMirror } from "@cyllo_analytics/js/lazy_libs";
const {Component, onMounted, onWillUpdateProps, signal, useProps} = owl

/**
 * @description This is an SQL editor component.
 * It provides a CodeMirror-based SQL editor with configurable options.
 * CodeMirror is not part of the backend bundle: it is loaded the first time an
 * editor is mounted, so `this.code` does not exist until that has finished.
 *
 * @class
 * @extends {Component}
 */
export class SQLEditor extends Component {
    props = useProps();
    setup(){
        this.ref = signal.ref()
        this.code = null
        onMounted(async () => {
            const CodeMirror = await loadCodeMirror()
            // The editor may have been closed while the library was loading.
            if (!this.ref() || this.code) {
                return
            }
            this.code = CodeMirror(this.ref(), {
              lineNumbers: this.props.lineNumbers || true,
              lineWrapping: this.props.lineWrapping || true,
              mode: 'sql',
              value: this.props.value,
              theme: this.props.theme,
              readOnly: this.props.readonly,
            })
            this.code.on('blur', this.onBlur.bind(this))
            this.code.setSize('100%', '50%')
        })
        onWillUpdateProps((nextProps) => {
            // Re-setting an unchanged text would reset the cursor, the undo
            // history and force a relayout on every render of the sheet.
            if (this.code && nextProps.value !== this.code.doc.getValue()) {
                this.code.doc.setValue(nextProps.value)
            }
        })
    }
    onBlur(){
        if (!this.code) return
        const query = this.code.doc.getValue()
        if(query === this.props.value) return
        this.props.onBlur(query)
    }
}
SQLEditor.template = "SQLEditor"

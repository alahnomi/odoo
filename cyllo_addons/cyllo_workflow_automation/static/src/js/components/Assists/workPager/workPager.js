/** @odoo-module */
import { Component, proxy, onWillStart, onMounted, onWillUnmount, signal, useProps } from "@odoo/owl";
import {useService} from "@web/core/utils/hooks";

export class WorkPager extends Component {
    props = useProps();
    setup() {
        super.setup()
        this.actionService = useService("action")
        this.state = proxy({
            currentValue: 1,
            recordList: [],
            isEdit: false
        })
        this.inputRef = signal.ref();
        onWillStart(async () => {
            this.state.recordList = [...new Set(this.props.recordList)];
            this.state.currentValue = this.state.recordList.indexOf(this.props.currentRecord) + 1;

        });
        onMounted(() => {
            document.addEventListener('click', this.handleClickOutside);
        });

        onWillUnmount(() => {
            document.removeEventListener('click', this.handleClickOutside);
        });
    }

    static template = "WorkPager"

    handleClickOutside = (event) => {
        if (this.inputRef() && !this.inputRef().contains(event.target)) {
            if (this.inputRef().value !== this.state.currentValue && 1 <= this.inputRef().value <= this.state.recordList.length) {
                this.navigate(false, this.inputRef().value)
            }
            if(this.inputRef().value > this.state.recordList.length) {
                this.navigate(false, this.state.recordList.length)
            }
        }
    }

    currentClick() {
        this.state.isEdit = true
    }

    get recordLength() {
        return this.state.recordList.length
    }

    get currentRecordNumber() {
        return this.state.currentValue;
    }

    navigate(n, dynamic = false) {
        if (dynamic) {
            const nextID = this.state.recordList[dynamic - 1]
            this.actionService.doAction({
                type: "ir.actions.client",
                tag: "automation_view",
                context: {
                    id: nextID
                }
            });
        } else {
            let nextID = this.state.recordList[this.state.currentValue - 1 + n]
            if (this.state.currentValue === this.state.recordList.length && n === 1) {
                nextID = this.state.recordList[0]
            }
            if (this.state.currentValue === 1 && n === -1) {
                nextID = this.state.recordList[this.state.recordList.length - 1]
            }
            this.props.update(nextID)
        }
    }
}

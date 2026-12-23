/** @odoo-module **/

import { Component, onWillStart, onMounted, onWillUnmount, xml, signal, useProps } from "@odoo/owl";

export class LottieAnimation extends Component {
    props = useProps();
    setup() {
        this.animationContainer = signal.ref();
        this.animation = null;

        onWillStart(async () => {
            const response = await fetch(this.props.src);
            this.animationData = await response.json();
        });

        onMounted(() => {
            this.loadAnimation();
        });

        onWillUnmount(() => {
            if (this.animation) {
                this.animation.destroy();
            }
        });
    }

    loadAnimation() {
        if (this.animation) {
            this.animation.destroy();
        }

        this.animation = lottie.loadAnimation({
            container: this.animationContainer(),
            renderer: 'svg',
            loop: this.props.loop ?? false,
            autoplay: this.props.autoplay ?? true,
            animationData: this.animationData,
        });
    }
}

LottieAnimation.template = xml`
    <div class="lottie-container" t-ref="this.animationContainer" t-att-style="this.props.style"/>
`;

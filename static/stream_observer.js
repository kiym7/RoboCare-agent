(function exposeStreamObserver(root, factory) {
    const api = factory(root);
    if (typeof module === 'object' && module.exports) {
        module.exports = api;
    }
    root.FrameTextBuffer = api.FrameTextBuffer;
    root.TraceViewState = api.TraceViewState;
}(typeof globalThis !== 'undefined' ? globalThis : this, function createApi(root) {
    class FrameTextBuffer {
        constructor(render, schedule) {
            this.render = render;
            this.schedule = schedule
                || (typeof root.requestAnimationFrame === 'function'
                    ? root.requestAnimationFrame.bind(root)
                    : callback => setTimeout(callback, 16));
            this.text = '';
            this.pending = '';
            this.scheduled = false;
        }

        append(chunk) {
            this.pending += chunk;
            if (this.scheduled) return;
            this.scheduled = true;
            this.schedule(() => this.flush());
        }

        flush() {
            this.scheduled = false;
            if (!this.pending) return this.text;
            this.text += this.pending;
            this.pending = '';
            this.render(this.text);
            return this.text;
        }

        finish() {
            return this.flush();
        }
    }

    class TraceViewState {
        constructor() {
            this.steps = new Map();
            this.summary = null;
        }

        apply(event) {
            if (!event || event.type !== 'trace') return;
            if (event.phase === 'summary') {
                this.summary = { ...event };
                return;
            }
            if (!Number.isInteger(event.step_id)) return;
            const current = this.steps.get(event.step_id) || {};
            this.steps.set(event.step_id, { ...current, ...event });
        }

        orderedSteps() {
            return [...this.steps.values()]
                .sort((first, second) => first.step_id - second.step_id);
        }

        cancel() {
            for (const [id, step] of this.steps) {
                if (step.status === 'running') {
                    this.steps.set(id, { ...step, status: 'cancelled' });
                }
            }
            if (!this.summary) {
                const completed = this.orderedSteps().filter(
                    step => Number.isInteger(step.duration_ms),
                );
                this.summary = {
                    type: 'trace',
                    phase: 'summary',
                    status: 'cancelled',
                    duration_ms: null,
                    tokens: completed.reduce(
                        (sum, step) => sum + (step.tokens || 0),
                        0,
                    ) || null,
                    steps: completed.length,
                };
            }
        }
    }

    return { FrameTextBuffer, TraceViewState };
}));

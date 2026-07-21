(function exposeSseParser(root, factory) {
    const api = factory();
    if (typeof module === 'object' && module.exports) {
        module.exports = api;
    }
    root.SseParser = api.SseParser;
}(typeof globalThis !== 'undefined' ? globalThis : this, function createApi() {
    class SseParser {
        constructor() {
            this.buffer = '';
        }

        push(chunk) {
            this.buffer += chunk;
            const frames = this.buffer.split(/\r?\n\r?\n/);
            this.buffer = frames.pop() || '';
            const events = [];

            for (const frame of frames) {
                const data = frame
                    .split(/\r?\n/)
                    .filter(line => line.startsWith('data:'))
                    .map(line => {
                        const value = line.slice(5);
                        return value.startsWith(' ') ? value.slice(1) : value;
                    });
                if (data.length) events.push(data.join('\n'));
            }
            return events;
        }
    }

    return { SseParser };
}));

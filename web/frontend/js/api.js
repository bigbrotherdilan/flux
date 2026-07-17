const API = {
    async fetchInfo(url) {
        const r = await fetch('/api/fetch', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url }),
        });
        return r.json();
    },

    async startDownload(url, format, title) {
        const r = await fetch('/api/download', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url, format, title }),
        });
        return r.json();
    },

    async getStatus(taskId) {
        const r = await fetch(`/api/status/${taskId}`);
        return r.json();
    },

    getFileUrl(taskId) {
        return `/api/file/${taskId}`;
    },

    async cleanup(taskId) {
        await fetch(`/api/cleanup/${taskId}`, { method: 'DELETE' });
    },

    async getPlans() {
        const r = await fetch('/api/plans');
        return r.json();
    },

    async createCheckout(planId) {
        const r = await fetch('/api/create-checkout-session', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ plan_id: planId }),
        });
        return r.json();
    },
};

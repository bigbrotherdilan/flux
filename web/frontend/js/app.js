(() => {
    'use strict';

    const $ = (s, p = document) => p.querySelector(s);
    const $$ = (s, p = document) => [...p.querySelectorAll(s)];

    let activeDownloads = {};
    let downloadHistory = JSON.parse(localStorage.getItem('fluxdown_history') || '[]');

    // ─── DOM refs ───
    const urlInput = $('#urlInput');
    const fetchBtn = $('#fetchBtn');
    const platformBadge = $('#platformBadge');
    const videoInfo = $('#videoInfo');
    const thumbImg = $('#thumbImg');
    const videoTitle = $('#videoTitle');
    const videoMeta = $('#videoMeta');
    const formatSelect = $('#formatSelect');
    const downloadBtn = $('#downloadBtn');
    const progressArea = $('#progressArea');
    const progressFill = $('#progressFill');
    const progressPct = $('#progressPct');
    const progressSpeed = $('#progressSpeed');
    const progressEta = $('#progressEta');
    const progressStatus = $('#progressStatus');
    const downloadsList = $('#downloadsList');
    const downloadsCard = $('#downloadsCard');
    const historyList = $('#historyList');
    const tabs = $$('.tab');
    const tabContents = $$('.tab-content');
    const toast = $('#toast');
    const plansContainer = $('#plansContainer');

    // ─── Tabs ───
    tabs.forEach(tab => {
        tab.addEventListener('click', () => {
            tabs.forEach(t => t.classList.remove('active'));
            tabContents.forEach(tc => tc.classList.remove('active'));
            tab.classList.add('active');
            const target = document.getElementById(tab.dataset.tab);
            if (target) target.classList.add('active');
            if (tab.dataset.tab === 'history') renderHistory();
        });
    });

    // ─── Toast ───
    function showToast(msg, type = '') {
        toast.textContent = msg;
        toast.className = 'toast show ' + type;
        clearTimeout(toast._timer);
        toast._timer = setTimeout(() => toast.classList.remove('show'), 3000);
    }

    // ─── Platform detection ───
    function detectPlatform(url) {
        if (/youtube\.com|youtu\.be/i.test(url)) return 'YouTube';
        if (/tiktok\.com/i.test(url)) return 'TikTok';
        if (/instagram\.com/i.test(url)) return 'Instagram';
        if (/twitter\.com|x\.com/i.test(url)) return 'Twitter/X';
        if (/facebook\.com/i.test(url)) return 'Facebook';
        if (/reddit\.com/i.test(url)) return 'Reddit';
        if (/vimeo\.com/i.test(url)) return 'Vimeo';
        if (/twitch\.tv/i.test(url)) return 'Twitch';
        return null;
    }

    urlInput.addEventListener('input', () => {
        const platform = detectPlatform(urlInput.value.trim());
        if (platform) {
            platformBadge.textContent = `🌐 ${platform} detected`;
            platformBadge.classList.add('active');
        } else {
            platformBadge.textContent = '🔗 Paste a URL above';
            platformBadge.classList.remove('active');
        }
    });

    // ─── Paste from clipboard ───
    document.addEventListener('click', async () => {
        try {
            const text = await navigator.clipboard.readText();
            if (text && /^https?:\/\//i.test(text) && !urlInput.value) {
                const platform = detectPlatform(text);
                if (platform) {
                    urlInput.value = text;
                    urlInput.dispatchEvent(new Event('input'));
                    showToast(`📋 ${platform} link detected! Click Fetch.`, 'success');
                }
            }
        } catch {}
    });

    // ─── Fetch ───
    fetchBtn.addEventListener('click', onFetch);

    async function onFetch() {
        const url = urlInput.value.trim();
        if (!url) { showToast('⚠ Please paste a URL', 'error'); return; }

        fetchBtn.disabled = true;
        fetchBtn.innerHTML = '⏳ Fetching...';
        videoInfo.classList.remove('visible');

        try {
            const data = await API.fetchInfo(url);
            if (data.error) { throw new Error(data.error); }
            showVideoInfo(data, url);
        } catch (err) {
            showToast('❌ ' + err.message, 'error');
        } finally {
            fetchBtn.disabled = false;
            fetchBtn.innerHTML = '🔍 Fetch';
        }
    }

    function showVideoInfo(data, url) {
        thumbImg.src = data.thumbnail || '';
        thumbImg.style.display = data.thumbnail ? 'block' : 'none';
        videoTitle.textContent = data.title;

        const parts = [];
        parts.push(`🌐 ${data.site || 'Unknown'}`);
        if (data.channel) parts.push(`🎬 ${data.channel}`);
        if (data.duration) {
            const m = Math.floor(data.duration / 60);
            const s = data.duration % 60;
            parts.push(`⏱ ${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`);
        }
        if (data.is_playlist) parts.push(`📂 ${data.entry_count || '?'} videos`);
        videoMeta.textContent = parts.join('  •  ');

        formatSelect.innerHTML = '';
        data.formats.forEach(f => {
            const opt = document.createElement('option');
            opt.value = JSON.stringify(f);
            if (f.type === 'audio') {
                opt.textContent = '🎵 Audio Only (MP3)';
            } else {
                const sz = f.filesize ? ` (~${formatBytes(f.filesize)})` : '';
                opt.textContent = `🎥 ${f.resolution} — ${f.ext.toUpperCase()}${sz}`;
            }
            formatSelect.appendChild(opt);
        });

        downloadBtn.dataset.url = url;
        downloadBtn.dataset.title = data.title;
        videoInfo.classList.add('visible');
    }

    function formatBytes(bytes) {
        if (bytes <= 0) return 'Unknown';
        const units = ['B', 'KB', 'MB', 'GB'];
        let i = 0;
        let size = bytes;
        while (size >= 1024 && i < units.length - 1) { size /= 1024; i++; }
        return size.toFixed(1) + ' ' + units[i];
    }

    // ─── Download ───
    downloadBtn.addEventListener('click', onDownload);

    async function onDownload() {
        const url = downloadBtn.dataset.url;
        const title = downloadBtn.dataset.title;
        const fmt = JSON.parse(formatSelect.value);

        downloadBtn.disabled = true;
        downloadBtn.innerHTML = '⏳ Starting...';

        try {
            const result = await API.startDownload(url, fmt, title);
            if (result.error) { throw new Error(result.error); }
            startPolling(result.task_id, title, fmt);
            addToHistory(title, url, fmt.resolution, fmt);
            showToast('✅ Download started!', 'success');
        } catch (err) {
            showToast('❌ ' + err.message, 'error');
            downloadBtn.disabled = false;
            downloadBtn.innerHTML = '⬇ Download';
        }
    }

    function startPolling(taskId, title, fmt) {
        videoInfo.classList.remove('visible');
        progressArea.classList.add('visible');
        progressFill.style.width = '0%';
        progressPct.textContent = '0%';
        progressSpeed.textContent = '';
        progressEta.textContent = '';
        progressStatus.textContent = 'Starting download...';

        downloadsCard.style.display = 'block';

        const dlItem = document.createElement('div');
        dlItem.className = 'download-item';
        dlItem.id = `dl-${taskId}`;
        dlItem.innerHTML = `
            <span class="d-title">${title.slice(0, 45)}</span>
            <span class="d-status active">0%</span>
        `;
        downloadsList.prepend(dlItem);

        const interval = setInterval(async () => {
            try {
                const st = await API.getStatus(taskId);
                if (st.error) { clearInterval(interval); return; }

                const pct = st.progress || 0;
                progressFill.style.width = pct + '%';
                progressPct.textContent = pct.toFixed(1) + '%';
                progressStatus.textContent = st.status === 'downloading'
                    ? 'Downloading...' : st.status;

                if (st.speed) {
                    progressSpeed.textContent = '🚀 ' + formatBytes(st.speed) + '/s';
                }
                if (st.eta && st.eta > 0) {
                    const m = Math.floor(st.eta / 60);
                    const s = st.eta % 60;
                    progressEta.textContent = '⏱ ' + String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0');
                }

                const statusEl = dlItem.querySelector('.d-status');
                statusEl.textContent = pct.toFixed(0) + '%';

                if (st.status === 'complete') {
                    clearInterval(interval);
                    statusEl.className = 'd-status done';
                    statusEl.textContent = '✓ Done';
                    progressFill.style.width = '100%';
                    progressPct.textContent = '100%';
                    progressSpeed.textContent = '';
                    progressEta.textContent = '';
                    progressStatus.textContent = '✅ Download complete!';

                    // Show download link
                    const existingLink = progressArea.querySelector('.dl-file-link');
                    if (existingLink) existingLink.remove();
                    const dlLink = document.createElement('a');
                    dlLink.href = API.getFileUrl(taskId);
                    dlLink.className = 'btn btn-success btn-sm dl-file-link';
                    dlLink.style.marginTop = '12px';
                    dlLink.innerHTML = '📥 Download File';
                    dlLink.download = '';
                    progressArea.appendChild(dlLink);

                    downloadBtn.disabled = false;
                    downloadBtn.innerHTML = '⬇ Download';
                } else if (st.status === 'error') {
                    clearInterval(interval);
                    statusEl.className = 'd-status error';
                    statusEl.textContent = '✕ Error';
                    progressStatus.textContent = '❌ ' + (st.error || 'Download failed');
                    showToast('❌ Download failed: ' + (st.error || 'Unknown error'), 'error');
                    downloadBtn.disabled = false;
                    downloadBtn.innerHTML = '⬇ Download';
                }
            } catch {}
        }, 1000);
    }

    // ─── History ───
    function addToHistory(title, url, quality, format) {
        downloadHistory.unshift({
            id: Date.now(),
            title,
            url,
            quality,
            format,
            date: new Date().toLocaleDateString(),
        });
        if (downloadHistory.length > 50) downloadHistory.pop();
        localStorage.setItem('fluxdown_history', JSON.stringify(downloadHistory));
        renderHistory();
    }

    function renderHistory() {
        if (!historyList) return;
        if (downloadHistory.length === 0) {
            historyList.innerHTML = '<div class="history-item" style="justify-content:center;color:var(--text-secondary)">No downloads yet</div>';
            return;
        }
        historyList.innerHTML = downloadHistory.map(h => `
            <div class="history-item">
                <span class="h-title">${h.title.slice(0, 45)}</span>
                <span class="h-meta">${h.date} • ${h.quality || h.format?.resolution || ''}</span>
            </div>
        `).join('');
    }

    // ─── Plans / Pricing ───
    async function renderPlans() {
        try {
            const data = await API.getPlans();
            if (!plansContainer) return;
            plansContainer.innerHTML = data.plans.map((p, i) => `
                <div class="plan-card ${i === 1 ? 'featured' : ''}">
                    <h3>${p.name}</h3>
                    <div class="price">${p.price === 0 ? 'Free' : '$' + p.price.toFixed(2)} <span>/${p.price === 0 ? '' : 'month'}</span></div>
                    <ul>${p.features.map(f => `<li>✓ ${f}</li>`).join('')}</ul>
                    <button class="btn ${p.price === 0 ? 'btn-outline' : 'btn-primary'} btn-sm plan-btn" data-plan="${p.id}">
                        ${p.price === 0 ? 'Current' : 'Subscribe'}
                    </button>
                </div>
            `).join('');

            $$('.plan-btn').forEach(btn => {
                btn.addEventListener('click', async () => {
                    const planId = btn.dataset.plan;
                    if (planId === 'free') {
                        showToast('You are on the Free plan', '');
                        return;
                    }
                    const result = await API.createCheckout(planId);
                    if (result.url) {
                        window.location.href = result.url;
                    }
                });
            });
        } catch {}
    }

    // ─── Init ───
    renderHistory();
    renderPlans();

    // Auto-fetch from URL params (for direct links)
    const params = new URLSearchParams(window.location.search);
    if (params.get('url')) {
        urlInput.value = params.get('url');
        onFetch();
    }

})();

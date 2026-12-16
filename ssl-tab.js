import * as breakpoints from './breakpoint-editor.js';

function installRequestSplitter(root) {
    const selector = '.flow-detail section.request > .headers + hr';
    root.addEventListener('pointerdown', event => {
        if (event.button !== 0 || !event.target.matches(selector)) return;
        const handle = event.target;
        const headers = handle.previousElementSibling;
        const start = event.clientY;
        const height = headers.offsetHeight;
        event.preventDefault();
        handle.setPointerCapture(event.pointerId);
        function resize(move) {
            const available = headers.offsetHeight + handle.nextElementSibling.offsetHeight;
            const next = Math.max(44, Math.min(available - 80, height + move.clientY - start));
            root.style.setProperty('--request-headers-height', next + 'px');
        }
        handle.addEventListener('pointermove', resize);
        handle.addEventListener('lostpointercapture', () => handle.removeEventListener('pointermove', resize),
            {once: true});
    });
    root.addEventListener('dblclick', event => {
        if (event.target.matches(selector)) root.style.removeProperty('--request-headers-height');
    });
}

function installSessions(nav) {
    const token = document.querySelector('script[src="/ssl-tab.js"]').dataset.xsrf;
    const header = nav.parentElement;
    const clearButton = document.createElement('button');
    clearButton.id = 'desk-clear';
    clearButton.textContent = 'Clear';
    clearButton.title = '清空本次抓包的全部记录和事件日志';
    const capture = [...nav.querySelectorAll('a')].find(link => link.textContent.trim() === 'Capture');
    capture.after(clearButton);
    clearButton.addEventListener('click', clearAll);
    async function clearAll() {
        if (clearButton.disabled) return;
        clearButton.disabled = true;
        try {
            const response = await fetch('/clear', {method: 'POST', headers: {'X-XSRFToken': token}});
            if (!response.ok) throw Error(await response.text());
        } catch (error) {
            alert('清空失败：' + error.message);
        } finally {
            clearButton.disabled = false;
        }
    }
    function installDeleteAll() {
        const remove = header.querySelector('button[title="[d]elete flow"]');
        if (!remove || header.querySelector('#desk-delete-all')) return;
        const clear = remove.cloneNode(true);
        clear.id = 'desk-delete-all';
        clear.title = clearButton.title;
        clear.lastChild.textContent = 'Delete All';
        clear.addEventListener('click', clearAll);
        remove.after(clear);
    }
    new MutationObserver(installDeleteAll).observe(header, {childList: true, subtree: true});
    installDeleteAll();
    const toggle = document.createElement('button');
    toggle.id = 'desk-record';
    toggle.className = 'btn btn-sm';
    toggle.title = '暂停期间继续转发流量，不记录新请求，也不触发新断点';
    nav.insertBefore(toggle, nav.querySelector('.connection-indicator'));
    const store = window.backend.store;
    let saving = false;
    function sync() {
        const recording = store.getState().options.desk_recording;
        toggle.disabled = saving || recording === undefined;
        toggle.dataset.recording = String(recording);
        toggle.textContent = recording === undefined ? '读取中…' : recording ? '● 暂停抓取' : '▶ 开始抓取';
    }
    store.subscribe(() => {
        if (toggle.dataset.recording !== String(store.getState().options.desk_recording)) sync();
    });
    sync();
    toggle.addEventListener('click', async () => {
        saving = true;
        sync();
        try {
            const response = await fetch('/options', {
                method: 'PUT',
                headers: {'Content-Type': 'application/json', 'X-XSRFToken': token},
                body: JSON.stringify({desk_recording: !store.getState().options.desk_recording}),
            });
            if (!response.ok) throw Error(await response.text());
        } catch (error) {
            alert('无法切换抓取状态：' + error.message);
        } finally {
            saving = false;
            sync();
        }
    });
    document.addEventListener('change', event => {
        const input = event.target;
        if (input.type !== 'file' || input.closest('a')?.textContent.trim() !== 'Open...') return;
        event.stopImmediatePropagation();
        if (!input.files.length) return;
        const form = document.createElement('form');
        form.hidden = true;
        form.method = 'POST';
        form.action = '/flows/dump';
        form.target = '_blank';
        form.rel = 'noopener';
        form.enctype = 'multipart/form-data';
        const xsrf = document.createElement('input');
        xsrf.name = '_xsrf';
        xsrf.value = token;
        const file = document.createElement('input');
        file.type = 'file';
        file.name = 'file';
        file.files = input.files;
        form.append(xsrf, file);
        document.body.append(form);
        form.submit();
        form.remove();
        input.value = '';
        document.body.click();
    }, true);
}

function install(nav) {
    const header = nav.parentElement;
    const panel = document.createElement('dialog');
    panel.id = 'ssl-panel';
    panel.className = 'rule-dialog desk-panel';
    panel.innerHTML = `
        <h2>SSL 解密规则</h2>
        <div class="bp-tools">
            <div class="ssl-controls">
                <button id="ssl-add" type="button" class="btn btn-sm btn-primary" disabled>＋ 添加域名</button>
                <strong role="status"></strong>
            </div>
        </div>
        <div class="bp-rules">
            <div id="ssl-list" class="rule-list"></div>
        </div>
        <p>匹配任一勾选规则就尝试解密。更改会自动保存，并断开需要切换解密状态的连接。</p>`;
    const dialog = document.createElement('dialog');
    dialog.id = 'ssl-dialog';
    dialog.setAttribute('aria-labelledby', 'ssl-edit-title');
    dialog.innerHTML = `
        <form>
            <h2 id="ssl-edit-title"></h2>
            <div class="bp-fields">
                <label for="ssl-keyword">关键词</label>
                <input id="ssl-keyword" name="keyword" maxlength="253" required autocomplete="off"
                    spellcheck="false" placeholder="例如 example.com" aria-describedby="ssl-help">
            </div>
            <p id="ssl-help">域名或目标 IPv4 包含关键词即可匹配，忽略大小写。单独输入 * 解密全部。</p>
            <p role="alert"></p>
            <div class="bp-actions">
                <button class="btn btn-default" type="button">取消</button>
                <button class="btn btn-primary" type="submit">保存</button>
            </div>
        </form>`;
    const cert = document.createElement('dialog');
    cert.id = 'cert-panel';
    cert.className = 'rule-dialog';
    cert.innerHTML = `
        <h2>iPhone 证书安装</h2>
        <div class="cert-guide">
        <img src="/cert-qr.png" alt="扫码下载抓包证书" loading="lazy">
        <ol>
            <li><strong>扫码下载证书</strong>开启 WireGuard 隧道后，用 iPhone 相机扫码，在 Safari 中点「允许」。也可手动打开 <code>http://192.0.2.1/ca.cer</code></li>
            <li><strong>安装描述文件</strong>下载后 8 分钟内打开「设置 → 已下载描述文件」，点「安装」，按提示确认。</li>
            <li><strong>完全信任证书</strong>在「设置 → 通用 → 关于本机 → 证书信任设置」中，为 mitmproxy 开启完全信任。</li>
            <li><strong>验证 HTTPS</strong>在 SSL 中添加并启用 192.0.2.1。用 iPhone Safari 打开 <code>https://192.0.2.1/</code>，确认抓包窗口能看到响应正文。</li>
        </ol></div>`;
    const style = document.createElement('style');
    style.textContent = `
        header:has(.desk-panel:not([hidden])) > div { display: none }
        header .desk-panel[hidden] { display: none }
        #desk-record { align-self: center; margin: 0 10px; border: 1px solid currentColor; color: #15805b; background: transparent; }
        #desk-record[data-recording=true] { color: #d34646; }
        #desk-clear { background: transparent; color: var(--mitmweb-accent); border: 0; padding: 4px 14px; cursor: pointer; }
        #desk-clear:hover { color: #d34646; background: #d3464610; }
        .flow-detail section.request { display: flex; flex-direction: column; min-height: 0; overflow: auto; }
        .flow-detail .request > .first-line { flex: none; }
        .flow-detail .request > .headers { flex: 0 1 var(--request-headers-height, 42%); min-height: 44px; overflow: auto; }
        .flow-detail .request > .headers + hr {
            flex: 0 0 12px; margin: 0 -12px; border: 0; cursor: row-resize; touch-action: none;
            background: linear-gradient(currentColor, currentColor) center / 38px 3px no-repeat,
                        linear-gradient(var(--mitmweb-border-strong), var(--mitmweb-border-strong)) center / 100% 1px no-repeat;
            color: var(--mitmweb-fg-muted);
        }
        .flow-detail .request > .headers + hr:is(:hover,:active) { color: var(--mitmweb-accent); background-color: #3388cf18; }
        .flow-detail .request > .contentview { flex: 1 0 80px; overflow: auto; }
        .flow-detail .request .contentview pre,
        .flow-detail .request .codeeditor .cm-content {
            flex-shrink: 1;
            min-width: 0;
            white-space: break-spaces;
            overflow-wrap: anywhere;
        }
        .flow-detail .request > .trailers { flex: none; max-height: 20%; overflow: auto; }
        .ssl-controls { display: flex; align-items: center; gap: 10px; }
        .ssl-controls strong { font-size: 13px; white-space: normal; }
        #ssl-panel { width: min(560px, 94vw); }
        #ssl-panel .bp-tools { width: 100%; }
        #ssl-panel .bp-rules { margin-top: 14px; max-height: 42vh; border: 1px solid #8885; border-radius: 6px; }
        #ssl-list:empty::before { content: '暂无规则，添加域名后可单独启用。'; display: block; padding: 32px 12px; text-align: center; color: var(--mitmweb-fg-muted); }
        #ssl-list .rule-row { padding: 7px 12px; }
        #ssl-panel p { color: var(--mitmweb-fg-muted); line-height: 1.6; }
        #cert-panel { width: min(680px, 94vw); user-select: text; }
        .cert-guide { display: flex; gap: 24px; align-items: start; }
        #cert-panel img { flex: none; width: 165px; background: white; image-rendering: pixelated; border-radius: 8px; border: 1px solid #8884; }
        #cert-panel ol { display: grid; gap: 14px; margin: 0; padding-left: 20px; font-size: 14px; line-height: 1.55; }
        @media (max-width: 580px) { .cert-guide { flex-direction: column; align-items: center; } }
        #cert-panel strong { display: block; margin-bottom: 4px; }
        #cert-panel code { white-space: nowrap; user-select: all; }
    `;
    document.head.append(style);
    const refresh = breakpoints.ruleEditor(panel, dialog, {
        url: '/ssl-config',
        name: '域名',
        describe: rule => rule.keyword === '*' ? '* · 全部解密' : rule.keyword,
        status(state) {
            const enabled = state.rules.filter(rule => rule.enabled);
            if (enabled.some(rule => rule.keyword === '*')) return '全部解密';
            return enabled.length ? `已启用 ${enabled.length} 条` : '全部透传';
        },
        fill(form, rule) {
            form.elements.keyword.value = rule?.keyword ?? '';
        },
        read: form => ({keyword: form.elements.keyword.value.trim()}),
    });
    function addLink(name, content) {
        const tab = document.createElement('a');
        tab.href = '#';
        tab.textContent = name;
        tab.setAttribute('aria-controls', content.id);
        nav.insertBefore(tab, nav.querySelector('.connection-indicator'));
        return tab;
    }
    function addSettings(name, content, refresh) {
        const tab = addLink(name, content);
        tab.setAttribute('aria-haspopup', 'dialog');
        const title = content.querySelector('h2');
        title.id = content.id + '-title';
        content.setAttribute('aria-labelledby', title.id);
        content.insertAdjacentHTML('beforeend', '<form class="bp-actions" method="dialog"><button class="btn btn-default">关闭</button></form>');
        document.body.append(content);
        content.addEventListener('keydown', event => event.stopPropagation());
        tab.addEventListener('click', event => {
            event.preventDefault();
            content.showModal();
            refresh?.();
        });
    }
    function addTab(name, content, open) {
        const tab = addLink(name, content);
        content.classList.add('desk-panel');
        content.addEventListener('keydown', event => event.stopPropagation());
        header.append(content);
        let previous;
        tab.addEventListener('click', event => {
            event.preventDefault();
            if (!content.hidden) return;
            previous = nav.querySelector('a.active');
            previous?.classList.remove('active');
            tab.classList.add('active');
            tab.setAttribute('aria-current', 'page');
            content.hidden = false;
            open?.();
        });
        nav.addEventListener('click', event => {
            if (content.hidden || !event.target.closest('a:not([aria-haspopup="dialog"])') || tab.contains(event.target)) return;
            content.hidden = true;
            tab.classList.remove('active');
            tab.removeAttribute('aria-current');
            previous?.classList.add('active');
        }, true);
    }
    addSettings('SSL', panel, refresh);
    addSettings('Cert', cert);
    addTab('Breakpoints', breakpoints.panel, breakpoints.refresh);
    installSessions(nav);
    installRequestSplitter(root);
}

const root = document.querySelector('#mitmproxy');
const observer = new MutationObserver(mount);
function mount() {
    const nav = root.querySelector('header nav.nav-tabs');
    if (nav) {
        observer.disconnect();
        install(nav);
    }
}
observer.observe(root, {childList: true, subtree: true});
mount();

import * as blocks from './block-list.js';
import {installNavigator} from './navigator.js';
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

function installTools(nav) {
    const trigger = document.createElement('button');
    trigger.id = 'desk-tools';
    trigger.textContent = 'Tools';
    trigger.setAttribute('aria-label', 'Tools');
    trigger.setAttribute('aria-haspopup', 'menu');
    trigger.setAttribute('aria-expanded', 'false');
    const menu = document.createElement('div');
    menu.id = 'desk-tools-menu';
    menu.popover = 'auto';
    menu.setAttribute('role', 'menu');
    menu.setAttribute('aria-labelledby', trigger.id);
    trigger.setAttribute('aria-controls', menu.id);
    trigger.popoverTargetElement = menu;
    nav.insertBefore(trigger, nav.querySelector('.connection-indicator'));
    document.body.append(menu);

    function position() {
        const rect = trigger.getBoundingClientRect();
        menu.style.left = Math.max(6, Math.min(rect.left, innerWidth - menu.offsetWidth - 6)) + 'px';
        menu.style.top = Math.max(6, Math.min(rect.bottom + 3, innerHeight - menu.offsetHeight - 6)) + 'px';
    }
    menu.addEventListener('toggle', () => {
        const open = menu.matches(':popover-open');
        trigger.setAttribute('aria-expanded', String(open));
        if (open) {
            position();
            menu.firstElementChild.focus({preventScroll: true});
            window.addEventListener('resize', position);
            nav.addEventListener('scroll', position);
        } else {
            window.removeEventListener('resize', position);
            nav.removeEventListener('scroll', position);
        }
    });
    trigger.addEventListener('keydown', event => {
        if (event.key === 'ArrowDown') {
            event.preventDefault();
            menu.showPopover();
        }
        event.stopPropagation();
    });
    menu.addEventListener('keydown', event => {
        event.stopPropagation();
        const items = [...menu.children];
        const index = items.indexOf(document.activeElement);
        switch (event.key) {
            case 'ArrowDown': items[(index + 1) % items.length].focus(); break;
            case 'ArrowUp': items[(index + items.length - 1) % items.length].focus(); break;
            case 'Home': items[0].focus(); break;
            case 'End': items.at(-1).focus(); break;
            case 'Tab':
            case 'Escape':
                menu.hidePopover();
                trigger.focus();
                if (event.key === 'Tab') return;
                break;
            default: return;
        }
        event.preventDefault();
    });
    return function addTool(name, open, panel, divider = false) {
        const item = document.createElement('button');
        item.type = 'button';
        item.tabIndex = -1;
        item.setAttribute('role', 'menuitem');
        item.setAttribute('aria-label', name);
        item.setAttribute('aria-haspopup', 'dialog');
        if (panel) item.setAttribute('aria-controls', panel.id);
        if (divider) item.className = 'tools-divider';
        item.textContent = name + '…';
        item.onclick = () => {
            menu.hidePopover();
            trigger.focus({preventScroll: true});
            open();
        };
        menu.append(item);
    };
}

function install(nav) {
    const panel = document.createElement('dialog');
    panel.id = 'ssl-panel';
    panel.className = 'rule-dialog desk-panel';
    panel.innerHTML = `
        <h2>SSL Proxying Settings</h2>
        <div class="rule-toolbar">
            <label><input class="rule-switch" type="checkbox" disabled>启用 SSL 解密</label>
            <strong role="status"></strong>
        </div>
        <div class="ssl-columns">
            <section>
                <div class="rule-toolbar"><b>Include</b>
                    <button id="ssl-add" type="button" class="btn btn-sm btn-primary" disabled>＋ 添加域名</button>
                </div>
                <input class="rule-filter" type="search" placeholder="筛选解密规则" aria-label="筛选解密规则">
                <div id="ssl-list" class="rule-list"></div>
            </section>
            <section>
                <div class="rule-toolbar"><b>Exclude</b>
                    <button id="ssl-exclude" type="button" class="btn btn-sm btn-default">＋ 添加排除</button>
                </div>
                <input class="rule-filter" type="search" placeholder="筛选排除规则" aria-label="筛选排除规则">
                <div id="ssl-exclusions" class="rule-list"></div>
            </section>
        </div>
        <p>排除优先。更改自动保存，需要切换解密状态的连接会断开。</p>`;
    const dialog = document.createElement('dialog');
    dialog.id = 'ssl-dialog';
    dialog.setAttribute('aria-labelledby', 'ssl-edit-title');
    dialog.innerHTML = `
        <form>
            <h2 id="ssl-edit-title"></h2>
            <div class="bp-fields">
                <label for="ssl-keyword">Host</label>
                <input id="ssl-keyword" name="keyword" maxlength="253" required autocomplete="off"
                    spellcheck="false" placeholder="例如 example.com" aria-describedby="ssl-help">
                <label for="ssl-port">Port</label>
                <input id="ssl-port" name="port" type="number" min="1" max="65535" placeholder="任意">
                <label for="ssl-match">匹配方式</label>
                <select id="ssl-match" name="match"><option value="host">Host 完整匹配</option><option value="keyword">包含关键词</option></select>
                <label for="ssl-group">规则列表</label>
                <select id="ssl-group" name="group"><option value="include">Include</option><option value="exclude">Exclude</option></select>
            </div>
            <p id="ssl-help">Host 支持 * 和 ? 通配符。关键词在域名或目标 IPv4 中查找。端口留空匹配全部端口。</p>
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
        #ssl-panel { width: min(860px, 94vw); }
        #block-panel { width: min(640px, 94vw); }
        .ssl-columns { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(310px,100%),1fr)); gap: 18px; }
        .ssl-columns .rule-toolbar { justify-content: space-between; }
        .ssl-columns .rule-list { margin-top: 8px; }
        .rule-dialog p { color: var(--mitmweb-fg-muted); line-height: 1.6; }
        .bp-fields textarea { padding: 6px 8px; resize: vertical; }
        #desk-tools { padding: 4px 14px; border: 0; background: transparent; color: var(--mitmweb-accent); cursor: pointer; }
        #desk-tools::after { content: '▾'; font-size: 11px; margin-left: 6px; }
        #desk-tools:is(:hover,[aria-expanded=true]) { background: #4488bb20; }
        #desk-tools-menu {
            position: fixed; inset: auto; margin: 0; padding: 5px; width: min(244px, 94vw); max-height: calc(100vh - 12px);
            overflow: auto; border: 1px solid #8886; border-radius: 9px; box-shadow: 0 8px 28px #0003;
            background: var(--mitmweb-bg, Canvas); color: var(--mitmweb-fg, CanvasText);
        }
        #desk-tools-menu button {
            display: flex; align-items: center; justify-content: space-between; width: 100%; padding: 6px 12px;
            border: 0; border-radius: 5px; background: transparent; color: inherit; cursor: pointer; font: 14px/1.5 system-ui;
        }
        #desk-tools-menu button:hover, #desk-tools-menu:not(:has(button:hover)) button:focus-visible {
            background: #186acb; color: white; outline: none;
        }
        #desk-tools-menu .tools-divider { position: relative; margin-top: 9px; }
        #desk-tools-menu .tools-divider::before { content: ''; position: absolute; inset: -5px 5px auto; border-top: 1px solid #8885; }
        #desk-tools-menu [data-count]::after, header nav.nav-tabs [data-count]::after {
            content: attr(data-count); font-size: 11px; margin-left: 5px; padding: 1px 5px;
            background: #4488bb24; border-radius: 8px;
        }
        header nav.nav-tabs [data-count="0"]::after { display: none; }
        header nav.nav-tabs [data-count="暂停"]::after { color: var(--mitmweb-fg-muted); }
        header nav.nav-tabs { overflow-x: auto; }
        header nav.nav-tabs > * { flex-shrink: 0; white-space: nowrap; }
        @media (max-width: 850px) { header nav.nav-tabs .desk-shortcut { display: none; } }
        #cert-panel { width: min(680px, 94vw); user-select: text; }
        .cert-guide { display: flex; gap: 24px; align-items: start; }
        #cert-panel img { flex: none; width: 165px; background: white; image-rendering: pixelated; border-radius: 8px; border: 1px solid #8884; }
        #cert-panel ol { display: grid; gap: 14px; margin: 0; padding-left: 20px; font-size: 14px; line-height: 1.55; }
        @media (max-width: 580px) { .cert-guide { flex-direction: column; align-items: center; } }
        #cert-panel strong { display: block; margin-bottom: 4px; }
        #cert-panel code { white-space: nowrap; user-select: all; }
    `;
    document.head.append(style);
    const ssl = breakpoints.ruleEditor(panel, dialog, {
        url: '/ssl-config',
        name: '域名',
        describe: rule => rule.keyword + ':' + (rule.port || '*') +
            (rule.match === 'keyword' && rule.keyword !== '*' ? ' · 包含' : ''),
        status(state) {
            const enabled = state.rules.filter(rule => rule.enabled && !rule.exclude);
            if (enabled.some(rule => rule.keyword === '*' && !rule.port) && !state.rules.some(rule => rule.enabled && rule.exclude)) return '全部解密';
            return enabled.length ? `已启用 ${enabled.length} 条` : '全部透传';
        },
        fill(form, rule) {
            form.elements.keyword.value = rule?.keyword ?? '';
            form.elements.match.value = rule?.match ?? 'host';
            form.elements.port.value = rule?.port ?? '';
            form.elements.group.value = rule?.exclude ? 'exclude' : 'include';
        },
        read: form => ({
            keyword: form.elements.keyword.value.trim(), port: form.elements.port.value,
            match: form.elements.match.value, exclude: form.elements.group.value === 'exclude',
        }),
    });
    const addTool = installTools(nav);
    function addSettings(name, content, refresh, shortcut) {
        const title = content.querySelector('h2');
        title.id = content.id + '-title';
        content.setAttribute('aria-labelledby', title.id);
        content.insertAdjacentHTML('beforeend', '<form class="bp-actions" method="dialog"><button class="btn btn-default">关闭</button></form>');
        document.body.append(content);
        content.addEventListener('keydown', event => event.stopPropagation());
        function open() {
            content.showModal();
            refresh?.();
        }
        addTool(name, open, content);
        if (!shortcut) return;
        const tab = document.createElement('a');
        tab.className = 'desk-shortcut';
        tab.href = '#';
        tab.textContent = shortcut;
        tab.setAttribute('aria-label', shortcut);
        tab.setAttribute('aria-controls', content.id);
        tab.setAttribute('aria-haspopup', 'dialog');
        nav.insertBefore(tab, nav.querySelector('.connection-indicator'));
        tab.addEventListener('click', event => {
            event.preventDefault();
            open();
        });
    }
    panel.querySelector('#ssl-exclude').onclick = () => ssl.create({exclude: true});
    addSettings('SSL Proxying', panel, ssl.refresh);
    addSettings('Breakpoints', breakpoints.panel, breakpoints.editor.refresh, 'Breakpoints');
    addSettings('Block List', blocks.panel, blocks.editor.refresh);
    const views = installNavigator(root, {ssl, blocks: blocks.editor, breakpoints: breakpoints.editor});
    addTool('Find in Session', () => views.find.click(), document.querySelector('#find-session'), true);
    addTool('关注列表', () => views.manage.click());
    addSettings('Cert · iPhone 证书', cert);
    ssl.refresh();
    blocks.editor.refresh();
    breakpoints.editor.refresh();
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

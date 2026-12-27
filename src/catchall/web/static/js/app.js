import * as blocks from './block-list.js';
import {installNavigator} from './navigator.js';
import * as breakpoints from './breakpoint-editor.js';

import {installRequestSplitter} from './splitter.js';
import {installSessions} from './recording.js';
import {installTools} from './toolbar.js';
import {panel, ssl} from './ssl.js';

function install(nav) {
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

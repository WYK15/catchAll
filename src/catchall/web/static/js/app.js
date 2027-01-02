import * as blocks from './block-list.js';
import {installNavigator} from './navigator.js';
import * as breakpoints from './breakpoint-editor.js';

import {installRequestSplitter} from './splitter.js';
import {installSessions} from './recording.js';
import {installTools} from './toolbar.js';
import {panel, ssl} from './ssl.js';

function install(nav) {
    const pairing = document.createElement('dialog');
    pairing.id = 'pairing-panel';
    pairing.className = 'rule-dialog';
    pairing.innerHTML = `
        <h2>设备配对</h2>
        <div class="pairing-guide">
        <img id="pairing-qr" alt="WireGuard 配对二维码" hidden>
        <div class="pairing-info">
            <p>在 iPhone 或 Android 上打开 WireGuard，点「＋」扫描二维码，保存并开启隧道。</p>
            <p>首次配对或 VPN 端点变化时需要扫码。隧道开启后，全部 IPv4 流量经过电脑，IPv6 沿用原网络。</p>
            <p id="pairing-endpoint" role="status">正在读取配对配置…</p>
            <p class="pairing-note">二维码含私钥，请勿分享。</p>
        </div></div>`;
    async function loadPairing() {
        const endpoint = pairing.querySelector('#pairing-endpoint');
        const qr = pairing.querySelector('#pairing-qr');
        try {
            const response = await fetch('/pairing-config', {cache: 'no-store'});
            if (!response.ok) throw Error('配对配置读取失败');
            const config = await response.json();
            qr.src = 'data:image/png;base64,' + config.qr;
            qr.hidden = false;
            endpoint.textContent = 'VPN 端点 ' + config.endpoint;
        } catch {
            qr.hidden = true;
            endpoint.textContent = '无法读取配对配置，请确认完整抓包台已启动后重试。';
        }
    }
    const cert = document.createElement('dialog');
    cert.id = 'cert-panel';
    cert.className = 'rule-dialog';
    cert.innerHTML = `
        <h2>HTTPS 证书安装</h2>
        <div class="cert-guide">
        <img src="/cert-qr.png" alt="扫码下载抓包证书" loading="lazy">
        <ol>
            <li><strong>下载证书</strong>开启 WireGuard 隧道后扫码，或打开 <code>http://catch.pro/ssl</code>（也可打开 <code>http://10.0.0.2/cer</code>）。</li>
            <li><strong>iPhone 安装与信任</strong>Safari 点「允许」，8 分钟内打开「设置 → 已下载描述文件」安装；再到「设置 → 通用 → 关于本机 → 证书信任设置」开启完全信任。</li>
            <li><strong>Android 安装</strong>打开「设置 → 安全（或安全和隐私 → 更多安全性和隐私设置）→ 加密与凭据 → 安装证书 → CA 证书」，选择下载的 <code>catchall.cer</code>（部分浏览器可能存为 <code>catchall.cer.crt</code>）。</li>
            <li><strong>验证 HTTPS</strong>在 SSL 中添加并启用 <code>catch.pro</code>（或 <code>10.0.0.2</code>），浏览器打开 <code>https://catch.pro/</code>，确认抓包窗口能看到响应正文。</li>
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
    addSettings('配对 · 设备配对', pairing, loadPairing, '配对');
    const views = installNavigator(root, {ssl, blocks: blocks.editor, breakpoints: breakpoints.editor});
    addTool('Find in Session', () => views.find.click(), document.querySelector('#find-session'), true);
    addTool('关注列表', () => views.manage.click());
    addSettings('Cert · 安装证书', cert);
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

import {ruleEditor} from './rule-editor.js';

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
const ssl = ruleEditor(panel, dialog, {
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
panel.querySelector('#ssl-exclude').onclick = () => ssl.create({exclude: true});

export {panel, ssl};

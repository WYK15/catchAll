import {ruleEditor} from './breakpoint-editor.js';

export const panel = document.createElement('dialog');
panel.id = 'block-panel';
panel.className = 'rule-dialog desk-panel';
panel.innerHTML = `
    <h2>Block List</h2>
    <div class="rule-toolbar">
        <label><input class="rule-switch" type="checkbox" disabled>启用 Block List</label>
        <label>命中后
            <select class="rule-mode" disabled>
                <option value="drop">断开连接</option>
                <option value="403">返回 HTTP 403</option>
            </select>
        </label>
        <strong role="status"></strong>
    </div>
    <div class="rule-toolbar">
        <button type="button" class="btn btn-sm btn-primary" id="block-add" disabled>＋ 添加规则</button>
        <input class="rule-filter" type="search" placeholder="筛选规则" aria-label="筛选规则">
    </div>
    <div id="block-list" class="rule-list"></div>
    <p>HTTPS 透传时只能按可见域名或 IP 和端口断开连接。按路径或查询条件拦截、返回 403 需要解密。暂停抓取期间规则仍生效。</p>`;

const dialog = document.createElement('dialog');
dialog.id = 'block-dialog';
dialog.setAttribute('aria-labelledby', 'block-title');
dialog.innerHTML = `
    <form>
        <h2 id="block-title"></h2>
        <div class="bp-fields">
            <label for="block-host">Host</label>
            <textarea id="block-host" name="host" rows="3" required spellcheck="false" placeholder="api.example.com"></textarea>
            <label for="block-protocol">Protocol</label>
            <select id="block-protocol" name="protocol"><option value="">任意</option><option value="http">HTTP</option><option value="https">HTTPS</option></select>
            <label for="block-port">Port</label>
            <input id="block-port" name="port" type="number" min="1" max="65535" placeholder="任意">
            <label for="block-path">Path</label>
            <input id="block-path" name="path" placeholder="/api/*">
            <label for="block-query">Query</label>
            <input id="block-query" name="query" placeholder="page=1">
        </div>
        <p>Host 必填，新增时可每行填一个。* 匹配任意长度，? 匹配一个字符。其他字段留空表示任意。</p>
        <p role="alert"></p>
        <div class="bp-actions">
            <button class="btn btn-default" type="button">取消</button>
            <button class="btn btn-primary" type="submit">保存</button>
        </div>
    </form>`;

const fields = ['host', 'protocol', 'port', 'path', 'query'];
let editing;
export const editor = ruleEditor(panel, dialog, {
    url: '/block-list',
    name: '阻断规则',
    describe(rule) {
        const scheme = rule.protocol ? rule.protocol + '://' : '';
        return scheme + rule.host + ':' + (rule.port || '*') + rule.path + (rule.query ? '?' + rule.query : '');
    },
    status(state) {
        return '已启用 ' + state.rules.filter(rule => rule.enabled).length + ' 条';
    },
    fill(form, rule) {
        editing = rule?.enabled !== undefined;
        for (const field of fields) form.elements[field].value = rule?.[field] || '';
    },
    read(form) {
        const rule = Object.fromEntries(fields.map(key => [key, form.elements[key].value.trim()]));
        const hosts = rule.host.split(/\s+/);
        if (hosts.length === 1) return rule;
        if (editing) throw Error('编辑时只能填写一个 Host。');
        return hosts.map(host => ({...rule, host}));
    },
});

import {ruleEditor} from './rule-editor.js';

export const panel = document.createElement('dialog');
panel.id = 'bp-panel';
panel.className = 'rule-dialog desk-panel';
panel.innerHTML = `
    <h2>Breakpoints 设置</h2>
    <div class="rule-toolbar">
        <label><input class="rule-switch" type="checkbox" disabled>启用断点</label>
        <span id="bp-message" role="status"></span>
    </div>
    <div class="rule-toolbar">
        <button type="button" class="btn btn-sm btn-primary" id="bp-add" disabled>＋ 添加断点</button>
        <input class="rule-filter" type="search" placeholder="筛选方法、地址或阶段" aria-label="筛选断点">
    </div>
    <div class="bp-head" aria-hidden="true">
        <span>方法</span><span>地址</span><span>暂停阶段</span>
    </div>
    <div id="bp-list" class="rule-list"></div>
    <p>更改自动保存。HTTPS 请求需先解密。命中断点后，点「待处理」查看请求或响应。</p>`;
const dialog = document.createElement('dialog');
dialog.id = 'bp-dialog';
dialog.setAttribute('aria-labelledby', 'bp-edit-title');
dialog.innerHTML = `
    <form id="bp-form">
        <h2 id="bp-edit-title">添加断点</h2>
        <div class="bp-stages" role="group" aria-label="暂停阶段">
            <strong>暂停阶段</strong>
            <label><input type="checkbox" name="request" checked> 请求 Request</label>
            <label><input type="checkbox" name="response"> 响应 Response</label>
        </div>
        <div class="bp-fields">
            <label for="bp-protocol">Protocol</label>
            <select id="bp-protocol" name="protocol">
                <option value="">任意</option><option value="http">HTTP</option><option value="https">HTTPS</option>
            </select>
            <label for="bp-method">Method</label>
            <select id="bp-method" name="method">
                <option value="">任意</option><option>GET</option><option>POST</option><option>PUT</option>
                <option>PATCH</option><option>DELETE</option><option>HEAD</option><option>OPTIONS</option>
                <option>CONNECT</option><option>TRACE</option>
            </select>
            <label for="bp-host">Host</label>
            <input id="bp-host" name="host" placeholder="例如 api.example.test" maxlength="253" spellcheck="false" autofocus>
            <label for="bp-port">Port</label>
            <input id="bp-port" name="port" type="number" min="1" max="65535" step="1" placeholder="任意">
            <label for="bp-path">Path</label>
            <input id="bp-path" name="path" placeholder="例如 /echo 或 /api/*" maxlength="2048" spellcheck="false">
            <label for="bp-query">Query</label>
            <input id="bp-query" name="query" placeholder="例如 page=1" maxlength="2048" spellcheck="false">
        </div>
        <p>留空匹配任意值。Host、Path、Query 支持通配符 *。</p>
        <p id="bp-error" role="alert"></p>
        <div class="bp-actions">
            <button class="btn btn-default" type="button" id="bp-cancel">取消</button>
            <button class="btn btn-primary" type="submit">保存</button>
        </div>
    </form>`;
const fields = ['method', 'protocol', 'host', 'port', 'path', 'query'];
export const editor = ruleEditor(panel, dialog, {
    url: '/breakpoints',
    name: '断点',
    columns(rule) {
        const stage = [rule.request && '请求', rule.response && '响应'].filter(Boolean).join('＋');
        const address = (rule.protocol ? rule.protocol + '://' : '') + (rule.host || '任意主机') +
            (rule.port ? ':' + rule.port : '') + rule.path + (rule.query ? '?' + rule.query : '');
        return [rule.method || '任意', address, stage];
    },
    status(state) {
        if (state.manual) return '抓包窗口正在使用手写规则。修改此处的规则后，将切换为表单设置。';
        const count = state.rules.filter(rule => rule.enabled).length;
        if (!count) return '暂无启用的规则';
        return state.active ? '已启用 ' + count + ' 条' : 'Intercept 已暂停';
    },
    fill(form, rule) {
        for (const field of fields) form.elements[field].value = rule?.[field] || '';
        form.elements.request.checked = rule?.request ?? true;
        form.elements.response.checked = rule?.response ?? false;
    },
    read(form) {
        const rule = Object.fromEntries(fields.map(field => [field, form.elements[field].value.trim()]));
        rule.request = form.elements.request.checked;
        rule.response = form.elements.response.checked;
        if (!rule.request && !rule.response) throw Error('请至少勾选请求或响应。');
        return rule;
    },
});

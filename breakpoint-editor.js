export const panel = document.createElement('section');
panel.id = 'bp-panel';
panel.className = 'main-menu';
panel.hidden = true;
panel.innerHTML = `
    <div class="bp-tools">
        <button type="button" class="btn btn-sm btn-primary" id="bp-add" disabled>＋ 添加断点</button>
        <span>命中任一规则时暂停，点 Resume 放行。HTTPS 需先解密。</span>
    </div>
    <div class="bp-rules">
        <div id="bp-message" role="status"></div>
        <div id="bp-list" class="rule-list"></div>
    </div>`;
const dialog = document.createElement('dialog');
dialog.id = 'bp-dialog';
dialog.setAttribute('aria-labelledby', 'bp-edit-title');
dialog.innerHTML = `
    <form id="bp-form">
        <h2 id="bp-edit-title">添加断点</h2>
        <div class="bp-fields">
            <label for="bp-method">方法 Method</label>
            <select id="bp-method" name="method"><option value="">任意</option><option>GET</option><option>POST</option><option>PUT</option><option>PATCH</option><option>DELETE</option><option>HEAD</option><option>OPTIONS</option><option>CONNECT</option><option>TRACE</option></select>
            <label for="bp-protocol">协议 Protocol</label>
            <select id="bp-protocol" name="protocol"><option value="">任意</option><option value="http">HTTP</option><option value="https">HTTPS</option></select>
            <label for="bp-host">主机 Host</label><input id="bp-host" name="host" placeholder="例如 api.example.test" maxlength="253" spellcheck="false">
            <label for="bp-port">端口 Port</label><input id="bp-port" name="port" type="number" min="1" max="65535" step="1" placeholder="任意">
            <label for="bp-path">路径 Path</label><input id="bp-path" name="path" placeholder="例如 /echo 或 /api/*" maxlength="2048" spellcheck="false">
            <label for="bp-query">查询 Query</label><input id="bp-query" name="query" placeholder="例如 page=1" maxlength="2048" spellcheck="false">
        </div>
        <p>留空匹配任意值。Host、Path、Query 支持通配符 *。</p>
        <div class="bp-stages">
            <label><input type="checkbox" name="request" checked> 请求 Request</label>
            <label><input type="checkbox" name="response"> 响应 Response</label>
        </div>
        <p id="bp-error" role="alert"></p>
        <div class="bp-actions">
            <button class="btn btn-default" type="button" id="bp-cancel">取消</button>
            <button class="btn btn-primary" type="submit">保存</button>
        </div>
    </form>`;
const style = document.createElement('style');
style.textContent = `
    header .desk-panel { height: 95px; padding: 8px 16px; gap: 20px; align-items: stretch; }
    .bp-tools { display: flex; flex-direction: column; align-items: start; justify-content: center; gap: 6px; width: min(245px, 32vw); }
    .bp-tools span { font-size: 12px; opacity: .8; white-space: normal; }
    .bp-rules { flex: 1; min-width: 0; overflow-y: auto; }
    .bp-rules [role=status] { font-size: 13px; white-space: normal; }
    .desk-panel .rule-row { display: flex; align-items: center; gap: 8px; min-height: 39px; padding: 3px 8px; }
    .desk-panel .rule-row + .rule-row { border-top: 1px solid #8884; }
    .desk-panel label { margin: 0; display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0; white-space: normal; overflow-wrap: anywhere; font-weight: 400; cursor: pointer; }
    .desk-panel input, #bp-dialog input[type=checkbox] { margin: 0; accent-color: #337ab7; }
    .rule-dialog { width: min(470px, 94vw); max-height: 90vh; overflow: auto; border: 1px solid #8886; border-radius: 10px; padding: 24px; color: var(--mitmweb-fg); background: var(--mitmweb-bg, Canvas); }
    .rule-dialog::backdrop { background: #10192366; }
    .rule-dialog h2 { margin: 0 0 18px; font-size: 20px; }
    .rule-dialog label { margin: 0; font-weight: 500; }
    .bp-fields { display: grid; grid-template-columns: auto minmax(0,1fr); align-items: center; gap: 10px 14px; }
    .bp-fields input, .bp-fields select { width: 100%; height: 32px; padding: 4px 8px; border: 1px solid #8888; border-radius: 4px; }
    .rule-dialog p { margin: 12px 0; font-size: 13px; }
    .bp-stages, .bp-actions { display: flex; gap: 16px; }
    .bp-actions { justify-content: end; gap: 8px; margin-top: 20px; }
    .rule-dialog [role=alert] { color: #cb4646; }
`;
document.head.append(style);
const fields = ['method', 'protocol', 'host', 'port', 'path', 'query'];
export const refresh = ruleEditor(panel, dialog, {
    url: '/breakpoints',
    name: '断点',
    describe(rule) {
        const stage = [rule.request && '请求', rule.response && '响应'].filter(Boolean).join('＋');
        const address = (rule.protocol ? rule.protocol + '://' : '') + (rule.host || '任意主机') +
            (rule.port ? ':' + rule.port : '') + rule.path + (rule.query ? '?' + rule.query : '');
        return [rule.method, address, stage].filter(Boolean).join(' · ');
    },
    status(state) {
        if (state.manual) return '抓包窗口正在使用手写规则。修改此处的规则后，将切换为表单设置。';
        return state.active ? '' : '当前未启用断点。';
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

function button(text, action) {
    const element = document.createElement('button');
    element.type = 'button';
    element.className = 'btn btn-sm btn-default';
    element.textContent = text;
    element.addEventListener('click', action);
    return element;
}

export function ruleEditor(panel, dialog, options) {
    const list = panel.querySelector('.rule-list');
    const add = panel.querySelector('.bp-tools button');
    const form = dialog.querySelector('form');
    const message = panel.querySelector('[role=status]');
    const error = dialog.querySelector('[role=alert]');
    const token = document.querySelector('script[src="/ssl-tab.js"]').dataset.xsrf;
    let state;
    let editing;
    let busy = false;
    let loading = false;

    async function request(rules) {
        const response = await fetch(options.url, rules ? {
            method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-XSRFToken': token},
            body: JSON.stringify({rules, version: state.version}),
        } : {});
        const data = await response.json();
        if (!response.ok) throw Error(data.error || '无法读取规则');
        return data;
    }

    function edit(index) {
        editing = index;
        const rule = state.rules[index];
        options.fill(form, rule);
        dialog.querySelector('h2').textContent = (rule ? '编辑' : '添加') + options.name;
        error.textContent = '';
        dialog.showModal();
    }

    function render() {
        list.replaceChildren();
        add.disabled = busy;
        message.textContent = options.status(state);
        state.rules.forEach((rule, index) => {
            const row = document.createElement('div');
            row.className = 'rule-row';
            const label = document.createElement('label');
            const enabled = document.createElement('input');
            enabled.type = 'checkbox';
            enabled.checked = rule.enabled;
            label.append(enabled, options.describe(rule));
            enabled.addEventListener('change', () => {
                const next = [...state.rules];
                next[index] = {...rule, enabled: enabled.checked};
                save(next);
            });
            row.append(label, button('编辑', () => edit(index)),
                button('删除', () => save(state.rules.toSpliced(index, 1))));
            list.append(row);
        });
    }

    async function save(rules) {
        if (busy) return;
        busy = true;
        const restoreFocus = panel.matches('dialog[open]') && !dialog.open;
        const adding = dialog.open && editing === -1;
        const version = state.version;
        const submit = form.querySelector('[type=submit]');
        submit.disabled = list.inert = add.disabled = true;
        try {
            state = await request(rules);
            if (dialog.open) dialog.close();
            render();
            if (adding) list.lastElementChild.scrollIntoView({block: 'nearest'});
        } catch (err) {
            try {
                state = await request();
            } catch (reloadError) {
                err.message += ' ' + reloadError.message;
            }
            render();
            if (dialog.open && state.version !== version) dialog.close();
            (dialog.open ? error : message).textContent = err.message;
        } finally {
            busy = false;
            submit.disabled = list.inert = add.disabled = false;
            if (restoreFocus && panel.open) add.focus({preventScroll: true});
        }
    }

    async function refresh() {
        if (panel.matches('[hidden], dialog:not([open])') || loading || busy || dialog.open) return;
        loading = true;
        const previous = state;
        try {
            const latest = await request();
            if (previous === state && !busy && !dialog.open) {
                state = latest;
                render();
            }
        } catch (err) {
            message.textContent = err.message;
        } finally {
            loading = false;
        }
    }

    dialog.classList.add('rule-dialog');
    document.body.append(dialog);
    dialog.addEventListener('keydown', event => event.stopPropagation());
    add.addEventListener('click', () => edit(-1));
    dialog.querySelector('[type=button]').addEventListener('click', () => dialog.close());
    form.addEventListener('submit', event => {
        event.preventDefault();
        try {
            const rule = options.read(form);
            rule.enabled = state.rules[editing]?.enabled ?? true;
            const next = [...state.rules];
            next[editing < 0 ? next.length : editing] = rule;
            save(next);
        } catch (err) {
            error.textContent = err.message;
        }
    });
    window.addEventListener('focus', refresh);
    return refresh;
}

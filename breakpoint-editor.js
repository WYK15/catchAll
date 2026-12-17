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
const style = document.createElement('style');
style.textContent = `
    #bp-panel { width: min(760px, 94vw); --columns: 74px minmax(0, 1fr) 90px; }
    #bp-message { color: var(--mitmweb-fg-muted); font-size: 13px; }
    #bp-panel .rule-toolbar label { flex: none; }
    .bp-head, #bp-list .bp-description {
        display: grid; grid-template-columns: var(--columns); gap: 10px; align-items: center;
    }
    .bp-head {
        padding: 8px 130px 8px 32px; color: var(--mitmweb-fg-muted); font-size: 12px;
        background: #8881; border: 1px solid #8885; border-bottom: 0; border-radius: 6px 6px 0 0;
    }
    #bp-list { min-height: min(210px, 30vh); border-radius: 0 0 6px 6px; }
    #bp-list .rule-row { padding: 7px 10px; }
    #bp-list .bp-description { flex: 1; min-width: 0; cursor: pointer; }
    #bp-list .bp-description > :last-child { font: 13px system-ui; color: var(--mitmweb-accent); }
    #bp-list label:has(input:not(:checked)) .bp-description > * { color: var(--mitmweb-fg-muted); }
    #bp-dialog { width: min(560px, 94vw); }
    #bp-dialog .bp-fields { grid-template-columns: auto minmax(0, 1fr) auto minmax(94px, .55fr); }
    #bp-path, #bp-query { grid-column: 2 / -1; }
    .bp-stages { flex-wrap: wrap; align-items: center; padding: 12px; margin-bottom: 18px; background: #4488bb10; border-radius: 6px; }
    @media (max-width: 600px) {
        #bp-panel, #bp-dialog { padding: 16px; }
        .bp-head { display: none; }
        #bp-list .bp-description, #bp-dialog .bp-fields { grid-template-columns: auto minmax(0, 1fr); }
        #bp-list .bp-description > :nth-child(2) { grid-area: 2 / 1 / 3 / -1; }
    }
    .desk-panel .rule-row { display: flex; align-items: center; gap: 8px; min-height: 39px; padding: 3px 8px; }
    .desk-panel .rule-row + .rule-row { border-top: 1px solid #8884; }
    .desk-panel label { margin: 0; display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0; white-space: normal; overflow-wrap: anywhere; font-weight: 400; cursor: pointer; }
    .desk-panel input, #bp-dialog input[type=checkbox] { margin: 0; accent-color: #337ab7; }
    .rule-dialog { width: min(470px, 94vw); max-height: 90vh; overflow: auto; border: 1px solid #8886; border-radius: 10px; padding: 24px; color: var(--mitmweb-fg); background: var(--mitmweb-bg, Canvas); }
    .desk-panel .rule-filter { min-width: 0; width: 100%; border: 1px solid #8886; padding: 4px 8px; border-radius: 5px; }
    .rule-dialog .rule-list { min-height: 118px; max-height: 38vh; overflow: auto; border: 1px solid #8885; border-radius: 6px; }
    .rule-dialog .rule-list:empty::before { content: '暂无匹配规则'; display: block; padding: 30px 12px; text-align: center; color: var(--mitmweb-fg-muted); }
    .rule-dialog .rule-row:hover { background: #368ace12; }
    .rule-dialog .rule-row label { font-family: ui-monospace, monospace; font-size: 13px; }
    .rule-toolbar { display: flex; align-items: center; gap: 12px; margin: 12px 0; flex-wrap: wrap; }
    .rule-toolbar .rule-filter { flex: 1; min-width: 100px; }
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

function button(text, action) {
    const element = document.createElement('button');
    element.type = 'button';
    element.className = 'btn btn-sm btn-default';
    element.textContent = text;
    element.addEventListener('click', action);
    return element;
}

export function ruleEditor(panel, dialog, options) {
    const lists = [...panel.querySelectorAll('.rule-list')];
    const toggle = panel.querySelector('.rule-switch');
    const mode = panel.querySelector('.rule-mode');
    const filters = [...panel.querySelectorAll('.rule-filter')];
    const add = panel.querySelector('[id$="-add"]');
    const form = dialog.querySelector('form');
    const message = panel.querySelector('[role=status]');
    const error = dialog.querySelector('[role=alert]');
    const token = document.querySelector('script[src="/ssl-tab.js"]').dataset.xsrf;
    let state;
    let editing;
    let busy = false;
    let loading = false;

    async function request(rules, changes) {
        const response = await fetch(options.url, rules ? {
            method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-XSRFToken': token},
            body: JSON.stringify({rules, enabled: state.enabled, mode: state.mode, version: state.version, ...changes}),
        } : {});
        const data = await response.json();
        if (!response.ok) throw Error(data.error || '无法读取规则');
        return data;
    }

    function edit(index, preset) {
        editing = index;
        const rule = state.rules[index];
        options.fill(form, rule ?? preset);
        dialog.querySelector('h2').textContent = (rule ? '编辑' : '添加') + options.name;
        error.textContent = '';
        const title = dialog.querySelector('h2');
        if (!state.enabled) title.textContent += '（功能已暂停）';
        dialog.showModal();
    }

    function render() {
        lists.forEach(list => list.replaceChildren());
        toggle.checked = state.enabled;
        toggle.disabled = false;
        if (mode) {
            mode.value = state.mode;
            mode.disabled = false;
        }
        add.disabled = busy;
        message.textContent = state.enabled ? options.status(state) : '已暂停';
        for (const link of document.querySelectorAll(`[aria-controls="${panel.id}"]`)) {
            const count = state.rules.filter(rule => rule.enabled).length;
            link.dataset.count = state.enabled ? String(count) : '暂停';
            link.title = message.textContent || '已启用 ' + count + ' 条';
        }
        state.rules.forEach((rule, index) => {
            const column = rule.exclude ? 1 : 0;
            const list = lists[column];
            const columns = options.columns?.(rule);
            const text = columns ? columns.join(' · ') : options.describe(rule);
            if (!text.toLowerCase().includes(filters[column].value.trim().toLowerCase())) return;
            const row = document.createElement('div');
            row.className = 'rule-row';
            const label = document.createElement('label');
            const enabled = document.createElement('input');
            enabled.type = 'checkbox';
            enabled.checked = rule.enabled;
            const description = document.createElement('span');
            if (columns) {
                description.className = 'bp-description';
                for (const value of columns) {
                    const cell = document.createElement('span');
                    cell.textContent = value;
                    description.append(cell);
                }
            } else {
                description.textContent = text;
            }
            description.addEventListener('click', event => event.preventDefault());
            description.addEventListener('dblclick', () => edit(index));
            label.append(enabled, description);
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

    async function save(rules, changes) {
        if (busy) return;
        busy = true;
        const adding = dialog.open && editing === -1;
        const version = state.version;
        const submit = form.querySelector('[type=submit]');
        submit.disabled = panel.inert = true;
        try {
            state = await request(rules, changes);
            if (adding) filters.forEach(filter => filter.value = '');
            if (dialog.open) dialog.close();
            render();
            if (adding) lists[rules.at(-1).exclude ? 1 : 0].lastElementChild?.scrollIntoView({block: 'nearest'});
        } catch (err) {
            try {
                state = await request();
            } catch (reloadError) {
                err.message += ' ' + reloadError.message;
            }
            render();
            if (dialog.open && state.version !== version) {
                dialog.close();
                if (panel.matches('[hidden], dialog:not([open])')) alert(err.message);
            }
            (dialog.open ? error : message).textContent = err.message;
        } finally {
            busy = false;
            submit.disabled = panel.inert = add.disabled = false;
            if (panel.open && !dialog.open) add.focus({preventScroll: true});
        }
    }

    async function refresh() {
        if (loading || busy || dialog.open) return;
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

    filters.forEach(filter => filter.addEventListener('input', () => {
        if (state) render();
    }));
    toggle.addEventListener('change', () => save(state.rules, {enabled: toggle.checked}));
    mode?.addEventListener('change', () => save(state.rules, {mode: mode.value}));
    dialog.classList.add('rule-dialog');
    document.body.append(dialog);
    dialog.addEventListener('keydown', event => event.stopPropagation());
    add.addEventListener('click', () => edit(-1));
    dialog.querySelector('[type=button]').addEventListener('click', () => dialog.close());
    form.addEventListener('submit', event => {
        event.preventDefault();
        try {
            const rule = options.read(form);
            if (Array.isArray(rule)) {
                save([...state.rules, ...rule.map(item => ({...item, enabled: true}))]);
                return;
            }
            rule.enabled = state.rules[editing]?.enabled ?? true;
            const next = [...state.rules];
            next[editing < 0 ? next.length : editing] = rule;
            save(next);
        } catch (err) {
            error.textContent = err.message;
        }
    });
    window.addEventListener('focus', refresh);
    async function create(preset) {
        if (busy || dialog.open) return;
        try {
            const latest = await request();
            if (busy || dialog.open) return;
            state = latest;
            render();
            edit(-1, preset);
        } catch (err) {
            alert(err.message);
        }
    }
    return {refresh, create};
}

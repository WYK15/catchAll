const list = document.querySelector('#bp-list');
const add = document.querySelector('#bp-add');
const dialog = document.querySelector('#bp-dialog');
const form = document.querySelector('#bp-form');
const message = document.querySelector('#bp-message');
const error = document.querySelector('#bp-error');
const fields = ['method', 'protocol', 'host', 'port', 'path', 'query'];
let state;
let editing;
let busy = false;

async function request(options) {
    const response = await fetch('breakpoints', options);
    const data = await response.json();
    if (!response.ok) throw Error(data.error || '无法读取断点规则');
    return data;
}

function button(text, action) {
    const element = document.createElement('button');
    element.type = 'button';
    element.textContent = text;
    element.addEventListener('click', action);
    return element;
}

function edit(index) {
    editing = index;
    const rule = state.rules[index];
    for (const field of fields) form.elements[field].value = rule?.[field] || '';
    form.elements.request.checked = rule?.request ?? true;
    form.elements.response.checked = rule?.response ?? false;
    document.querySelector('#bp-edit-title').textContent = rule ? '编辑断点' : '添加断点';
    error.textContent = '';
    dialog.showModal();
}

function render() {
    list.replaceChildren();
    add.disabled = busy || !state;
    if (!state) return;
    if (state.manual) message.textContent = '抓包窗口正在使用手写规则。修改此处的规则后，将切换为表单设置。';
    else if (!state.active) message.textContent = '当前未启用断点。';
    else message.textContent = '';
    state.rules.forEach((rule, index) => {
        const row = document.createElement('div');
        row.className = 'rule-row';
        const label = document.createElement('label');
        const enabled = document.createElement('input');
        enabled.type = 'checkbox';
        enabled.checked = rule.enabled;
        const stage = [rule.request && '请求', rule.response && '响应'].filter(Boolean).join('＋');
        const address = (rule.protocol ? rule.protocol + '://' : '') + (rule.host || '任意主机') +
            (rule.port ? ':' + rule.port : '') + rule.path + (rule.query ? '?' + rule.query : '');
        label.append(enabled, [rule.method, address, stage].filter(Boolean).join(' · '));
        enabled.addEventListener('change', () => save(state.rules.map((r, i) =>
            i === index ? {...r, enabled:enabled.checked} : r)));
        row.append(label, button('编辑', () => edit(index)),
            button('删除', () => save(state.rules.filter((_, i) => i !== index))));
        list.append(row);
    });
}

async function save(rules) {
    if (busy) return;
    busy = true;
    const version = state.version;
    const inside = dialog.open;
    form.querySelector('[type=submit]').disabled = true;
    list.inert = true;
    add.disabled = true;
    try {
        state = await request({method:'POST', headers:{'Content-Type':'application/json'},
            body:JSON.stringify({rules, version})});
        if (inside) dialog.close();
        render();
    } catch (err) {
        // A different revision may have removed or reordered the edited row.
        try { state = await request(); } catch { /* The original error is shown below. */ }
        render();
        if (inside && state.version !== version) dialog.close();
        (dialog.open ? error : message).textContent = err.message;
    } finally {
        busy = false;
        form.querySelector('[type=submit]').disabled = false;
        list.inert = false;
        add.disabled = !state;
    }
}

add.addEventListener('click', () => edit(-1));
document.querySelector('#bp-cancel').addEventListener('click', () => dialog.close());
form.addEventListener('submit', event => {
    event.preventDefault();
    const rule = Object.fromEntries(fields.map(field => [field, form.elements[field].value.trim()]));
    rule.enabled = state.rules[editing]?.enabled ?? true;
    rule.request = form.elements.request.checked;
    rule.response = form.elements.response.checked;
    if (!rule.request && !rule.response) {
        error.textContent = '请至少勾选请求或响应。';
        return;
    }
    const next = [...state.rules];
    next[editing < 0 ? next.length : editing] = rule;
    save(next);
});

let loading = false;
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
window.addEventListener('focus', refresh);
refresh();

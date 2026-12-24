import {installFind} from './find-session.js';

const source = document.querySelector('#records');
const records = JSON.parse(source.textContent);
source.remove();
const list = document.querySelector('tbody');
const detail = document.querySelector('article');
const search = document.querySelector('input');
const count = document.querySelector('output');

function describe(record) {
    const {request, response, client_conn, server_conn} = record;
    const address = server_conn?.address?.join(':') || '';
    const name = record.url || request?.questions?.map(question => question.name).join(', ') ||
        record.comment || client_conn?.sni || address;
    const method = request?.method || record.type.toUpperCase();
    const status = record.error ? '错误' : response?.status_code ?? '—';
    const size = record.messages_meta?.contentLength ?? response?.contentLength ?? '—';
    const time = new Date(record.timestamp_created * 1000).toTimeString().slice(0, 8);
    const index = [name, method, status, record.comment, client_conn?.sni, address, server_conn?.peername,
        response?.answers?.map(answer => answer.data)].join(' ').toLowerCase();
    return {record, index, cells: [time, method, name, status, size]};
}

const exportOptions = [
    ['raw_request', 'Copy raw request'],
    ['raw_response', 'Copy raw response'],
    ['raw', 'Copy raw request and response'],
    ['curl', 'Copy as cURL'],
    ['httpie', 'Copy as HTTPie'],
];

function exportValue(record, key) {
    const exports = record.exports;
    if (!exports) return undefined;
    if (Object.hasOwn(exports, key)) return exports[key];
    if (key === 'raw') {
        const parts = [exports.raw_request, exports.raw_response].filter(part => part !== undefined);
        return parts.length ? parts.join('\r\n\r\n') : undefined;
    }
    return undefined;
}

async function copyText(text) {
    if (navigator.clipboard?.writeText) {
        try {
            await navigator.clipboard.writeText(text);
            return;
        } catch {
            // Fall through to legacy copy when clipboard API is unavailable or denied.
        }
    }
    const area = document.createElement('textarea');
    area.value = text;
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.append(area);
    area.select();
    try {
        if (!document.execCommand('copy')) throw new Error('copy failed');
    } finally {
        area.remove();
    }
}

let closeExportMenu = null;
document.addEventListener('click', event => {
    if (closeExportMenu && !event.target.closest('.export-bar')) closeExportMenu();
});
document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && closeExportMenu) closeExportMenu();
});

function buildExportBar(record) {
    const bar = document.createElement('div');
    bar.className = 'export-bar';
    const status = document.createElement('span');
    status.className = 'export-status';
    status.setAttribute('role', 'status');
    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'export-trigger';
    trigger.textContent = 'Export ▾';
    trigger.title = 'Export flow.';
    trigger.setAttribute('aria-haspopup', 'menu');
    trigger.setAttribute('aria-expanded', 'false');
    const isHttp = record.type === 'http';
    trigger.disabled = !isHttp;
    const menu = document.createElement('div');
    menu.className = 'export-menu';
    menu.setAttribute('role', 'menu');
    menu.hidden = true;
    let timer;
    const close = () => {
        menu.hidden = true;
        trigger.setAttribute('aria-expanded', 'false');
        if (closeExportMenu === close) closeExportMenu = null;
    };
    const feedback = text => {
        clearTimeout(timer);
        status.textContent = text;
        timer = setTimeout(() => { status.textContent = ''; }, 2000);
    };
    for (const [key, label] of exportOptions) {
        const value = isHttp ? exportValue(record, key) : undefined;
        const option = document.createElement('button');
        option.type = 'button';
        option.setAttribute('role', 'menuitem');
        option.textContent = label;
        option.disabled = value === undefined;
        option.addEventListener('click', async () => {
            close();
            try {
                await copyText(value);
                feedback('已复制');
            } catch {
                feedback('复制失败');
            }
        });
        menu.append(option);
    }
    trigger.addEventListener('click', () => {
        if (!menu.hidden) {
            close();
            return;
        }
        closeExportMenu?.();
        menu.hidden = false;
        trigger.setAttribute('aria-expanded', 'true');
        closeExportMenu = close;
    });
    bar.append(status, trigger, menu);
    return bar;
}

let selected;
function show(row, item) {
    closeExportMenu?.();
    selected = item.record;
    list.querySelector('[aria-selected=true]')?.removeAttribute('aria-selected');
    row.setAttribute('aria-selected', 'true');
    const {record, cells} = item;
    const head = document.createElement('div');
    head.className = 'detail-head';
    const title = document.createElement('h3');
    title.textContent = cells[2];
    head.append(title, buildExportBar(record));
    detail.replaceChildren(head);
    detail.scrollTop = 0;
    function block(label, value, open = true) {
        const group = document.createElement('details');
        group.open = open;
        const summary = document.createElement('summary');
        summary.textContent = label;
        const text = document.createElement('pre');
        text.textContent = typeof value === 'string' ? value : JSON.stringify(value, null, 2);
        group.append(summary, text);
        detail.append(group);
        return group;
    }
    if (record.error) block('错误', record.error.msg);
    if (record.comment && record.comment !== cells[2]) block('备注', record.comment);
    for (const [label, message] of [['Request', record.request], ['Response', record.response]]) {
        if (!message) continue;
        if (record.type !== 'http') {
            block(label, message);
            continue;
        }
        const line = message.method ? `${message.method} ${message.path} ${message.http_version}` :
            `${message.http_version} ${message.status_code} ${message.reason}`;
        const group = block(label, message.body ?? '未保存正文');
        group.dataset.side = label.toLowerCase();
        const start = document.createElement('pre');
        start.textContent = line;
        const headers = block(`Headers (${message.headers.length})`,
            message.headers.map(pair => pair.join(': ')).join('\n'), false);
        group.lastChild.before(start, headers);
    }
    if (record.messages) block('Messages', record.messages);
    block('Connection', {client: record.client_conn, server: record.server_conn,
        bytes: record.messages_meta?.contentLength}, !record.request);
    block('Timing', {start: new Date(record.timestamp_created * 1000).toLocaleString(),
        request: record.request?.timestamp_start, response: record.response?.timestamp_start,
        end: record.response?.timestamp_end ?? record.client_conn?.timestamp_end}, false);
}

const items = records.map(describe);
function render() {
    const query = search.value.trim().toLowerCase();
    const matches = items.filter(item => item.index.includes(query));
    count.textContent = `${matches.length} / ${items.length}`;
    selected = null;
    list.replaceChildren();
    for (const item of matches) {
        const row = list.insertRow();
        row.tabIndex = 0;
        row.dataset.record = item.record.id;
        for (const value of item.cells) row.insertCell().textContent = value;
        row.addEventListener('click', () => show(row, item));
        row.addEventListener('keydown', event => {
            if (event.key === 'Enter') show(row, item);
        });
    }
    if (matches.length) show(list.rows[0], matches[0]);
    else detail.textContent = items.length ? '没有匹配的记录' : '文件中没有抓包记录';
}
search.addEventListener('input', render);
render();

const find = document.createElement('button');
find.textContent = 'Find in Session…';
search.before(find);
installFind(find, () => records, () => selected ? [selected] : [], (record, field) => {
    const locate = () => Array.from(list.rows).find(row => row.dataset.record === record.id);
    if (!locate()) {
        search.value = '';
        render();
    }
    const row = locate();
    row.click();
    row.scrollIntoView({block: 'nearest'});
    const [side, part] = field.split('.');
    const group = detail.querySelector('[data-side="' + side + '"]');
    if (part === 'headers') group.querySelector('details').open = true;
    if (part !== 'url') group.scrollIntoView({block: 'start'});
    return true;
});

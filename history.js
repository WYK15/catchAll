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

let selected;
function show(row, item) {
    selected = item.record;
    list.querySelector('[aria-selected=true]')?.removeAttribute('aria-selected');
    row.setAttribute('aria-selected', 'true');
    const {record, cells} = item;
    const title = document.createElement('h3');
    title.textContent = cells[2];
    detail.replaceChildren(title);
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

import {installFind} from './find-session.js';

function locationOf(flow) {
    const request = flow.type === 'http' && flow.request;
    const [address, port] = flow.server_conn?.address ?? [];
    const host = (request?.pretty_host || request?.host || flow.client_conn?.sni || address || '').toLowerCase();
    return {
        host, port: request?.port || port, protocol: request?.scheme || '',
        path: request?.path.split('?')[0] || '',
    };
}

function button(label, action) {
    const node = document.createElement('button');
    node.type = 'button';
    node.textContent = label;
    node.title = label;
    node.onclick = action;
    return node;
}

export function installNavigator(root, editors) {
    const store = window.backend.store;
    const storageKey = 'catchAll.focus';
    const focused = new Set(JSON.parse(localStorage.getItem(storageKey) || '[]'));
    const bar = document.createElement('div');
    bar.id = 'desk-views';
    bar.innerHTML = `
        <button aria-pressed="true">Sequence</button>
        <button aria-pressed="false">Structure</button>
        <label><input type="checkbox"> Focused</label>
        <button title="管理关注域名">关注列表</button>
        <button hidden></button>`;
    root.querySelector('header').after(bar);
    const [sequence, structure, manage, pending] = bar.querySelectorAll('button');
    const find = document.createElement('button');
    find.textContent = 'Find in Session…';
    find.title = '查找会话内容 (⌘F / Ctrl+F)';
    pending.before(find);
    const only = bar.querySelector('input');
    const pane = document.createElement('div');
    pane.id = 'desk-tree';
    const menu = document.createElement('div');
    menu.id = 'desk-menu';
    menu.hidden = true;
    const favorites = document.createElement('dialog');
    favorites.className = 'rule-dialog';
    favorites.setAttribute('aria-label', '关注域名');
    favorites.addEventListener('keydown', event => event.stopPropagation());
    favorites.innerHTML = '<h2>关注域名</h2><div class="rule-list"></div><form method="dialog" class="bp-actions"><button class="btn btn-default">关闭</button></form>';
    document.body.append(menu, favorites);
    const style = document.createElement('style');
    style.textContent = `
        #desk-views:not([hidden]) { display: flex; flex: none; align-items: center; gap: 4px; padding: 5px 14px; border-bottom: 1px solid #8884; }
        #desk-views label { margin: 0 2px 0 12px; font-weight: 400; }
        #desk-views input { vertical-align: middle; margin: 0; }
        #desk-views button, #desk-tree button, #desk-menu button {
            color: inherit; background: transparent; border: none; padding: 4px 10px; border-radius: 4px; text-align: left;
        }
        #desk-views button:hover, #desk-tree button:hover, #desk-menu button:hover { background: #5588bb22; }
        #desk-views button[aria-pressed=true], #desk-tree button[aria-current=true] { background: #2685ce24; color: var(--mitmweb-accent); font-weight: 600; }
        #desk-views button:last-child { margin-left: auto; color: #cc7128; }
        #desk-tree { display: block; flex: 1 1 50%; width: 50%; min-width: 200px; height: 100%; overflow: auto; padding: 8px; }
        #desk-tree + .flow-table { display: none; }
        #desk-tree details { display: block; padding-left: 14px; }
        #desk-tree summary { display: list-item; min-height: 28px; cursor: pointer; padding: 5px 0; overflow-wrap: anywhere; font-weight: 500; }
        #desk-tree summary::marker { color: var(--mitmweb-fg-muted); }
        #desk-tree button { display: block; width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font: 13px/22px ui-monospace,monospace; }
        #desk-tree button[data-blocked] { color: #d45745; }
        #desk-menu { position: fixed; z-index: 10000; border: 1px solid #8885; padding: 5px; border-radius: 8px;
            color: var(--mitmweb-fg); background: var(--mitmweb-bg,Canvas); box-shadow: 0 8px 28px #0003; max-height: 92vh; overflow: auto; }
        #desk-menu button { display: block; width: 100%; padding: 6px 12px; }
        #desk-menu strong { display: block; padding: 6px 12px; max-width: 290px; overflow-wrap: anywhere; border-bottom: 1px solid #8884; }
    `;
    document.head.append(style);

    let tree = false;
    let waiting = false;
    let revealId;
    const expanded = new Set();
    function showFavorites() {
        const list = favorites.querySelector('.rule-list');
        list.replaceChildren();
        if (!focused.size) list.textContent = '右键请求或域名，选择 Focus 即可关注。';
        for (const host of focused) {
            list.append(button('取消关注 · ' + host, () => {
                toggleFocus(host);
                showFavorites();
            }));
        }
        if (!favorites.open) favorites.showModal();
    }
    function toggleFocus(host) {
        if (focused.has(host)) focused.delete(host);
        else focused.add(host);
        localStorage.setItem(storageKey, JSON.stringify([...focused]));
        if (!focused.size) only.checked = false;
        render();
    }
    function context(event, flow, group = false) {
        const {host, port, path, protocol} = locationOf(flow);
        if (!host) return;
        event.preventDefault();
        event.stopPropagation();
        const title = document.createElement('strong');
        title.textContent = host;
        menu.replaceChildren(title);
        function add(label, action) {
            menu.append(button(label, async () => {
                menu.hidden = true;
                try {
                    await action();
                } catch (error) {
                    alert(error.message);
                }
            }));
        }
        const http = !group && flow.type === 'http';
        if (http) add('Copy URL', () => navigator.clipboard.writeText(flow.url));
        add('Copy Host', () => navigator.clipboard.writeText(host));
        add(focused.has(host) ? '取消 Focus' : 'Focus', () => toggleFocus(host));
        const ssl = {keyword: host, port: group ? '' : port, match: 'host'};
        add('SSL · Include…', () => editors.ssl.create(ssl));
        add('SSL · Exclude…', () => editors.ssl.create({...ssl, exclude: true}));
        add('Block Host…', () => editors.blocks.create({host}));
        if (http) {
            const target = {host, port, path, protocol};
            add('Block URL…', () => editors.blocks.create(target));
            add('Breakpoints…', () => editors.breakpoints.create({...target, method: flow.request.method}));
        }
        menu.hidden = false;
        menu.style.left = Math.max(0, Math.min(event.clientX, innerWidth - menu.offsetWidth - 6)) + 'px';
        menu.style.top = Math.max(0, Math.min(event.clientY, innerHeight - menu.offsetHeight - 6)) + 'px';
        menu.querySelector('button').focus();
    }
    document.addEventListener('pointerdown', event => {
        if (!menu.contains(event.target)) menu.hidden = true;
    }, true);
    document.addEventListener('keydown', event => {
        if (!menu.hidden && event.key === 'Escape') {
            menu.hidden = true;
            event.stopPropagation();
        }
    }, true);
    root.addEventListener('contextmenu', event => {
        const row = event.target.closest('.flow-table tbody tr');
        if (!row?.cells.length) return;
        // mitmweb renders a spacer followed by the visible slice of flows.view.
        const spacer = row.parentElement.firstElementChild;
        const start = Math.round(parseFloat(spacer.style.height) / parseFloat(row.style.height));
        const flow = store.getState().flows.view[start + row.sectionRowIndex - 1];
        if (flow) context(event, flow);
    });

    function render() {
        const table = root.querySelector('.flow-table');
        bar.hidden = !table;
        only.disabled = !focused.size;
        manage.textContent = '关注列表 (' + focused.size + ')';
        const flows = store.getState().flows;
        const queue = flows.list.filter(flow => flow.intercepted);
        if (!queue.length) waiting = false;
        pending.hidden = !queue.length;
        pending.textContent = '待处理 (' + queue.length + ')';
        pending.setAttribute('aria-pressed', String(waiting));
        structure.setAttribute('aria-pressed', String(tree && !waiting));
        sequence.setAttribute('aria-pressed', String(!tree && !waiting));
        if (!table || (!tree && !only.checked && !waiting)) {
            pane.remove();
            // Filter updates can arrive after selection. Scroll once the virtual list contains the target.
            if (revealId && table) {
                const index = flows._viewIndex.get(revealId);
                if (!flows.selectedIds.has(revealId)) {
                    revealId = undefined;
                } else if (index !== undefined) {
                    const height = table.querySelector('tbody tr:nth-child(2)')?.offsetHeight;
                    if (height) {
                        table.scrollTop = index * height - (table.clientHeight - table.querySelector('thead').offsetHeight - height) / 2;
                        revealId = undefined;
                    }
                }
            }
            return;
        }
        if (pane.nextSibling !== table) {
            delete pane.dataset.selected;
            table.before(pane);
        }
        const scroll = pane.scrollTop;
        const fragment = document.createDocumentFragment();
        const groups = new Map();
        const selected = flows.selected[0]?.id;
        const reveal = tree && pane.dataset.selected !== selected && selected !== undefined;
        pane.dataset.selected = selected || '';
        function group(parent, key, label, flow) {
            if (!groups.has(key)) {
                const details = document.createElement('details');
                const summary = document.createElement('summary');
                summary.textContent = label;
                if (flow) summary.oncontextmenu = event => context(event, flow, true);
                details.dataset.key = key;
                details.append(summary);
                details.open = expanded.has(key);
                details.ontoggle = () => {
                    if (!details.isConnected) return;
                    if (details.open) expanded.add(key);
                    else expanded.delete(key);
                };
                parent.append(details);
                groups.set(key, details);
            }
            return groups.get(key);
        }
        for (const flow of waiting ? queue : flows.view) {
            const {host, path} = locationOf(flow);
            const favorite = focused.has(host);
            if (!waiting && only.checked && !favorite) continue;
            let parent = fragment;
            if (tree && !waiting) {
                if (focused.size && !favorite) parent = group(fragment, '/', 'Other Hosts');
                parent = group(parent, host, (favorite ? '★ ' : '') + (host || '其他'), flow);
                let key = host;
                for (const part of path.split('/').slice(1, -1).filter(Boolean)) {
                    key += '/' + part;
                    parent = group(parent, key, part);
                }
            }
            const status = flow.intercepted ? (flow.response ? '响应暂停' : '请求暂停') :
                flow.error ? '错误' : flow.response?.status_code;
            const label = [flow.request?.method, flow.url, status, flow.comment || (!flow.url && host)].filter(Boolean).join('  ');
            if (reveal && flow.id === selected) {
                for (let node = parent; node instanceof HTMLDetailsElement; node = node.parentNode) {
                    node.open = true;
                    expanded.add(node.dataset.key);
                }
            }
            const item = button(label, () => store.dispatch({type: 'flows/select', payload: [flow]}));
            item.setAttribute('aria-current', String(flows.selectedIds.has(flow.id)));
            if (flow.comment?.includes('Blocked')) item.dataset.blocked = '';
            item.oncontextmenu = event => context(event, flow);
            parent.append(item);
        }
        if (groups.has('/')) fragment.append(groups.get('/'));
        pane.replaceChildren(fragment.childNodes.length ? fragment : '没有匹配的记录');
        pane.scrollTop = scroll;
        if (reveal) pane.querySelector('[aria-current=true]')?.scrollIntoView({block: 'nearest'});
    }
    function changeView(value) {
        tree = value;
        waiting = false;
        render();
    }
    installFind(find, () => store.getState().flows.list, () => store.getState().flows.selected, (flow, field) => {
        const {flows} = store.getState();
        const record = flows.byId.get(flow.id);
        if (!record) return false;
        if (!flows._viewIndex.has(flow.id)) store.dispatch({type: 'ui/filters/setFilter', payload: ''});
        only.checked = false;
        changeView(false);
        revealId = flow.id;
        // mitmweb 12.3.1 uses tab 1 for Flow List.
        store.dispatch({type: 'ui/tabs/setCurrent', payload: 1});
        store.dispatch({type: 'flows/select', payload: [record]});
        store.dispatch({type: 'ui/flow/selectTab', payload: field.split('.')[0]});
        requestAnimationFrame(render);
        return true;
    });
    structure.onclick = () => changeView(true);
    sequence.onclick = () => changeView(false);
    only.onchange = () => changeView(tree);
    manage.onclick = showFavorites;
    pending.onclick = () => {
        waiting = !waiting;
        render();
    };
    let frame;
    let previous;
    store.subscribe(() => {
        const {flows, ui} = store.getState();
        if (previous?.flows === flows && previous.tabs === ui.tabs) return;
        previous = {flows, tabs: ui.tabs};
        if (frame) return;
        frame = requestAnimationFrame(() => {
            frame = null;
            render();
        });
    });
    render();
    return {find, manage};
}

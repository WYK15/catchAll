const labels = {
    'request.url': 'Request URL',
    'request.headers': 'Request Header',
    'request.body': 'Request Body',
    'response.headers': 'Response Header',
    'response.body': 'Response Body',
};

export function installFind(trigger, records, selection, reveal) {
    const dialog = document.createElement('dialog');
    dialog.id = 'find-session';
    dialog.setAttribute('aria-labelledby', 'find-title');
    dialog.innerHTML = `
        <form>
            <h2 id="find-title">Find in Session</h2>
            <input name="query" aria-label="查找内容" list="find-recent" placeholder="输入查找内容" autocomplete="off" spellcheck="false" autofocus>
            <datalist id="find-recent"></datalist>
            <small></small>
            <div class="find-options">
                <label><input type="checkbox" name="regex"> Regular expression</label>
                <label><input type="checkbox" name="sensitive"> Case sensitive</label>
                <label><input type="checkbox" name="words"> Whole words</label>
            </div>
            <fieldset><legend>Scope</legend>
                <div class="find-options">
                    <label><input type="radio" name="scope" value="session" checked> Session</label>
                    <label><input type="radio" name="scope" value="selected"> Selected</label>
                    <label><input type="radio" name="scope" value="path"> Path</label>
                    <input name="path" aria-label="限定路径" placeholder="/api/*" disabled>
                </div>
            </fieldset>
            <fieldset><legend>Include</legend>
                <div class="find-options">
                    ${Object.entries(labels).map(([key, label]) =>
                        `<label><input type="checkbox" name="field" value="${key}" checked> ${label}</label>`).join('')}
                </div>
            </fieldset>
            <div class="find-controls">
                <span role="status"></span>
                <button type="button" disabled>Previous</button>
                <button type="button" disabled>Next</button>
                <button type="button">关闭</button>
                <button type="submit" disabled>Find</button>
            </div>
        </form>
        <div class="find-results" aria-label="查找结果"></div>`;
    const style = document.createElement('style');
    style.textContent = `
        #find-session { width:min(840px,95vw); box-sizing:border-box; max-height:92vh; padding:20px;
            border:1px solid #8886; border-radius:12px; color:var(--mitmweb-fg,CanvasText);
            background:var(--mitmweb-bg,Canvas); font:13px/1.5 system-ui,sans-serif; box-shadow:0 16px 50px #0003; }
        #find-session { position:fixed; z-index:1000; inset:0; margin:auto; overflow:auto }
        #find-session.docked { inset: auto 10px 10px auto; width:clamp(350px,46vw,560px); max-width:95vw; padding:14px }
        #find-session.docked .find-results { height:clamp(130px,25vh,300px) }
        #find-session.docked .find-options { gap:6px 12px }
        #find-session.docked fieldset { margin:6px 0; padding:6px 10px 10px }
        #find-session h2 { cursor:move; user-select:none; touch-action:none }
        #find-session h2 { font-size:19px; margin:0 0 16px }
        #find-session input:not([type]) { width:100%; padding:6px 9px; box-sizing:border-box; margin:0; min-width:120px;
            color:inherit; background:transparent; border:1px solid #8887; border-radius:5px }
        #find-session input:disabled { opacity:.5 }
        #find-session input[type] { width:auto; margin:0; padding:0; accent-color:#1976d2 }
        #find-session small { display:block; margin:6px 0; color:var(--mitmweb-fg-muted,inherit); font-size:12px }
        #find-session .find-options, #find-session .find-controls { display:flex; align-items:center; flex-wrap:wrap; gap:10px 20px }
        #find-session label { display:flex; gap:6px; align-items:center; font-weight:400; margin:0; cursor:pointer }
        #find-session fieldset { border:1px solid #8886; border-radius:6px; padding:10px 14px 14px; margin:12px 0; min-width:0 }
        #find-session legend { color:inherit; padding:0 5px; font:600 12px system-ui; margin:0; width:auto; border:0 }
        #find-session input[name=path] { flex:1 }
        #find-session .find-controls { margin:16px 0 12px; gap:8px; justify-content:end }
        #find-session [role=status] { margin-right:auto; overflow-wrap:anywhere }
        #find-session button { border:1px solid #8885; background:#8881; color:inherit; border-radius:5px; padding:5px 14px; cursor:pointer }
        #find-session button[type=submit] { background:#166ecc; color:white }
        #find-session button:disabled { opacity:.48; cursor:default }
        #find-session .find-results { height:clamp(160px,36vh,430px); overflow:auto; border:1px solid #8886; border-radius:6px }
        #find-session .find-results button { display:block; width:100%; background:transparent; border:0; border-bottom:1px solid #8884;
            border-radius:0; padding:9px 12px; text-align:left; font:13px/1.6 ui-monospace,monospace; overflow-wrap:anywhere }
        #find-session .find-results button:hover { background:#3782cc12 }
        #find-session .find-results button[aria-current=true] { background:#3782cc24; box-shadow:inset 3px 0 #2786dc }
        #find-session .find-results span { display:block; font:12px/1.6 system-ui; white-space:nowrap; text-overflow:ellipsis; overflow:hidden }
        #find-session mark { color:#342700; background:#ffe28a; border-radius:2px }
    `;
    document.head.append(style);
    document.body.append(dialog);
    const form = dialog.querySelector('form');
    const {query, path, scope, regex, sensitive, words} = form.elements;
    const selected = form.querySelector('[value=selected]');
    const [previous, next, cancel, find] = form.querySelectorAll('button');
    const status = form.querySelector('[role=status]');
    const list = dialog.querySelector('.find-results');
    const recent = form.querySelector('datalist');
    let worker;
    let current = -1;
    let selectedRecords;

    function stop() {
        worker?.terminate();
        worker = null;
        cancel.textContent = '关闭';
    }

    function reset() {
        stop();
        list.replaceChildren();
        current = -1;
        previous.disabled = next.disabled = true;
        path.disabled = scope.value !== 'path';
        form.querySelector('small').textContent = regex.checked ? '使用 JavaScript 正则表达式' :
            '通配符 * 匹配任意长度，? 匹配单个字符，用 \\ 转义。';
        const included = form.querySelector('[name=field]:checked');
        status.textContent = !included ? '请至少选择一项内容' :
            !path.disabled && !path.value.trim() ? '请输入路径' : '';
        find.disabled = !query.value || !included || !!status.textContent;
    }

    const titleBar = dialog.querySelector('h2');
    function position(left, top) {
        const x = Math.max(0, Math.min(left, innerWidth - dialog.offsetWidth));
        const y = Math.max(0, Math.min(top, innerHeight - dialog.offsetHeight));
        dialog.style.inset = y + 'px auto auto ' + x + 'px';
    }
    titleBar.onpointerdown = event => {
        if (event.button !== 0) return;
        const dx = event.clientX - dialog.offsetLeft;
        const dy = event.clientY - dialog.offsetTop;
        titleBar.setPointerCapture(event.pointerId);
        titleBar.onpointermove = move => position(move.clientX - dx, move.clientY - dy);
        titleBar.onlostpointercapture = () => titleBar.onpointermove = null;
    };
    window.addEventListener('resize', () => {
        if (dialog.open && dialog.style.inset) position(dialog.offsetLeft, dialog.offsetTop);
    });

    function open() {
        if (dialog.open) {
            query.focus();
            query.select();
            return;
        }
        dialog.classList.remove('docked');
        dialog.style.inset = '';
        selectedRecords = selection().filter(flow => flow.type === 'http');
        selected.disabled = !selectedRecords.length;
        if (selected.disabled && selected.checked) scope.value = 'session';
        reset();
        dialog.show();
        query.select();
    }
    trigger.addEventListener('click', open);
    document.addEventListener('keydown', event => {
        if (!(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== 'f' || event.shiftKey) return;
        if (document.querySelector('dialog:modal') || event.target.closest('input,textarea,[contenteditable=true]')) return;
        event.preventDefault();
        event.stopPropagation();
        open();
    }, true);
    dialog.addEventListener('keydown', event => {
        event.stopPropagation();
        if (event.key === 'Escape') event.preventDefault();
    });
    dialog.addEventListener('close', stop);
    form.addEventListener('input', reset);
    cancel.onclick = () => worker ? reset() : dialog.close();

    function move(index, scroll = true) {
        const rows = list.children;
        if (!rows.length) return;
        rows[current]?.removeAttribute('aria-current');
        current = (index + rows.length) % rows.length;
        const row = rows[current];
        row.setAttribute('aria-current', 'true');
        if (scroll) row.scrollIntoView({block: 'nearest'});
        status.textContent = (current + 1) + ' / ' + rows.length + list.dataset.note;
    }
    previous.onclick = () => move(current - 1);
    next.onclick = () => move(current + 1);

    form.onsubmit = event => {
        event.preventDefault();
        if (find.disabled) return;
        reset();
        const flows = scope.value === 'selected' ? selectedRecords : records().filter(flow => flow.type === 'http');
        const fields = new FormData(form).getAll('field');
        worker = new Worker('/find-worker.js');
        cancel.textContent = '停止';
        find.disabled = true;
        status.textContent = '正在查找…';
        worker.onerror = () => {
            reset();
            status.textContent = '查找失败，请重新打开页面。';
        };
        worker.onmessage = ({data}) => {
            if (data.progress) {
                status.textContent = '正在查找 ' + data.progress + ' / ' + flows.length;
                return;
            }
            stop();
            find.disabled = false;
            if (data.error) {
                status.textContent = data.error;
                return;
            }
            const terms = new Set([query.value, ...Array.from(recent.options, option => option.value)]);
            recent.replaceChildren(...Array.from(terms).slice(0, 10).map(term => new Option(term)));
            list.dataset.note = (data.capped ? ' · 仅显示前 1000 项' : '') +
                (data.skipped ? ' · ' + data.skipped + ' 段正文读取失败' : '');
            status.textContent = '未找到匹配项' + list.dataset.note;
            for (const [index, match] of data.results.entries()) {
                const flow = flows[match.index];
                const row = document.createElement('button');
                const title = document.createElement('span');
                title.textContent = labels[match.field] + '  ·  ' + flow.request.method + '  ' + flow.url;
                const mark = document.createElement('mark');
                mark.textContent = match.hit;
                row.append(title, match.before, mark, match.after);
                row.title = '单击选中，双击或按 Enter 跳转';
                row.onclick = event => {
                    move(index, false);
                    if (event.detail === 0) jump();
                };
                row.ondblclick = jump;
                function jump() {
                    if (!reveal(flow, match.field)) {
                        status.textContent = '该记录已移除，请重新查找。';
                        return;
                    }
                    if (!dialog.style.inset && !dialog.classList.contains('docked')) {
                        dialog.classList.add('docked');
                        row.scrollIntoView({block: 'nearest'});
                    }
                }
                list.append(row);
            }
            previous.disabled = next.disabled = list.children.length < 2;
            move(0);
        };
        worker.postMessage({flows, fields, query: query.value, regex: regex.checked,
            sensitive: sensitive.checked, words: words.checked, path: path.disabled ? '' : path.value.trim()});
    };
}

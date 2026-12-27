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
    const token = document.querySelector('script[data-catchall]').dataset.xsrf;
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

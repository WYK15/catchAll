export function installSessions(nav) {
    const token = document.querySelector('script[data-catchall]').dataset.xsrf;
    const header = nav.parentElement;
    const clearButton = document.createElement('button');
    clearButton.id = 'desk-clear';
    clearButton.textContent = 'Clear';
    clearButton.title = '清空本次抓包的全部记录和事件日志';
    const capture = [...nav.querySelectorAll('a')].find(link => link.textContent.trim() === 'Capture');
    capture.after(clearButton);
    clearButton.addEventListener('click', clearAll);
    async function clearAll() {
        if (clearButton.disabled) return;
        clearButton.disabled = true;
        try {
            const response = await fetch('/clear', {method: 'POST', headers: {'X-XSRFToken': token}});
            if (!response.ok) throw Error(await response.text());
        } catch (error) {
            alert('清空失败：' + error.message);
        } finally {
            clearButton.disabled = false;
        }
    }
    function installDeleteAll() {
        const remove = header.querySelector('button[title="[d]elete flow"]');
        if (!remove || header.querySelector('#desk-delete-all')) return;
        const clear = remove.cloneNode(true);
        clear.id = 'desk-delete-all';
        clear.title = clearButton.title;
        clear.lastChild.textContent = 'Delete All';
        clear.addEventListener('click', clearAll);
        remove.after(clear);
    }
    new MutationObserver(installDeleteAll).observe(header, {childList: true, subtree: true});
    installDeleteAll();
    const toggle = document.createElement('button');
    toggle.id = 'desk-record';
    toggle.className = 'btn btn-sm';
    toggle.title = '暂停期间继续转发流量，不记录新请求，也不触发新断点';
    nav.insertBefore(toggle, nav.querySelector('.connection-indicator'));
    const store = window.backend.store;
    let saving = false;
    function sync() {
        const recording = store.getState().options.desk_recording;
        toggle.disabled = saving || recording === undefined;
        toggle.dataset.recording = String(recording);
        toggle.textContent = recording === undefined ? '读取中…' : recording ? '● 暂停抓取' : '▶ 开始抓取';
    }
    store.subscribe(() => {
        if (toggle.dataset.recording !== String(store.getState().options.desk_recording)) sync();
    });
    sync();
    toggle.addEventListener('click', async () => {
        saving = true;
        sync();
        try {
            const response = await fetch('/options', {
                method: 'PUT',
                headers: {'Content-Type': 'application/json', 'X-XSRFToken': token},
                body: JSON.stringify({desk_recording: !store.getState().options.desk_recording}),
            });
            if (!response.ok) throw Error(await response.text());
        } catch (error) {
            alert('无法切换抓取状态：' + error.message);
        } finally {
            saving = false;
            sync();
        }
    });
    document.addEventListener('change', event => {
        const input = event.target;
        if (input.type !== 'file' || input.closest('a')?.textContent.trim() !== 'Open...') return;
        event.stopImmediatePropagation();
        if (!input.files.length) return;
        const form = document.createElement('form');
        form.hidden = true;
        form.method = 'POST';
        form.action = '/flows/dump';
        form.target = '_blank';
        form.rel = 'noopener';
        form.enctype = 'multipart/form-data';
        const xsrf = document.createElement('input');
        xsrf.name = '_xsrf';
        xsrf.value = token;
        const file = document.createElement('input');
        file.type = 'file';
        file.name = 'file';
        file.files = input.files;
        form.append(xsrf, file);
        document.body.append(form);
        form.submit();
        form.remove();
        input.value = '';
        document.body.click();
    }, true);
}

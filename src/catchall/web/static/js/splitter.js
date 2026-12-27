export function installRequestSplitter(root) {
    const selector = '.flow-detail section.request > .headers + hr';
    root.addEventListener('pointerdown', event => {
        if (event.button !== 0 || !event.target.matches(selector)) return;
        const handle = event.target;
        const headers = handle.previousElementSibling;
        const start = event.clientY;
        const height = headers.offsetHeight;
        event.preventDefault();
        handle.setPointerCapture(event.pointerId);
        function resize(move) {
            const available = headers.offsetHeight + handle.nextElementSibling.offsetHeight;
            const next = Math.max(44, Math.min(available - 80, height + move.clientY - start));
            root.style.setProperty('--request-headers-height', next + 'px');
        }
        handle.addEventListener('pointermove', resize);
        handle.addEventListener('lostpointercapture', () => handle.removeEventListener('pointermove', resize),
            {once: true});
    });
    root.addEventListener('dblclick', event => {
        if (event.target.matches(selector)) root.style.removeProperty('--request-headers-height');
    });
}

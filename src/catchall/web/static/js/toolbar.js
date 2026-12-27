export function installTools(nav) {
    const trigger = document.createElement('button');
    trigger.id = 'desk-tools';
    trigger.textContent = 'Tools';
    trigger.setAttribute('aria-label', 'Tools');
    trigger.setAttribute('aria-haspopup', 'menu');
    trigger.setAttribute('aria-expanded', 'false');
    const menu = document.createElement('div');
    menu.id = 'desk-tools-menu';
    menu.popover = 'auto';
    menu.setAttribute('role', 'menu');
    menu.setAttribute('aria-labelledby', trigger.id);
    trigger.setAttribute('aria-controls', menu.id);
    trigger.popoverTargetElement = menu;
    nav.insertBefore(trigger, nav.querySelector('.connection-indicator'));
    document.body.append(menu);

    function position() {
        const rect = trigger.getBoundingClientRect();
        menu.style.left = Math.max(6, Math.min(rect.left, innerWidth - menu.offsetWidth - 6)) + 'px';
        menu.style.top = Math.max(6, Math.min(rect.bottom + 3, innerHeight - menu.offsetHeight - 6)) + 'px';
    }
    menu.addEventListener('toggle', () => {
        const open = menu.matches(':popover-open');
        trigger.setAttribute('aria-expanded', String(open));
        if (open) {
            position();
            menu.firstElementChild.focus({preventScroll: true});
            window.addEventListener('resize', position);
            nav.addEventListener('scroll', position);
        } else {
            window.removeEventListener('resize', position);
            nav.removeEventListener('scroll', position);
        }
    });
    trigger.addEventListener('keydown', event => {
        if (event.key === 'ArrowDown') {
            event.preventDefault();
            menu.showPopover();
        }
        event.stopPropagation();
    });
    menu.addEventListener('keydown', event => {
        event.stopPropagation();
        const items = [...menu.children];
        const index = items.indexOf(document.activeElement);
        switch (event.key) {
            case 'ArrowDown': items[(index + 1) % items.length].focus(); break;
            case 'ArrowUp': items[(index + items.length - 1) % items.length].focus(); break;
            case 'Home': items[0].focus(); break;
            case 'End': items.at(-1).focus(); break;
            case 'Tab':
            case 'Escape':
                menu.hidePopover();
                trigger.focus();
                if (event.key === 'Tab') return;
                break;
            default: return;
        }
        event.preventDefault();
    });
    return function addTool(name, open, panel, divider = false) {
        const item = document.createElement('button');
        item.type = 'button';
        item.tabIndex = -1;
        item.setAttribute('role', 'menuitem');
        item.setAttribute('aria-label', name);
        item.setAttribute('aria-haspopup', 'dialog');
        if (panel) item.setAttribute('aria-controls', panel.id);
        if (divider) item.className = 'tools-divider';
        item.textContent = name + '…';
        item.onclick = () => {
            menu.hidePopover();
            trigger.focus({preventScroll: true});
            open();
        };
        menu.append(item);
    };
}

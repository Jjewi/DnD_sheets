// Plain text is kept verbatim. Only our versioned race tokens become links.
const token = /\[\[race:(\d{1,10})@(\d{1,10})\|([^\]\n]{1,120})\]\]/g;
const api = '/library/races';
const menu = document.createElement('div');
menu.id = 'suggestions';
menu.hidden = true;
document.body.append(menu);
let timer, generation = 0, selected = 0, active;

function closeMenu() {
    generation++;
    clearTimeout(timer);
    menu.hidden = true;
    active = null;
}

function highlight(index) {
    selected = (index + menu.children.length) % menu.children.length;
    Array.from(menu.children).forEach((item, i) => item.classList.toggle('selected', i === selected));
    menu.children[selected].scrollIntoView({block:'nearest'});
}

export function linkEditor(input) {
    input.addEventListener('input', () => {
        closeMenu();
        const end = input.selectionStart;
        const match = input.value.slice(0, end).match(/(?:^|\s)(\/(?:(?:раса|race):)?([\p{L}\p{M}\d'’ -]{2,120}))$/iu);
        const query = match?.[2].trim();
        if (!query || query.length < 2) return;
        const request = generation;
        const start = end - match[1].length;
        timer = setTimeout(async () => {
            let rows;
            try {
                rows = await apiRequest(api + '?limit=5&q=' + encodeURIComponent(query));
            } catch {
                // A failed suggestion should never block writing or saving plain text.
                return;
            }
            if (!rows.length || generation !== request || input.selectionStart !== end) return;
            menu.replaceChildren();
            for (const race of rows) {
                const b = document.createElement('button');
                b.type = 'button';
                b.textContent = race.name + ' · ' + race.source;
                b.onmousedown = e => e.preventDefault();
                b.onclick = () => {
                    const label = race.name.replaceAll(']', '］').replace(/[\r\n]/g, ' ');
                    const replacement = '[[race:' + race.id + '@' + race.version + '|' + label + ']]';
                    if (input.value.length + replacement.length - (end - start) <= input.maxLength) {
                        input.setRangeText(replacement, start, end, 'end');
                    }
                    closeMenu();
                };
                menu.append(b);
            }
            active = input;
            menu.hidden = false;
            const rect = input.getBoundingClientRect();
            menu.style.left = Math.max(0,Math.min(rect.left, innerWidth - menu.offsetWidth)) + 'px';
            menu.style.top = (rect.top > menu.offsetHeight + 8
                ? rect.top - menu.offsetHeight - 4 : Math.min(innerHeight - menu.offsetHeight,rect.bottom)) + 'px';
            highlight(0);
        }, 200);
    });
    input.addEventListener('blur', closeMenu);
    input.addEventListener('click', closeMenu);
    input.addEventListener('keydown', e => {
        if (active !== input || e.isComposing) return;
        if (e.key === 'Enter') menu.children[selected].click();
        else if (e.key === 'ArrowDown') highlight(selected + 1);
        else if (e.key === 'ArrowUp') highlight(selected - 1);
        else if (e.key === 'Escape') closeMenu();
        else {
            if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) closeMenu();
            return;
        }
        e.preventDefault();
    });
}

const preview = document.createElement('div');
preview.id = 'preview';
preview.hidden = true;
document.body.append(preview);
const previews = new Map();
let hovered, delay;
function hidePreview() {
    clearTimeout(delay);
    hovered = null;
    preview.hidden = true;
}

function attachPreview(link, id, version) {
    link.onmouseenter = link.onfocus = () => {
        hidePreview();
        hovered = link;
        delay = setTimeout(async () => {
            const path = api + '/' + id + '?version=' + version;
            if (!previews.has(path)) {
                previews.set(path, apiRequest(path).then(({article: a}) => {
                    const text = a.appearance || a.traits || a.behavior || '';
                    return a.name + ' · ' + a.source + '\n' + text.replace(token, '$3').slice(0, 240);
                }).catch(() => {
                    previews.delete(path);
                    return 'Статья недоступна';
                }));
            }
            const text = await previews.get(path);
            if (hovered !== link || !link.isConnected) return;
            preview.textContent = text;
            preview.hidden = false;
            const rect = link.getBoundingClientRect();
            preview.style.left = Math.max(0, Math.min(rect.left, innerWidth - preview.offsetWidth)) + 'px';
            preview.style.top = (rect.top > preview.offsetHeight + 6
                ? rect.top - preview.offsetHeight - 6 : rect.bottom + 6) + 'px';
        }, 250);
    };
    link.onmouseleave = link.onblur = hidePreview;
}
(document.getElementById('workspace') || window).addEventListener('scroll', () => {
    closeMenu();
    hidePreview();
});

export function prose(value) {
    const p = document.createElement('p');
    p.className = 'prose';
    let cursor = 0;
    for (const match of value.matchAll(token)) {
        const [, id, version, label] = match;
        const link = document.createElement('a');
        link.textContent = label;
        link.href = '/static/races.html?id=' + id + '&version=' + version;
        link.target = '_blank';
        link.rel = 'noopener';
        attachPreview(link, id, version);
        p.append(value.slice(cursor, match.index), link);
        cursor = match.index + match[0].length;
    }
    p.append(value.slice(cursor));
    return p;
}

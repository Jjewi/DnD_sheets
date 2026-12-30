import {linkEditor, prose} from './race-links.js';
const $ = id => document.getElementById(id);
const api = '/library/races';
const params = new URLSearchParams(location.search);
const picking = params.has('pick') && window.parent !== window;
const sections = {
    appearance: 'Внешний вид', behavior: 'Особенности поведения',
    factions: 'Фракции', religion: 'Религия', names: 'Имена',
};
const stats = {
    strength: 'Сила', dexterity: 'Ловкость', constitution: 'Телосложение',
    intelligence: 'Интеллект', wisdom: 'Мудрость', charisma: 'Харизма',
};
const movements = {walk:'Ходьба', swim:'Плавание', climb:'Лазание', fly:'Полёт'};
const sizes = ['Крошечный', 'Маленький', 'Средний', 'Большой', 'Огромный', 'Громадный'];
let current, editing, searchTimer, listRequest = 0, articleRequest = 0;
const form = $('editor');
const reader = $('reader');

function node(tag, text = '', className = '') {
    const n = document.createElement(tag);
    n.className = className;
    n.textContent = text;
    return n;
}
function button(label, action, style) {
    const b = node('button', label, style);
    b.type = 'button';
    b.onclick = action;
    return b;
}
function notice(message = '') {
    $('notice').textContent = message;
    $('workspace').scrollTop = 0;
}
function report(error) { notice(error.message); }

async function search(offset = 0) {
    const request = ++listRequest;
    const query = encodeURIComponent($('query').value.trim());
    $('more').hidden = true;
    try {
        const rows = await apiRequest(api + '?limit=26&offset=' + offset + '&q=' + query);
        if (request !== listRequest) return;
        const list = $('results');
        if (!offset) list.replaceChildren();
        if (!rows.length && !offset) list.append(node('p', query ? 'Совпадений нет' : 'Здесь появятся ваши расы.'));
        for (const race of rows.slice(0, 25)) {
            const item = button(race.name, () => openArticle(race.id));
            item.dataset.id = race.id;
            item.setAttribute('aria-current', current?.id === race.id);
            item.append(node('small', race.source + ' · версия ' + race.version));
            list.append(item);
        }
        $('more').hidden = rows.length <= 25;
        $('more').onclick = () => search(offset + 25);
    } catch (error) {
        if (request === listRequest) report(error);
    }
}
$('query').oninput = () => {
    listRequest++;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => search(), 200);
};

async function openArticle(id, version) {
    const request = ++articleRequest;
    try {
        const response = await apiRequest(api + '/' + id + (version ? '?version=' + version : ''));
        if (request === articleRequest) show(response);
    } catch (error) {
        if (request === articleRequest) report(error);
    }
}

function traits(container, entry, inherited) {
    const m = inherited || entry.mechanics;
    const tags = [];
    if (m.size) tags.push(m.size);
    for (const [key,label] of Object.entries(movements)) {
        const value = m[key];
        if (value != null) tags.push(label + (typeof value === 'string' ? ' = ' + movements[value] : ' ' + value + ' фт.'));
    }
    for (const [key, bonus] of Object.entries(m.bonuses)) {
        tags.push(stats[key] + (bonus >= 0 ? ' +' : ' ') + bonus);
    }
    tags.push(...m.languages);
    if (entry.traits || tags.length) {
        container.append(node('h3', inherited ? 'Черты с учётом расы' : 'Черты'));
        for (const tag of tags) container.append(node('span', tag, 'tag'));
        if (entry.traits) container.append(prose(entry.traits));
    }
}

function use(entry, sub = null) {
    const selection = {
        id: entry.id, version: entry.version, subrace: sub?.id ?? null,
    };
    parent.postMessage({type:'race-selected', selection}, location.origin);
}

function picture(container, data) {
    if (!data) return;
    const image = node('img');
    image.alt = '';
    image.src = data;
    container.append(image);
}

function show(entry) {
    current = entry;
    notice();
    form.hidden = true;
    reader.hidden = false;
    $('catalog').inert = false;
    reader.replaceChildren();
    for (const b of $('results').children) b.setAttribute('aria-current', Number(b.dataset.id) === entry?.id);
    if (!entry) return;
    if (!picking) {
        const url = new URL(location.href);
        url.searchParams.set('id', entry.id);
        url.searchParams.set('version', entry.version);
        history.replaceState(null, '', url);
    }
    const a = entry.article;
    const actions = node('div', '', 'actions');
    actions.append(node('h2', a.name), button('Редактировать', () => edit(entry)));
    if (picking) actions.append(button('Выбрать расу', () => use(entry), 'primary'));
    reader.append(actions, node('p', '5e 2014 · ' + a.source + ' · версия ' + entry.version));
    picture(reader, a.image);
    for (const [key, title] of Object.entries(sections)) {
        if (a[key]) reader.append(node('h3', title), prose(a[key]));
    }
    traits(reader, a);
    if (a.subraces.length) reader.append(node('h3', 'Подвиды'));
    for (const sub of a.subraces) {
        const block = node('details');
        block.open = params.get('sub') === sub.id;
        block.append(node('summary', sub.name + ' · 5e 2014 · ' + sub.source));
        picture(block, sub.image);
        if (sub.description) block.append(prose(sub.description));
        traits(block, {...sub, traits:sub.traits || a.traits}, entry.inherited[sub.id]);
        if (picking) block.append(button('Выбрать подвид', () => use(entry, sub), 'primary'));
        reader.append(block);
    }
    if (entry.version > 1) reader.append(button('← Версия ' + (entry.version - 1),
        () => openArticle(entry.id, entry.version - 1)));
    reader.append(button('Последняя версия', () => openArticle(entry.id)));
}

function field(parent, label, value, kind = 'text') {
    const wrapper = node('label', label);
    const input = node(['textarea', 'select'].includes(kind) ? kind : 'input');
    if (kind === 'select') {
        for (const size of ['', ...sizes]) input.add(new Option(size || '—', size));
    } else if (kind !== 'textarea') {
        input.type = kind;
    }
    input.value = value ?? '';
    if (kind === 'textarea') linkEditor(input);
    input.maxLength = kind === 'textarea' ? 20000 : 120;
    wrapper.append(input);
    parent.append(wrapper);
    return input;
}

function portrait(box, data) {
    const imageRow = node('div', '', 'portrait');
    const file = field(box, 'Иллюстрация', '', 'file');
    file.accept = 'image/jpeg,image/png,image/webp';
    box.append(imageRow);
    function preview(value) {
        data = value;
        imageRow.replaceChildren();
        picture(imageRow, data);
        if (data) imageRow.append(button('Убрать изображение', () => {
            file.value = '';
            preview('');
        }));
    }
    preview(data);
    file.onchange = async () => {
        if (!file.files.length) return;
        file.disabled = true;
        try {
            const source = file.files[0];
            if (source.size > 10000000 || !file.accept.split(',').includes(source.type)) throw Error();
            const bitmap = await createImageBitmap(source);
            const scale = Math.min(1, 960 / Math.max(bitmap.width, bitmap.height));
            const canvas = node('canvas');
            canvas.width = Math.max(1, Math.round(bitmap.width * scale));
            canvas.height = Math.max(1, Math.round(bitmap.height * scale));
            const ctx = canvas.getContext('2d');
            ctx.fillStyle = '#fff';
            ctx.fillRect(0,0,canvas.width,canvas.height);
            ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
            bitmap.close();
            const compressed = canvas.toDataURL('image/jpeg', 0.8);
            if (compressed.length > 700000) throw Error();
            preview(compressed);
        } catch {
            file.value = '';
            notice('Не удалось обработать изображение. Выберите JPEG, PNG или WebP до 10 МБ меньшего размера.');
        } finally {
            file.disabled = false;
        }
    };
    return () => {
        if (file.disabled) throw Error('Дождитесь загрузки изображения.');
        return data;
    };
}

function languageList(input) {
    return [...new Set(input.value.split(',').map(s => s.trim()).filter(Boolean))];
}

function fields(box, entry, sub) {
    const row = node('div', '', 'row');
    box.append(row);
    const name = field(row, sub ? 'Название подвида' : 'Название расы', entry.name);
    name.required = true;
    name.pattern = '.*\\S.*';
    const source = field(row, 'Источник', entry.source || 'Homebrew');
    const image = portrait(box, entry.image);
    const text = {};
    for (const [key, title] of Object.entries(sub ? {description:'Отличия от расы'} : sections)) {
        text[key] = field(box, title, entry[key], 'textarea');
    }
    box.append(node('h3', 'Черты'));
    text.traits = field(box, 'Описание черт', entry.traits, 'textarea');
    text.traits.dataset.traits = '';
    const m = entry.mechanics || {};
    const speeds = node('div', '', 'row');
    box.append(speeds);
    const size = field(speeds, 'Размер', m.size, 'select');
    const speedInputs = {};
    for (const [key, label] of Object.entries(movements)) {
        const column = node('div', '', 'speed-input');
        speeds.append(column);
        const speed = field(column, label + ', фт.', typeof m[key] === 'number' ? m[key] : '', 'number');
        speed.placeholder = sub ? 'От расы' : '—';
        speed.min = 0;
        speed.max = 10000;
        const ref = node('select');
        ref.setAttribute('aria-label', label + ' — зависимость');
        ref.add(new Option('Число', ''));
        for (const [other, title] of Object.entries(movements)) {
            if (other !== key) ref.add(new Option('= ' + title, other));
        }
        ref.value = typeof m[key] === 'string' ? m[key] : '';
        ref.onchange = () => { speed.disabled = !!ref.value; };
        ref.onchange();
        column.append(ref);
        speedInputs[key] = () => ref.value || (speed.value ? speed.valueAsNumber : null);
    }
    box.append(node('p', 'Бонусы к характеристикам'));
    const grid = node('div', '', 'bonuses');
    box.append(grid);
    const bonuses = {};
    for (const [key, title] of Object.entries(stats)) {
        const input = field(grid, title, m.bonuses?.[key], 'number');
        input.min = -100;
        input.max = 100;
        bonuses[key] = input;
    }
    const languages = field(box, sub ? 'Добавить языки через запятую' : 'Языки через запятую', m.languages?.join(', '));
    languages.maxLength = 10000;
    const remove = sub && field(box, 'Исключить языки через запятую', entry.remove_languages?.join(', '));
    if (remove) remove.maxLength = 10000;
    return () => {
        const mechanics = {languages:languageList(languages), bonuses:{}};
        if (size.value) mechanics.size = size.value;
        for (const [key, read] of Object.entries(speedInputs)) {
            const value = read();
            if (value != null) mechanics[key] = value;
        }
        for (const [key, input] of Object.entries(bonuses)) {
            if (input.value) mechanics.bonuses[key] = input.valueAsNumber;
        }
        const data = {name:name.value, source:source.value.trim() || 'Homebrew', mechanics, image:image()};
        for (const [key, input] of Object.entries(text)) data[key] = input.value;
        if (sub) Object.assign(data, {id:entry.id, remove_languages:languageList(remove)});
        return data;
    };
}

function edit(previous) {
    articleRequest++;
    notice();
    reader.hidden = true;
    form.hidden = false;
    $('catalog').inert = true;
    $('editor-title').textContent = previous ? 'Правка расы' : 'Новая раса';
    $('base').replaceChildren();
    $('children').replaceChildren();
    const base = fields($('base'), previous?.article || {}, false);
    const children = new Map();
    function addChild(child) {
        const box = node('div', '', 'variant');
        $('children').append(box);
        children.set(box, fields(box, child, true));
        box.append(button('Убрать подвид', () => {
            children.delete(box);
            box.remove();
        }));
        return box;
    }
    for (const child of previous?.article.subraces || []) addChild(child);
    const textOfParent = () => $('base').querySelector('textarea[data-traits]').value;
    $('add-child').onclick = () => {
        if (children.size >= 24) return notice('В одной статье можно сохранить до 24 подвидов.');
        addChild({traits: textOfParent()}).querySelector('input').focus();
    };
    editing = {previous, read: () => ({...base(), subraces:[...children.values()].map(read => read())})};
    $('base').querySelector('input').focus();
}

$('new').onclick = () => edit(null);
$('cancel').onclick = () => show(current);
form.onsubmit = async event => {
    event.preventDefault();
    if ($('save').disabled) return;
    const previous = editing.previous;
    $('save').disabled = true;
    form.inert = true;
    try {
        const path = previous ? api + '/' + previous.id + '?version=' + previous.version : api;
        const saved = await apiRequest(path, {method: previous ? 'PUT' : 'POST', body:JSON.stringify(editing.read())});
        show(saved);
        $('query').value = '';
        search();
    } catch (error) {
        report(error);
    } finally {
        form.inert = false;
        $('save').disabled = false;
    }
};

if (picking) {
    $('back').textContent = '← Вернуться к листу';
    $('back').onclick = event => {
        event.preventDefault();
        parent.postMessage({type:'close-races'}, location.origin);
    };
}
search();
if (params.has('id')) openArticle(Number(params.get('id')), Number(params.get('version')));

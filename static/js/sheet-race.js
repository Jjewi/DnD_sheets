// The server previews and commits the same build. The browser never supplies library bonuses.
function setupCalculation(skills) {
    const $ = id => document.getElementById(id);
    const labels = {
        strength:'Сила', dexterity:'Ловкость', constitution:'Телосложение',
        intelligence:'Интеллект', wisdom:'Мудрость', charisma:'Харизма',
        walk:'Ходьба', swim:'Плавание', climb:'Лазание', fly:'Полёт', armour_class:'КД', initiative:'Инициатива',
    };
    const skillIds = {
        animal_care:'animal', magic:'arcana', discernment:'insight', bullying:'intimidation',
        analysis:'investigation', mindfulness:'perception', sleight_of_hand:'sleight-of-hand',
        reticence:'stealth',
    };
    const fieldFor = key => $(key.replace('_', '-'));
    const race = $('race');
    const picker = $('race-dialog');
    const frame = picker.querySelector('iframe');
    const dialog = $('effect-dialog');
    const op = $('effect-op');
    const ops = Object.fromEntries([...op.options].map(option => [option.value, option.text]));
    let build, receipt, timer, generation = 0, edits = {}, busy = false;
    let lastTraits = null;

    function report(message = '') {
        $(dialog.open ? 'effect-error' : 'build-error').textContent = message;
    }
    function describe(effect) {
        const operand = labels[effect.value] ?? effect.value;
        const source = effect.origin === 'homebrew' ? 'Homebrew · ' + effect.source : (effect.source ?? effect.name);
        const book = effect.article_source ? ' (' + effect.article_source + ')' : '';
        return source + book + ' · ' + ops[effect.op].toLowerCase() + ' ' + operand;
    }
    function render(data) {
        receipt = data.calculation;
        build = receipt.build;
        const lookup = new Map(receipt.effects.map(e => [e.key, e]));
        for (const [key, value] of Object.entries(receipt.values)) {
            const sources = value.applied.map(id => describe(lookup.get(id)));
            const hint = ['Основа ' + build.base[key], ...sources, 'Своё ' + value.own, 'Итог ' + value.effective].join('\n');
            for (const input of key === 'walk' ? [$('walk'), $('speed')] : [fieldFor(key)]) {
                if (input.valueAsNumber !== value.effective && !(input === document.activeElement && !input.value)) {
                    input.value = value.effective;
                }
                input.title = hint;
                input.readOnly = value.applied.some(id => lookup.get(id).op === 'OVERRIDE' && lookup.get(id).targets.includes(key));
                if (input.readOnly) input.title += '\nИзменить основу можно в «Расчёт и эффекты»';
            }
            const row = $('row-' + key);
            row.cells[1].firstChild.value = build.base[key];
            row.cells[2].firstChild.value = build.manual[key] ?? 0;
            row.cells[3].textContent = value.own;
            row.cells[4].textContent = value.effective;
            const cell = row.cells[5];
            cell.textContent = sources.length ? '' : '—';
            value.applied.forEach((id, i) => {
                const ref = lookup.get(id).reference;
                const line = document.createElement(ref ? 'a' : 'span');
                line.textContent = sources[i];
                if (ref) {
                    const params = new URLSearchParams({id:ref.article_id, version:ref.version});
                    if (ref.variant_id) params.set('sub',ref.variant_id);
                    line.href = '/static/races.html?' + params;
                    line.target = '_blank';
                    line.rel = 'noopener';
                    line.title = 'Открыть источник, версия ' + ref.version;
                }
                cell.append(line);
            });
        }
        for (const [key, modifier] of Object.entries(data.ability_modifiers)) $(key + '-mod').textContent = modifier;
        $('char-level').value = data.level;
        $('proficiency-bonus').value = data.proficiency_bonus;
        $('passive-wisdom').textContent = data.passive_wisdom;
        for (const [key, value] of Object.entries(data.skill_bonuses)) {
            $('skill-' + (skillIds[key] || key) + '-value').textContent = value;
        }
        const ancestry = receipt.ancestry;
        $('clear-race').hidden = !ancestry;
        $('pick-race').textContent = ancestry ? 'Раса · версия ' + build.race.version : 'Расы из библиотеки';
        $('race-summary').textContent = ancestry ? [ancestry.size, ...ancestry.languages].filter(Boolean).join(' · ') : '';
        if (ancestry && document.activeElement !== race) race.value = ancestry.name;
        const traits = ancestry?.traits || '';
        $('race-traits').hidden = !traits;
        if (lastTraits !== traits) {
            lastTraits = traits;
            $('traits-content').replaceChildren();
            if (traits) import('./race-links.js').then(({prose}) => {
                if (receipt.ancestry?.traits === traits) $('traits-content').replaceChildren(prose(traits));
            });
        }
        renderEffects();
        report();
    }

    async function preview(next, editsToApply = {}) {
        const number = ++generation;
        const data = await apiRequest('/characters/preview', {
            method:'POST', body:JSON.stringify({
                build:next, edits:editsToApply, experience:$('char-exp').valueAsNumber || 0,
                skills:skills(),
            }),
        });
        if (number !== generation) return;
        edits = {};
        render(data);
    }

    function schedule() {
        clearTimeout(timer);
        const ticket = ++generation;
        timer = setTimeout(() => {
            preview(build, edits).catch(error => {
                if (generation === ticket + 1) report(error.message);
            });
        }, 180);
    }
    // Apply unfinished numeric edits against the old sources before changing them.
    async function flush() {
        clearTimeout(timer);
        await preview(build, edits);
    }
    function lock(value) {
        busy = value;
        for (const element of [document.querySelector('.sheet-container'), document.querySelector('.calculation'),
            $('ancestry'), dialog]) element.inert = value;
        $('save-btn').disabled = value;
    }
    async function transition(update) {
        if (busy) return false;
        lock(true);
        try {
            if (Object.keys(edits).length) await flush();
            clearTimeout(timer);
            const next = structuredClone(build);
            update(next);
            await preview(next);
            return true;
        } catch (error) {
            if (receipt) renderEffects();
            report(error.message);
            return false;
        } finally {
            lock(false);
        }
    }

    for (const [key, title] of Object.entries(labels)) {
        const row = $('calculation-table').insertRow();
        row.id = 'row-' + key;
        row.insertCell().textContent = title;
        for (const part of ['base', 'manual']) {
            const input = document.createElement('input');
            input.type = 'number';
            input.id = part + '-' + key;
            input.setAttribute('aria-label', title + (part === 'base' ? ' — основа' : ' — поправка'));
            input.onchange = async () => {
                const value = input.valueAsNumber;
                const changed = Number.isInteger(value) && await transition(next => { next[part][key] = value; });
                if (!changed) input.value = build[part][key] ?? 0;
            };
            row.insertCell().append(input);
        }
        row.insertCell();
        row.insertCell();
        row.insertCell();
        const label = document.createElement('label');
        const target = document.createElement('input');
        target.type = 'checkbox';
        target.value = key;
        label.append(target, ' ' + title);
        $('effect-targets').append(label);
        $('effect-ref').add(new Option(title, key));
    }

    for (const field of [...Object.keys(labels), 'speed']) {
        const key = field === 'speed' ? 'walk' : field;
        fieldFor(field).onblur = event => {
            if (!event.target.value && receipt && !(key in edits)) event.target.value = receipt.values[key].effective;
        };
        fieldFor(field).oninput = event => {
            const value = event.target.valueAsNumber;
            if (Number.isNaN(value)) delete edits[key];
            else edits[key] = value;
            schedule();
        };
    }
    $('char-exp').oninput = schedule;

    function renderEffects() {
        const list = $('effect-list');
        list.replaceChildren();
        build.effects.forEach((effect, index) => {
            const row = document.createElement('div');
            row.className = 'effect-row';
            const check = document.createElement('input');
            check.type = 'checkbox';
            check.checked = effect.enabled;
            check.setAttribute('aria-label', effect.name);
            check.onchange = () => transition(next => { next.effects[index].enabled = check.checked; });
            const remove = document.createElement('button');
            remove.textContent = 'Удалить';
            remove.onclick = () => transition(next => next.effects.splice(index, 1));
            const names = effect.targets.map(key => labels[key]).join(', ');
            row.append(check, names + ' · ' + describe(effect), remove);
            list.append(row);
        });
    }
    op.onchange = () => {
        $('effect-ref').hidden = op.value !== 'EQUAL';
        $('effect-value').disabled = $('effect-value').hidden = op.value === 'EQUAL';
    };
    $('effect-form').onsubmit = async event => {
        event.preventDefault();
        const targets = [...$('effect-targets').querySelectorAll(':checked')].map(el => el.value);
        if (!targets.length) return report('Выберите хотя бы один параметр.');
        const effect = {
            targets, name:$('effect-name').value.trim(), op:op.value,
            value:op.value === 'EQUAL' ? $('effect-ref').value : $('effect-value').valueAsNumber,
        };
        if (await transition(next => next.effects.push(effect))) {
            $('effect-form').reset();
            op.onchange();
            $('effect-list').lastElementChild.scrollIntoView({block:'nearest'});
        }
    };
    $('show-effects').onclick = async () => {
        lock(true);
        try {
            await flush();
            $('effect-error').textContent = '';
            dialog.showModal();
            dialog.scrollTop = 0;
        } catch (error) {
            report(error.message);
        } finally {
            lock(false);
        }
    };
    $('close-effects').onclick = () => dialog.close();
    $('pick-race').onclick = () => {
        const url = new URL('/static/races.html?pick=1', location.origin);
        if (build.race) {
            url.searchParams.set('id', build.race.id);
            url.searchParams.set('version', build.race.version);
            url.searchParams.set('sub', build.race.subrace ?? '');
        }
        frame.src = url;
        picker.showModal();
    };
    picker.onclose = () => {
        if (!picker.open) frame.removeAttribute('src');
    };
    window.addEventListener('message', event => {
        if (event.origin !== location.origin || event.source !== frame.contentWindow || !picker.open) return;
        if (event.data?.type === 'race-selected') {
            transition(next => { next.race = event.data.selection; });
        } else if (event.data?.type !== 'close-races') return;
        picker.close();
    });
    async function detach(name) {
        const old = receipt?.ancestry?.name;
        const changed = await transition(next => { next.race = null; });
        race.value = changed ? name : old;
    }
    $('clear-race').onclick = () => detach('');
    race.addEventListener('change', () => {
        if (build.race && race.value !== receipt.ancestry.name) detach(race.value);
    });

    lock(true);
    return {
        load(data) {
            $('build-warning').textContent = data?.calculation_warning || '';
            $('pick-race').disabled = false;
            if (data?.calculation) render(data);
            else {
                const base = {};
                for (const key of Object.keys(labels)) {
                    const column = key === 'walk' ? 'speed' : key;
                    base[key] = data?.[column] ?? data?.[key + '_score'] ?? fieldFor(key).valueAsNumber;
                    fieldFor(key).value = base[key];
                }
                build = {base, effects:[], manual:{}, race:null};
                schedule();
            }
            lock(false);
        },
        async prepareSave() {
            if (busy) throw Error('Дождитесь окончания пересчёта.');
            lock(true);
            await flush();
            return build;
        },
        unlock() { lock(false); },
    };
}

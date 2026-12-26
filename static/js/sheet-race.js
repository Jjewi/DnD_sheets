// The sheet keeps final values for old readers. Track only what this selection
// actually applied so replacing it never subtracts someone else's contribution.
function setupRacePicker(onChanged) {
    const byId = id => document.getElementById(id);
    const abilities = ['strength', 'dexterity', 'constitution', 'intelligence', 'wisdom', 'charisma'];
    const race = byId('race');
    const speed = byId('speed');
    const dialog = byId('race-dialog');
    const pick = byId('pick-race');
    const frame = dialog.querySelector('iframe');
    const summary = byId('race-summary');
    const clear = byId('clear-race');
    let linked = null;
    function describe() {
        clear.hidden = !linked;
        pick.textContent = linked ? 'Раса · версия ' + linked.version : 'Расы из библиотеки';
        const m = linked?.mechanics;
        const info = [m?.size, m?.swim != null ? 'Плавание ' + m.swim + ' фт.' : '',
            ...(Array.isArray(m?.languages) ? m.languages : [])];
        summary.textContent = info.filter(Boolean).join(' · ');
    }
    function change(next) {
        const old = linked;
        linked = next;
        const adjustments = {};
        for (const key of abilities) {
            const field = byId(key);
            const applied = old?.applied?.[key];
            // Retain a manually entered final value, even across a save/reload.
            const manual = applied && (applied.manual || field.valueAsNumber !== applied.total);
            const base = applied?.base ?? (Number.isNaN(field.valueAsNumber) ? 10 : field.valueAsNumber);
            const bonus = next?.mechanics.bonuses[key] ?? 0;
            if (!manual && (applied || bonus)) field.value = base + bonus;
            adjustments[key] = {base, total:field.valueAsNumber, manual:Boolean(manual)};
        }
        const original = old?.baseSpeed ?? speed.valueAsNumber;
        const manualSpeed = old?.manualSpeed || (old && old.totalSpeed !== speed.valueAsNumber);
        if (!manualSpeed) speed.value = next?.mechanics.walk ?? original;
        if (linked) {
            linked.applied = adjustments;
            linked.baseSpeed = original;
            linked.manualSpeed = Boolean(manualSpeed);
            linked.totalSpeed = speed.valueAsNumber;
            race.value = linked.name;
        }
        describe();
        onChanged(linked);
    }
    pick.onclick = () => {
        const url = new URL('/static/races.html?pick=1', location.origin);
        if (linked) {
            url.searchParams.set('id', linked.id);
            url.searchParams.set('version', linked.version);
            url.searchParams.set('sub', linked.subrace ?? '');
        }
        frame.src = url;
        dialog.showModal();
    };
    dialog.onclose = () => {
        if (!dialog.open) frame.removeAttribute('src');
    };
    window.addEventListener('message', event => {
        if (event.origin !== location.origin || event.source !== frame.contentWindow || !dialog.open) return;
        if (event.data?.type === 'race-selected') change(event.data.selection);
        else if (event.data?.type !== 'close-races') return;
        dialog.close();
    });
    race.addEventListener('input', () => {
        if (linked) change(null);
    });
    clear.onclick = () => {
        race.value = '';
        change(null);
    };
    return saved => {
        linked = saved && Number.isInteger(saved.id) && Number.isInteger(saved.version) ? saved : null;
        pick.disabled = false;
        describe();
    };
}

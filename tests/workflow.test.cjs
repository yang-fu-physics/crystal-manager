// From the repository root, run with node --test tests/workflow.test.cjs (requires jsdom).
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { JSDOM } = require('jsdom');

async function openEditor(t) {
    const dom = new JSDOM(fs.readFileSync('templates/index.html', 'utf8'), {
        url: 'https://example.test/', runScripts: 'outside-only', pretendToBeVisual: true,
    });
    const w = dom.window;
    t.after(() => w.close());
    await new Promise(resolve => w.addEventListener('load', resolve));
    w.updateChatContext = () => {};
    w.updateChatLanguage = () => {};
    w.matchMedia = () => ({matches: false, addEventListener() {}});
    for (const file of ['markdown-it.umd.min', 'markdown-it-dollarmath.umd.min', 'katex.min']) {
        w.eval(fs.readFileSync('static/js/vendor/' + file + '.js', 'utf8'));
    }
    w.eval(['app', 'markdown', 'journal'].map(file => fs.readFileSync('static/js/' + file + '.js', 'utf8')).join('\n') +
        '\nwindow.editor = {journal, updateI18n, openExportSelection, setExportSelectionChecked, bindClassification, copySample, loadSampleList, selectSample, uploadFiles, saveSample, moveEdx, field: sampleIdInput, notes: notesFieldInput};');
    return w;
}

test('out-of-order selection, attachment refresh and draft version', async t => {
    const w = await openEditor(t);
    const editor = w.editor;
    let release;
    const writes = [];
    const sample = {id: 'B', notes: 'original', has_xrd: 0};
    w.fetch = async (url, options = {}) => {
        if (options.method) writes.push({url, ...options});
        if (options.method === 'POST' && url.endsWith('/xrd')) sample.has_xrd = 1;
        const id = url.split('/').pop();
        const response = {ok: true, headers: {get: () => '"v' + sample.has_xrd + '"'},
            json: async () => url.includes('?') ? [] : {...sample, id}};
        if (id === 'A') return new Promise(resolve => { release = () => resolve(response); });
        return response;
    };
    const first = editor.selectSample('A', false);
    await editor.selectSample('B', false);
    release();
    await first;
    assert.equal(editor.field.value, 'B');
    editor.notes.value = 'unsaved draft';
    await editor.uploadFiles([new w.File(['123'], 'test.dat')], 'datafiles');
    await editor.uploadFiles([new w.File(['123'], 'test.png')], 'xrd');
    assert.equal(editor.notes.value, 'unsaved draft');
    assert.deepEqual(writes.map(r => r.url), ['/api/samples/B/datafiles', '/api/samples/B/xrd']);
    await editor.saveSample();
    assert.equal(writes[2].headers['If-Match'], '"v1"');
    assert.equal(JSON.parse(writes[2].body).notes, 'unsaved draft');
});


test('version survives a compressed response and absent headers never send null', async t => {
    const w = await openEditor(t);
    for (const [version, tag, expected] of [['"v1"', 'W/"v1"', '"v1"'], ['"v1"', null, '"v1"'], [null, null, undefined]]) {
        let headers;
        w.fetch = async (url, options = {}) => {
            if (options.method === 'PUT') headers = options.headers;
            return {ok: true, headers: {get: name => name === 'ETag' ? tag : version},
                json: async () => url.includes('?') ? [] : {id: 'A'}};
        };
        await w.editor.selectSample('A', false);
        await w.editor.saveSample();
        assert.equal(headers['If-Match'], expected);
    }
});

for (const delay of [false, true]) {
    test('parallel uploads preserve flags and draft, delayed XRD response: ' + delay, async t => {
        const w = await openEditor(t);
        const sample = {id: 'A', has_edx: 0, has_xrd: 0};
        let saved, release;
        w.fetch = async (url, options = {}) => {
            if (options.method === 'POST') sample['has_' + url.split('/').pop()] = 1;
            if (delay && url.endsWith('/xrd')) await new Promise(resolve => { release = resolve; });
            if (options.method === 'PUT') saved = options;
            const version = '"' + sample.has_edx + sample.has_xrd + '"';
            return {ok: true, headers: {get: () => version}, json: async () => url.includes('?') ? [] : {...sample}};
        };
        await w.editor.selectSample('A', false);
        w.editor.notes.value = 'draft';
        const uploads = ['edx', 'xrd'].map(type => w.editor.uploadFiles([new w.File(['a'], 'a.png')], type));
        if (delay) {
            await uploads[0];
            release();
        }
        await Promise.all(uploads);
        await w.editor.saveSample();
        assert.equal(saved.headers['If-Match'], '"11"');
        const data = JSON.parse(saved.body);
        assert.deepEqual([data.has_xrd, data.has_edx, data.notes], [1, 1, 'draft']);
    });
}

test('EDX reorder cannot advance a stale draft or update a different sample', async t => {
    const w = await openEditor(t);
    const photos = [1, 2].map(id => ({id, filename: id + '.png', filepath: '/uploads/' + id + '.png'}));
    let notes = 'initial', saved, release;
    const reads = [];
    w.fetch = async (url, options = {}) => {
        if (options.method === 'PUT') saved = options;
        if (options.method === 'POST' && url.endsWith('/reorder') && notes === 'waiting') {
            await new Promise(resolve => { release = resolve; });
        }
        const id = url.split('/').pop();
        if (!options.method && !url.includes('?')) reads.push(id);
        return {ok: true, headers: {get: () => notes},
            json: async () => url.includes('?') ? [] : {id, notes, edx_images: id === 'A' ? photos : []}};
    };
    const editor = w.editor;
    await editor.selectSample('A', false);
    editor.notes.value = 'my draft';
    notes = 'changed elsewhere';
    await editor.moveEdx(1, 'down');
    await editor.uploadFiles([new w.File(['a'], 'a.dat')], 'datafiles');
    assert.equal(editor.notes.value, 'my draft');
    await editor.saveSample();
    assert.equal(saved.headers['If-Match'], 'initial');
    notes = 'waiting';
    const pending = editor.moveEdx(1, 'down');
    await editor.selectSample('B', false);
    release();
    await pending;
    assert.equal(editor.field.value, 'B');
    assert.equal(reads.filter(id => id === 'B').length, 1);
    assert.equal(w.document.querySelectorAll('.edx-card').length, 0);
});


test('classification chips, tag substring, copy and filter isolation', async t => {
    const w = await openEditor(t);
    const doc = w.document;
    const el = id => doc.getElementById(id);
    const sample = {id: 'B', family: 'NiBiTe', dopants: ['Co'], tags: ['待复现']};
    const rows = [sample, {id: 'A', family: '', dopants: null, tags: []}];
    const writes = [];
    w.fetch = async (url, options = {}) => {
        if (options.body) writes.push(JSON.parse(options.body));
        return {ok: true, headers: {get: () => '"v1"'}, json: async () => url.includes('?') ? rows : sample};
    };
    w.editor.bindClassification();
    await w.editor.loadSampleList();
    assert.equal(doc.querySelectorAll('.family-mark').length, 1);
    assert.equal(doc.querySelectorAll('.dopant-mark').length, 1);
    await w.editor.selectSample('B');
    w.editor.copySample();
    assert.equal(doc.querySelectorAll('.chip').length, 1);
    assert.equal(el('family').value, 'NiBiTe');
    el('tags').value = '复现';
    el('tags').dispatchEvent(new w.Event('input'));
    assert.equal(el('classificationMenu').textContent, '待复现');
    el('classificationMenu').firstChild.click();
    doc.querySelector('.element-chip button').click();
    assert.equal(el('dopants').placeholder, '未分类');
    el('undoped').click();
    el('sampleId').value = 'C';
    await w.editor.saveSample();
    assert.deepEqual(writes[0].dopants, []);
    assert.deepEqual(writes[0].tags, ['待复现']);
    assert.deepEqual(sample.dopants, ['Co']);
    el('byFamily').click();
    el('classificationMenu').querySelector('[title="NiBiTe"]').click();
    await w.editor.loadSampleList();
    assert.equal(doc.querySelectorAll('.sample-item').length, 1);
});


test('export selects current filter initially and keeps checks across filters', async t => {
    const w = await openEditor(t);
    const rows = [['Co'], ['Fe'], ['Co', 'Fe'], null].map((dopants, i) => ({
        id: 'A' + i, family: 'NiBiTe', dopants, tags: [],
    }));
    w.fetch = async () => ({ok: true, json: async () => rows});
    const el = id => w.document.getElementById(id);
    w.editor.bindClassification();
    await w.editor.loadSampleList();
    el('byDopant').click();
    el('classificationMenu').querySelector('[title="Co"]').click();
    await w.editor.openExportSelection('pptx');
    const checked = () => Array.from(el('exportSelectionList').querySelectorAll('input:checked'), c => c.value);
    assert.deepEqual(checked(), ['A0', 'A2']);
    el('exportDopant').value = 'Fe';
    el('exportDopant').dispatchEvent(new w.Event('change'));
    w.editor.setExportSelectionChecked(true);
    assert.deepEqual(checked(), ['A0', 'A1', 'A2']);
    assert.match(el('exportSelectionCount').textContent, /另有 1 个在筛选外/);
    assert.match(el('exportSelectionConfirmBtn').textContent, /PPTX \(3\)/);
    w.editor.setExportSelectionChecked(false);
    assert.deepEqual(checked(), []);
    assert.equal(el('exportSelectionConfirmBtn').disabled, true);
});


for (const missing of ['family', 'dopant']) {
    test(`export starts empty when the filtered ${missing} disappears`, async t => {
        const w = await openEditor(t);
        const el = id => w.document.getElementById(id);
        let rows = [
            {id: 'A', family: 'NiBiTe', dopants: ['Co']},
            {id: 'B', family: 'FeSe', dopants: ['Co']},
            {id: 'C', family: 'NiBiTe', dopants: ['Fe']},
        ];
        w.fetch = async () => ({ok: true, json: async () => rows});
        w.editor.bindClassification();
        await w.editor.loadSampleList();
        el('byFamily').click();
        el('classificationMenu').querySelector('[title="NiBiTe"]').click();
        await w.editor.loadSampleList();
        el('byDopant').click();
        el('classificationMenu').querySelector('[title="Co"]').click();
        await w.editor.loadSampleList();
        rows = rows.filter(s => missing === 'family' ? s.family !== 'NiBiTe' : s.id !== 'A');
        // A concurrent list refresh can reset the sidebar while export is still loading.
        let finish;
        w.fetch = async url => ({
            ok: true, json: () => url === '/api/samples' ? new Promise(resolve => { finish = resolve; }) : rows,
        });
        const opening = w.editor.openExportSelection(missing === 'family' ? 'csv' : 'pptx');
        await w.editor.loadSampleList();
        finish(rows);
        await opening;
        assert.equal(el('exportFamily').value, 'NiBiTe');
        assert.equal(el('exportDopant').value, 'Co');
        assert.equal(el('exportDopant').selectedOptions[0].textContent, 'Co (0)');
        assert.equal(el('exportSelectionList').querySelectorAll('input:checked').length, 0);
        assert.equal(el('exportSelectionConfirmBtn').disabled, true);
        assert.equal(el('exportSelectionSelectAllBtn').disabled, true);
        assert.equal(w.document.querySelector('.export-selection-empty').hidden, false);

        el('exportFamily').value = 'FeSe';
        el('exportFamily').dispatchEvent(new w.Event('change'));
        assert.equal(el('exportSelectionConfirmBtn').disabled, true);
        w.editor.setExportSelectionChecked(true);
        assert.deepEqual([...el('exportSelectionList').querySelectorAll('input:checked')].map(c => c.value), ['B']);
        assert.equal(el('exportSelectionConfirmBtn').disabled, false);
    });
}

test('initial language render works before the first export and with no samples', async t => {
    const w = await openEditor(t);
    w.editor.updateI18n();
    assert.equal(w.document.getElementById('byFamily').textContent, '全部体系');
    w.fetch = async () => ({ok: true, json: async () => []});
    await w.editor.openExportSelection('csv');
    assert.equal(w.document.getElementById('exportSelectionConfirmBtn').disabled, true);
    assert.equal(w.document.querySelector('.export-selection-empty').hidden, false);
});

for (const [type, flag, filename] of [
    ['xrd', 'has_xrd', 'x.png'], ['edx', 'has_edx', 'e.png'], ['otherfiles', 'has_pdf', 'a.pdf'],
]) test(`family rename then ${type} upload preserves the draft and advances the version`, async t => {
    const w = await openEditor(t);
    const sample = {id: 'B', family: 'Old', tags: [], dopants: null, notes: 'saved', updated_at: 't1', [flag]: 0};
    const el = id => w.document.getElementById(id);
    const dialog = el('familyDialog');
    dialog.showModal = () => { dialog.open = true; };
    dialog.close = () => { dialog.open = false; };
    const writes = [];
    w.fetch = async (url, options = {}) => {
        if (options.body) writes.push(options);
        if (url === '/api/families') return {ok: true, json: async () => [{name: sample.family, count: 1}]};
        if (url === '/api/families/rename') {
            sample.family = 'New';
            sample.updated_at = 't2';
            return {ok: true, headers: {get: () => '"New"'}, json: async () => ({changed: 1, updated_at: 't2'})};
        }
        if (url.endsWith('/' + type)) sample[flag] = 1;
        return {ok: true, headers: {get: () => sample[flag] ? '"uploaded"' : '"Old"'},
            json: async () => url.includes('?') ? [sample] : {...sample}};
    };
    w.editor.bindClassification();
    await w.editor.loadSampleList();
    await w.editor.selectSample('B');
    w.editor.notes.value = 'draft';
    el('family').value = '  Old  ';
    el('manageFamilies').click();
    await new Promise(resolve => setImmediate(resolve));
    dialog.querySelector('.family-action button').click();
    dialog.querySelector('input').value = 'New';
    dialog.querySelector('footer button:last-child').click();
    assert.equal(writes.length, 0);
    dialog.querySelector('footer button:last-child').click();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(el('family').value, 'New');
    assert.equal(w.editor.notes.value, 'draft');
    await w.editor.uploadFiles([new w.File(['data'], filename)], type);
    await w.editor.saveSample();
    assert.equal(writes[0].headers['If-Match'], '"Old"');
    assert.equal(writes[2].headers['If-Match'], '"uploaded"');
    assert.equal(JSON.parse(writes[2].body)[flag], 1);
    assert.equal(JSON.parse(writes[2].body).notes, 'draft');
    assert.equal(JSON.parse(writes[2].body).family, 'New');
});


test('a count conflict rebuilds the confirmation, then returns to management if the source disappears', async t => {
    const w = await openEditor(t);
    const dialog = w.document.getElementById('familyDialog');
    dialog.showModal = () => { dialog.open = true; };
    const requests = [];
    let rows = [{id: '1', family: 'A'}];
    w.fetch = async (url, options) => {
        if (url === '/api/families') {
            const names = rows.map(r => r.family);
            return {ok: true, json: async () => [...new Set(names)].map(name =>
                ({name, count: names.filter(k => k === name).length}))};
        }
        if (url !== '/api/families/rename') return {ok: true, json: async () => rows};
        requests.push(JSON.parse(options.body));
        rows = requests.length === 1 ? [...rows, {id: '2', family: 'A'}, {id: '3', family: 'B'}] :
            [{id: '3', family: 'B'}];
        return {ok: false, status: 409, json: async () => ({error: 'changed'})};
    };
    w.editor.bindClassification();
    await w.editor.loadSampleList();
    w.document.getElementById('manageFamilies').click();
    await new Promise(resolve => setImmediate(resolve));
    dialog.querySelector('.family-action button').click();
    dialog.querySelector('input').value = 'B';
    const next = () => dialog.querySelector('footer button:last-child').click();
    next();
    next();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(requests.length, 1);
    assert.deepEqual([...dialog.querySelectorAll('.family-merge small')].map(e => e.textContent),
        ['2 个样品', '1 个样品', '3 个样品']);
    assert.equal(dialog.querySelector('[role=alert]').textContent, 'changed');
    next();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(requests[1].merge, true);
    assert.equal(requests[1].source_count, 2);
    assert.equal(requests[1].target_count, 1);
    assert.equal(dialog.querySelector('.family-action strong').textContent, 'B');
    assert.equal(dialog.querySelector('[role=alert]').textContent, 'changed');
});

test('plus adds typed text, falls back to suggestions on empty and keeps invalid input', async t => {
    const w = await openEditor(t);
    w.fetch = async () => ({ok: true, json: async () => [{id: '1', tags: ['旧标签']}]});
    w.editor.bindClassification();
    await w.editor.loadSampleList();
    const input = w.document.getElementById('tags');
    const plus = input.parentNode.querySelector('.add-chip');
    plus.click();
    assert.equal(w.document.getElementById('classificationMenu').textContent, '旧标签');
    for (const value of ['新标签', '另一个']) {
        input.value = value;
        plus.click();
        assert.equal(input.value, '');
    }
    assert.equal(w.document.querySelectorAll('.chip').length, 2);
    const dopants = w.document.getElementById('dopants');
    dopants.value = 'Xx';
    dopants.parentNode.querySelector('.add-chip').click();
    assert.equal(dopants.value, 'Xx');
});

test('filter triggers toggle and keep stable family and element ordering', async t => {
    const w = await openEditor(t);
    const rows = [{id: '1', family: 'A', dopants: ['Fe']}, {id: '2', dopants: ['Co', 'Mn']},
        {id: '3', dopants: ['Co']}];
    w.fetch = async () => ({ok: true, json: async () => rows});
    w.editor.bindClassification();
    const menu = w.document.getElementById('classificationMenu');
    for (let pass = 0; pass < 2; pass++) {
        await w.editor.loadSampleList();
        for (const id of ['byFamily', 'byDopant']) {
            const label = w.document.querySelector('#' + id + ' span');
            const click = () => {
                label.dispatchEvent(new w.Event('pointerdown', {bubbles: true}));
                label.click();
            };
            click();
            assert.equal(menu.hidden, false);
            const options = [...menu.querySelectorAll('button')].map(b => b.title);
            click();
            assert.equal(menu.hidden, true);
            assert.deepEqual(options, id === 'byFamily' ? ['全部体系', 'A', '未分类'] :
                ['全部掺杂', 'Co', 'Fe', 'Mn', '多元素掺杂']);
        }
        rows.reverse();
    }
});

test('journal shortcuts, safe links, tasks, filters and unsaved drafts', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const all = s => [...w.document.querySelectorAll(s)];
    const rows = Array.from({length: 12}, (_, i) => ({
        id: i ? 'H' + i : '晶 体.01', family: 'A', is_successful: i < 8 ? 1 : i === 8 ? 0 : i - 7,
        dopants: i === 8 ? ['Co'] : [], actual_product: 'Measured', growth_method: 'Flux',
        created_at: new Date(2025, 0, i + 1).toISOString(),
    }));
    const content = '[[晶 体.01]] [[missing]] `[[H1]]`\n\n- [x] tight\n\n## Tasks\n- [ ] one\n\n- [x] two\n' +
        '\n<script>bad()</script> [x](javascript:alert(1)) [web](https://example.org) [bad](file:///tmp) $x$';
    w.fetch = async url => ({ok: true, headers: {get: () => null}, json: async () =>
        url.startsWith('/api/family-note') ? {family: 'A', content, version: 'a'} :
            url.includes('/api/samples/') ? rows[0] : rows});
    await w.editor.loadSampleList();
    el('#family').value = 'A';
    el('#sampleJournal').click();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(w.editor.journal.family, 'A');
    assert.equal(all('#journalOverview .status-dot.success').length, 6);
    assert.equal(all('#journalOverview .status-dot.fail').length, 0);
    assert.equal(all('#journalOverview .status-dot').length, 9);
    assert.equal(el('#journalOverview .journal-chip').textContent, 'H7');
    assert.match(el('#journalOverview .journal-chip').title, /Measured.*\n.*Flux/);
    assert.doesNotMatch(el('#journalOverview').textContent, /%/);
    el('#journalOverview .journal-more').click();
    assert.equal(all('#journalOverview .status-dot.success').length, 8);
    assert.equal(all('.journal-task input:disabled').length, 3);
    assert.equal(all('.journal-ref').length, 2);
    assert.equal(el('.journal-ref').textContent, '晶 体.01');
    assert.equal(el('.journal-ref:disabled').textContent, 'missing');
    assert.equal(all('#journal article a').length, 1);
    assert.equal(all('#journal article script').length, 0);
    assert.ok(el('#journal article math'));
    all('.journal-filters button').find(b => b.textContent.includes('Co')).click();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(all('.sample-item').length, 1);
    assert.match(el('#journalOverview p').textContent, /暂无非失败/);
    el('#journal .btn-primary').click();
    el('#journalText').value = 'draft';
    el('#journalText').dispatchEvent(new w.Event('input'));
    w.confirm = () => false;
    await w.editor.selectSample('H1');
    assert.equal(el('#journalText').value, 'draft');
    w.confirm = () => true;
    await w.editor.selectSample('H1');
    assert.equal(w.editor.journal.family, undefined);
    assert.equal(el('#journalBack').hidden, false);
});

// From the repository root, run with node --test tests/workflow.test.cjs (requires jsdom).
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { JSDOM } = require('jsdom');

async function openEditor(t, serverTime = '2026-01-01T12:00:00') {
    const dom = new JSDOM(fs.readFileSync('templates/index.html', 'utf8'), {
        url: 'https://example.test/', runScripts: 'outside-only', pretendToBeVisual: true,
    });
    const w = dom.window;
    t.after(() => w.close());
    await new Promise(resolve => w.addEventListener('load', resolve));
    const clock = w.document.querySelector('meta[name=server-time]');
    if (serverTime === null) clock.remove();
    else clock.content = serverTime;
    w.updateChatContext = () => {};
    w.updateChatLanguage = () => {};
    w.matchMedia = () => ({matches: false, addEventListener() {}});
    for (const file of ['markdown-it.umd.min', 'markdown-it-dollarmath.umd.min', 'katex.min']) {
        w.eval(fs.readFileSync('static/js/vendor/' + file + '.js', 'utf8'));
    }
    w.eval(['app', 'markdown', 'journal'].map(file => fs.readFileSync('static/js/' + file + '.js', 'utf8')).join('\n') +
        '\nwindow.editor = {journal, manageFamilies, bindEvents, updateI18n, openExportSelection, setExportSelectionChecked, bindClassification, copySample, loadSampleList, selectSample, uploadFiles, saveSample, moveEdx, field: sampleIdInput, notes: notesFieldInput};');
    return w;
}

test('To Do rejects expired sessions and non-HTTPS authorization destinations', async t => {
    const w = await openEditor(t);
    w.fetch = async () => ({ok: false, status: 401});
    await w.handleMsTodo();
    assert.match(w.document.querySelector('.toast').textContent, /登录已过期/);
    w.fetch = async url => ({ok: true, json: async () => url === '/api/ms-status'
        ? {configured: true, connected: false} : {auth_url: 'http://provider.test/login'}});
    await w.handleMsTodo();
    assert.match(w.document.querySelector('.toast:last-child').textContent, /To Do 操作失败/);
});

test('browser writes preserve request headers and stay on origin', async t => {
    const w = await openEditor(t);
    w.fetch = (url, options) => options;
    const options = w.apiFetch('/api/samples', {method: 'PUT', headers: {'If-Match': 'v1'}});
    assert.equal(options.headers['If-Match'], 'v1');
    assert.equal(options.headers['X-Crystal-Request'], '1');
    assert.equal(options.mode, 'same-origin');
    const wrapped = w.apiFetch('/api/samples', {method: 'POST', headers: new w.Headers({'If-Match': 'v2'})});
    assert.equal(wrapped.headers['if-match'], 'v2');
    assert.throws(() => w.apiFetch('https://other.test/', {method: 'POST'}));
});

test('deleted review links restore a usable chat and same-tab review links load in order', async t => {
    const w = await openEditor(t);
    const el = id => w.document.getElementById('aiChat' + id);
    const missing = 'a'.repeat(32), previous = 'b'.repeat(32), review = 'c'.repeat(32);
    const conversations = [review, previous].map(id => ({id, updated_at: '2026-12-01T12:00', messages: []}));
    w.history.replaceState(null, '', '/?lang=zh#review=' + previous + '&batch=' + missing);
    w.localStorage.setItem('crystal-chat-conversation', previous);
    let release;
    w.fetch = async url => {
        if (url.includes('?batch=')) return {ok: false, status: 400, json: async () => ({error: '普通会话没有审核批次'})};
        if (url.endsWith('/' + missing)) return {ok: false, status: 404, json: async () => ({error: '会话不存在'})};
        if (url.endsWith('/' + review)) await new Promise(resolve => { release = resolve; });
        return {ok: true, json: async () => url.endsWith('/conversations') ? conversations :
            conversations.find(c => url.endsWith('/' + c.id))};
    };
    w.eval("const currentLang = 'zh', journal = {}, isNewSample = false, currentSampleId = null;\n" +
        fs.readFileSync('static/js/chat.js', 'utf8'));
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(w.location.hash, '');
    assert.equal(w.location.search, '?lang=zh');
    assert.equal(el('Conversations').value, previous);
    assert.match(el('Messages').textContent, /普通会话没有审核批次/);
    for (const id of ['Input', 'Send', 'Delete', 'Attach']) assert.equal(el(id).disabled, false, id);

    async function follow(id) {
        const changed = new Promise(resolve => w.addEventListener('hashchange', resolve, {once: true}));
        w.location.hash = '#review=' + id;
        await changed;
        await new Promise(resolve => setImmediate(resolve));
    }
    el('Input').value = 'draft';
    await follow(missing);
    assert.equal(el('Input').value, 'draft');
    assert.match(el('Messages').textContent, /会话不存在/);
    el('Close').click();
    await follow(review);
    assert.equal(el('Panel').hidden, false);
    assert.equal(el('Input').disabled, true);
    release();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(el('Conversations').value, review);
    assert.equal(el('Input').value, '');
    assert.equal(el('Input').disabled, false);
    assert.equal(w.location.hash, '');
    assert.doesNotMatch(el('Messages').textContent, /会话不存在/);

    await follow(review);
    await follow(previous);
    release();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(el('Conversations').value, previous);
    assert.equal(w.location.hash, '');
});

test('external reviews open a specific batch, keep scroll on cancel and stay pinned', async t => {
    const w = await openEditor(t);
    const el = id => w.document.getElementById('aiChat' + id);
    const flush = () => new Promise(resolve => setImmediate(resolve));
    const inbox = '0'.repeat(32), older = 'b'.repeat(32), newest = 'a'.repeat(32);
    const ordinary = {id: 'c'.repeat(32), updated_at: '2026-12-02T12:00', title: 'chat', messages: []};
    const review = {id: inbox, external_review: true, pending_count: 2, updated_at: '2026-12-01T12:00', revision: 2};
    const batch = id => [
        {id, role: 'user', created_at: review.updated_at, content: 'Batch ' + id},
        {id: id + '-card', role: 'assistant', state: 'pending', can_confirm: true,
            proposal: {operation: 'create', sample_id: 'DEMO', diff: [], token: id}},
    ];
    w.history.replaceState(null, '', '/#review=' + inbox + '&batch=' + older);
    w.fetch = async (url, options) => {
        const replies = {
            '/api/chat/conversations': [review, ordinary],
            ['/api/chat/conversations/' + inbox + '?batch=' + older]: {...review, newer: newest, messages: batch(older)},
            ['/api/chat/conversations/' + inbox]: {...review, older, messages: [...batch(older), ...batch(newest)]},
            ['/api/chat/conversations/' + ordinary.id]: ordinary,
        };
        if (url === '/api/chat/cancel') {
            assert.equal(JSON.parse(options.body).token, older);
            Object.assign(review, {pending_count: 1, revision: 3});
            replies[url] = {conversation_version: review};
        }
        return {ok: true, json: async () => replies[url]};
    };
    w.eval("const currentLang = 'zh', journal = {}, isNewSample = false, currentSampleId = null;\n" +
        fs.readFileSync('static/js/chat.js', 'utf8'));
    await flush();
    const list = el('Conversations');
    assert.equal(w.location.hash, '');
    assert.equal(list.value, inbox);
    assert.match(list.options[0].textContent, /待确认 2/);
    assert.equal(el('Delete').disabled, true);
    assert.equal(el('Input').disabled, true);
    assert.equal(el('Messages').firstElementChild.dataset.batchId, older);
    el('Messages').scrollTop = 77;
    w.document.querySelector('.ai-review-batch .ai-chat-proposal-actions button:nth-child(2)').click();
    await flush();
    assert.match(list.options[0].textContent, /待确认 1/);
    assert.equal(el('Messages').scrollTop, 77);
    w.document.querySelector('.ai-review-pages button').click();
    await flush();
    assert.equal(el('Messages').firstElementChild.dataset.batchId, newest);
    list.value = ordinary.id;
    list.dispatchEvent(new w.Event('change'));
    await flush();
    assert.equal(list.options[0].value, inbox);
    assert.equal(list.value, ordinary.id);
    assert.equal(el('Delete').disabled, false);
    assert.equal(el('Input').disabled, false);
    assert.equal(w.document.querySelector('.ai-review-pages'), null);
});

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
    const sample = {id: 'B', family: 'NiBiTe', parent_compound: 'Base', dopants: ['Co'], tags: ['待复现']};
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
    assert.equal(el('parentCompound').value, 'Base');
    assert.equal(el('parentOptions').firstChild.value, 'Base');
    let changes = 0;
    el('parentCompound').addEventListener('input', () => changes++);
    el('targetProduct').value = '';
    el('useTarget').click();
    el('targetProduct').value = 'Target';
    assert.equal(el('parentCompound').value, 'Base');
    el('useTarget').click();
    el('useTarget').click();
    assert.equal(changes, 1);
    assert.equal(el('parentCompound').value, 'Target');
    el('tags').value = '复现';
    el('tags').dispatchEvent(new w.Event('input'));
    assert.equal(el('classificationMenu').textContent, '待复现');
    el('classificationMenu').firstChild.click();
    doc.querySelector('.element-chip button').click();
    assert.equal(el('dopants').placeholder, '未分类');
    el('undoped').click();
    el('sampleId').value = 'C';
    await w.editor.saveSample();
    assert.equal(writes[0].parent_compound, 'Target');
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
    assert.match(dialog.querySelector('[role=alert]').textContent, /重新确认/);
    next();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(requests[1].merge, true);
    assert.equal(requests[1].source_count, 2);
    assert.equal(requests[1].target_count, 1);
    assert.equal(dialog.querySelector('.family-action strong').textContent, 'B');
    assert.match(dialog.querySelector('[role=alert]').textContent, /重新确认/);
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

test('legacy schedules and manual phase changes preserve optimistic locking', async t => {
    const w = await openEditor(t);
    assert.equal(w.phaseAt('2026-01-01 11:00', 2), 3);
    assert.equal(w.phaseAt('2026-01-01', 1), 4);
    assert.equal(w.phaseAt('2026-01-01', Infinity), null);
    assert.equal(w.phaseAt('invalid', 1), null);
    let automatic = true, version;
    w.fetch = async (url, options = {}) => {
        if (options.method === 'PUT') version = options.headers['If-Match'];
        const data = {id: 'B', is_successful: 4, ...(automatic ? {status_auto: true} : {})};
        return {ok: true, headers: {get: () => automatic ? '"auto"' : '"manual"'},
            json: async () => url.includes('?') ? [] : data};
    };
    await w.editor.selectSample('B', false);
    automatic = false;
    await w.editor.uploadFiles([new w.File(['a'], 'a.dat')], 'datafiles');
    await w.editor.saveSample();
    assert.equal(version, '"auto"');
});

test('missing server time keeps the saved phase when refreshing', async t => {
    const w = await openEditor(t, null);
    const sample = {id: 'B', is_successful: 3, status_auto: true, sintering_duration: 2,
        sintering_start: '2026-01-01T11:00'};
    w.fetch = async () => ({ok: true, headers: {get: () => '"v"'}, json: async () => sample});
    await w.editor.selectSample('B', false);
    w.refreshSintering();
    assert.ok(w.document.getElementById('toggleGrowing').classList.contains('active'));
    assert.ok(!w.document.getElementById('togglePending').classList.contains('active'));
});

test('To Do completion refreshes the full catalog even while searching', async t => {
    const w = await openEditor(t);
    const urls = [];
    w.document.getElementById('searchInput').value = 'D';
    w.fetch = async url => {
        urls.push(url);
        return {ok: true, json: async () => url.endsWith('sync_todo')
            ? {success: true, completed_samples: ['B']} : [{id: 'D', family: 'A'}]};
    };
    await w.editor.loadSampleList();
    urls.length = 0;
    await w.syncGrowingTasks();
    assert.ok(urls.includes('/api/samples'));
});

test('sintering preview follows the server clock and respects manual conclusions', async t => {
    const w = await openEditor(t);
    const get = id => w.document.getElementById(id);
    w.editor.bindEvents();
    get('togglePending').click();
    get('btnNow').click();
    assert.equal(get('sinteringStart').value, '2026-01-01T12:00');
    const set = (id, value) => {
        get(id).value = value;
        get(id).dispatchEvent(new w.Event('input', {bubbles: true}));
    };
    const active = id => assert.ok(get(id).classList.contains('active'), id);
    set('sinteringDuration', '1.5');
    active('toggleGrowing');
    set('sinteringStart', '2026-01-01T09:00');
    active('toggleDone');
    set('sinteringStart', '2026-01-01T13:00');
    active('togglePending');
    const now = w.Date.now();
    w.Date.now = () => now + 3600000;
    w.refreshSintering();
    active('toggleGrowing');
    get('toggleSuccess').click();
    set('sinteringDuration', '0');
    active('toggleSuccess');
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
    assert.equal(el('#journalOverview .journal-chip:has(.status-dot)').textContent, 'H7');
    assert.match(el('#journalOverview .journal-chip:has(.status-dot)').title, /Measured.*\n.*Flux/);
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
    const fetch = w.fetch;
    let reads = 0;
    w.fetch = (...args) => { reads++; return fetch(...args); };
    el('#sidebar').classList.add('open');
    w.confirm = () => false;
    await w.editor.selectSample('H1');
    assert.equal(reads, 0);
    assert.ok(el('#sidebar').classList.contains('open'));
    assert.equal(el('#journalText').value, 'draft');
    w.confirm = () => true;
    await w.editor.selectSample('H1');
    assert.equal(w.editor.journal.family, undefined);
    assert.equal(el('#journalBack').hidden, false);
});

test('split view follows source blocks in either direction and remembers the toggle', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const frame = () => new Promise(resolve => w.requestAnimationFrame(resolve));
    const content = '# First\n\n| Column |\n|---|\n| row |\n\n## End';
    w.fetch = async url => ({ok: true, json: async () =>
        url.startsWith('/api/family-note') ? {family: 'A', content, version: 'a'} : []});
    el('#family').value = 'A';
    el('#sampleJournal').click();
    await new Promise(resolve => setImmediate(resolve));
    el('#journal .btn-primary').click();
    const input = el('#journalText'), preview = el('.journal-workspace article');
    const toggle = el('#journalScrollSync');
    assert.ok(toggle.hidden);
    const rect = w.HTMLElement.prototype.getBoundingClientRect;
    w.HTMLElement.prototype.getBoundingClientRect = function() {
        if (this.matches('.journal-measure span')) {
            return {top: [0, 120, 240, 390][Array.from(this.parentNode.children).indexOf(this)]};
        }
        if (this.dataset.sourceLine) {
            return {top: ({0: 0, 2: 50, 4: 100, 6: 700})[this.dataset.sourceLine] - preview.scrollTop};
        }
        return rect.call(this);
    };
    Object.defineProperty(input, 'clientHeight', {value: 100});
    Object.defineProperty(input, 'scrollHeight', {value: 600});
    Object.defineProperty(preview, 'scrollHeight', {value: 800});
    el('#journal [data-mode=split]').click();
    assert.equal(toggle.hidden, false);
    assert.equal(toggle.getAttribute('aria-pressed'), 'true');
    assert.equal(el('.journal-workspace tbody tr').dataset.sourceLine, '4');
    for (const [key, top] of [['PageDown', 90], ['PageUp', 0]]) {
        const e = new w.KeyboardEvent('keydown', {key, cancelable: true});
        input.dispatchEvent(e);
        assert.ok(e.defaultPrevented);
        assert.equal(input.scrollTop, top);
    }
    async function move(pane, y) {
        pane.scrollTop = y;
        pane.dispatchEvent(new w.Event('scroll'));
        await frame();
    }
    await move(input, 240);
    assert.equal(preview.scrollTop, 100);
    await move(preview, 400);
    assert.equal(input.scrollTop, 315);
    await move(input, 500);
    assert.equal(preview.scrollTop, 800);
    toggle.click();
    await move(preview, 0);
    assert.equal(input.scrollTop, 500);
    assert.equal(w.localStorage.getItem('journalScrollSync'), 'off');
    el('#journal [data-mode=preview]').click();
    assert.ok(toggle.hidden);
    el('#journal [data-mode=split]').click();
    assert.equal(toggle.getAttribute('aria-pressed'), 'false');
    toggle.click();
    await frame();
    assert.equal(preview.scrollTop, 800);
    assert.equal(input.value, content);
    assert.equal(el('#journal .btn-primary').disabled, true);
    assert.equal(el('.journal-measure'), null);
});

test('journal paste, file selection, preview, save retry and cancel keep images separate', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const flush = () => new Promise(resolve => setImmediate(resolve));
    const revoked = [];
    let previews = 0, saves = 0;
    w.URL.createObjectURL = () => 'blob:preview-' + ++previews;
    w.URL.revokeObjectURL = url => revoked.push(url);
    const doc = {family: 'A', version: '1', content: ['https://example.test/test.png', 'javascript:x',
        'blob:bad', 'data:image/png;base64,xxx'].map(src => '![x" onerror="bad](' + src + ')').join(' ')};
    const rows = [{id: 'S', family: 'A', is_successful: 2, dopants: []}];
    w.fetch = async (url, options) => {
        if (options?.method === 'PUT') {
            saves++;
            assert.equal(options.headers['If-Match'], '"1"');
            assert.ok(options.body instanceof w.FormData);
            const entries = [...options.body.entries()];
            assert.equal(entries.length, 3);
            assert.equal(entries[0][0], 'content');
            assert.equal(entries[1][1].type, 'image/png');
            if (saves === 1) return {ok: false, status: 409, json: async () => ({error: 'changed'})};
            doc.content = entries[0][1];
        }
        return {ok: true, json: async () => url.startsWith('/api/family-note') ? doc : rows};
    };
    await w.editor.loadSampleList();
    el('#family').value = 'A';
    el('#sampleJournal').click();
    await flush();
    assert.equal(el('#journal img'), null);
    el('#journal .btn-primary').click();
    const input = el('#journalText');
    input.dispatchEvent(new w.Event('paste'));
    const image = new w.File(['image'], 'drawing.png', {type: 'image/png'});
    const paste = () => {
        const event = new w.Event('paste', {cancelable: true});
        Object.defineProperty(event, 'clipboardData', {value: {files: [image]}});
        el('#journalText').dispatchEvent(event);
        assert.ok(event.defaultPrevented);
    };
    input.setSelectionRange(0, 0);
    paste();
    assert.match(input.value, /^!\[图片说明\]\(\/api\/family-note\/images\/[a-f0-9]{32}\)/);
    const picker = el('#journal input[type=file]');
    Object.defineProperty(picker, 'files', {value: [image]});
    picker.dispatchEvent(new w.Event('change'));
    el('#journal [data-mode=split]').click();
    assert.equal(el('#journal article img').getAttribute('src'), 'blob:preview-1');
    assert.equal(w.document.querySelectorAll('#journal article img').length, 2);
    assert.equal(saves, 0);
    const saving = el('#journal .btn-primary').onclick();
    assert.ok(el('#journalAddImage').disabled);
    await saving;
    assert.equal(el('#journalAddImage').disabled, false);
    assert.equal(el('#journalText'), input);
    assert.equal(revoked.length, 0);
    await el('#journal .btn-primary').onclick();
    assert.equal(saves, 2);
    assert.equal(revoked.length, 2);
    assert.match(el('#journal article img').getAttribute('src'), /^\/api\/family-note\/images\//);
    assert.equal(w.document.querySelectorAll('#journal article img').length, 2);
    el('#journal .btn-primary').click();
    paste();
    w.confirm = () => true;
    el('#journal .journal-head button').click();
    assert.equal(revoked.length, 3);
    assert.equal(saves, 2);
});

test('cancel opening a journal during sample save keeps the new version', async t => {
    const w = await openEditor(t);
    const writes = [], requests = [];
    const sample = {id: 'B', family: 'A'};
    let release;
    w.fetch = async (url, options = {}) => {
        requests.push(url);
        if (options.method === 'PUT') {
            writes.push(options.headers['If-Match']);
            if (writes.length === 1) await new Promise(resolve => { release = resolve; });
        }
        return {ok: true, headers: {get: () => '"v' + writes.length + '"'},
            json: async () => url.includes('?') ? [sample] : sample};
    };
    await w.editor.selectSample('B');
    w.editor.notes.value = 'changed';
    w.editor.notes.dispatchEvent(new w.Event('input', {bubbles: true}));
    const pending = w.editor.saveSample();
    w.confirm = () => false;
    await w.document.getElementById('sampleJournal').onclick();
    release();
    await pending;
    await w.editor.saveSample();
    assert.equal(requests.some(url => url.startsWith('/api/family-note')), false);
    assert.deepEqual(writes, ['"v0"', '"v1"']);
});

test('sample buttons and computed fields protect unsaved changes before opening a journal', async t => {
    const w = await openEditor(t);
    const sample = {id: 'B', family: 'A', results_en: 'result', growth_process_en: 'growth',
        element_ratios: [{element: 'Co', ratio: 1}], actual_masses: [{mass: 1}]};
    w.fetch = async url => ({ok: true, headers: {get: () => null}, json: async () =>
        url.endsWith('translate') ? {translation: '译文'} :
        url.endsWith('calculate_mass') ? {results: [{element: 'Co', mass: 2}]} : sample});
    let prompts = 0;
    w.confirm = () => { prompts++; return false; };
    w.editor.bindEvents();
    for (const selector of ['#btnNow', '#addElementBtn', '.element-row-del', '#calculateBtn', '#translateGrowthBtn', '#translateResultsBtn']) {
        await w.editor.selectSample('B');
        w.document.querySelector(selector).click();
        await new Promise(resolve => setImmediate(resolve));
        await w.document.getElementById('sampleJournal').onclick();
        assert.equal(prompts, 1, selector);
        prompts = 0;
    }
});

test('delete conflicts refresh the version and remove deletion when a sample is added', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const dialog = el('#familyDialog');
    dialog.showModal = () => { dialog.open = true; };
    w.confirm = () => true;
    const versions = [];
    w.fetch = async (url, options = {}) => {
        if (url.startsWith('/api/samples')) return {ok: true, json: async () => []};
        if (options.method === 'DELETE') {
            versions.push(options.headers['If-Match']);
            return {status: 409, json: async () => ({error: versions.length === 1 ?
                '研究记录已变化，请重新加载' : '仅可删除没有样品的体系记录'})};
        }
        return {ok: true, json: async () => [{name: 'A', count: versions.length === 2 ? 1 : 0, version: 'v' + versions.length}]};
    };
    await w.editor.manageFamilies();
    await el('#familyDialog .btn-danger').onclick();
    assert.match(el('#familyDialog [role=alert]').textContent, /最新内容/);
    await el('#familyDialog .btn-danger').onclick();
    assert.deepEqual(versions, ['"v0"', '"v1"']);
    assert.equal(el('#familyDialog .btn-danger'), null);
    assert.match(el('#familyDialog [role=alert]').textContent, /已有样品/);
});

test('legacy rows, empty journal export and conflicts in history and edit mode', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const drawer = el('#journalHistory');
    drawer.showModal = () => { drawer.open = true; };
    const note = {family: 'A', id: 2, origin: 'A', version: 'v2', content: '', source: 'manual'};
    const past = {...note, id: 1, content: 'first'};
    w.fetch = async (url, options = {}) => {
        if (url.endsWith('id=2') || options.method === 'PUT') {
            return {status: 409, headers: new w.Headers({'Content-Type': 'Application/JSON; charset=UTF-8'}),
                json: async () => ({error: '研究记录已变化，请重新加载'})};
        }
        return {ok: true, json: async () =>
            url.startsWith('/api/samples') ? [{id: 'old', family: 'A', created_at: null, is_successful: null},
                {id: 'new', family: 'A', created_at: '2026-01-01', is_successful: 2}] :
            url.endsWith('id=1') ? past : url.includes('history') ? [note, past] : note};
    };
    el('#family').value = 'A';
    await el('#sampleJournal').onclick();
    assert.deepEqual([...w.document.querySelectorAll('#journalOverview .status-dot.pending')].map(dot => dot.parentNode.textContent), ['new', 'old']);
    const [history, download, edit] = w.document.querySelectorAll('#journal .journal-head button');
    assert.equal(download.disabled, true);
    assert.equal(history.disabled, false);
    await history.onclick();
    await new Promise(resolve => setImmediate(resolve));
    const alert = drawer.querySelector('[role=alert]');
    assert.match(alert.textContent, /对比或恢复/);
    await drawer.querySelector('.journal-versions button:last-child').onclick();
    assert.equal(alert.textContent, '');
    assert.equal(drawer.querySelector('article').textContent.trim(), 'first');
    w.confirm = () => true;
    drawer.querySelector('.btn-primary').click();
    await new Promise(resolve => setImmediate(resolve));
    assert.match(alert.textContent, /对比或恢复/);
    drawer.open = false;
    edit.click();
    el('#journalText').value = 'draft';
    el('#journalText').dispatchEvent(new w.Event('input'));
    await el('#journal .btn-primary').onclick();
    assert.match(el('#toastContainer').textContent, /复制.*草稿/);
    assert.equal(el('#journalText').value, 'draft');
});

test('edits during slow navigation stay visible and catalog reload preserves reading position', async t => {
    const w = await openEditor(t);
    const el = selector => w.document.querySelector(selector);
    const sample = {id: 'B', family: 'A'};
    const note = {family: 'A', content: 'initial'};
    let release, slow = false;
    w.fetch = async url => {
        if (slow) await new Promise(resolve => { release = resolve; });
        return {ok: true, headers: {get: () => null}, json: async () =>
            url.startsWith('/api/family-note') ? note : url.includes('/api/samples/') ? sample : [sample]};
    };
    w.confirm = () => true;
    await w.editor.selectSample('B');
    slow = true;
    const opening = el('#sampleJournal').onclick();
    w.editor.notes.value = 'still editing';
    w.editor.notes.dispatchEvent(new w.Event('input', {bubbles: true}));
    slow = false;
    release();
    await opening;
    assert.equal(w.editor.journal.family, undefined);
    assert.equal(w.editor.notes.value, 'still editing');

    await el('#sampleJournal').onclick();
    const panel = el('#mainPanel');
    panel.scrollTop = 450;
    // Simulate the scroll reset that can occur when the browser removes a long article.
    const html = Object.getOwnPropertyDescriptor(w.Element.prototype, 'innerHTML');
    Object.defineProperty(el('#journal'), 'innerHTML', {
        set(value) { panel.scrollTop = 0; html.set.call(this, value); }
    });
    await w.editor.loadSampleList();
    assert.equal(panel.scrollTop, 450);
    el('#journal .btn-primary').click();
    slow = true;
    const leaving = w.editor.selectSample('B');
    el('#journalText').value = 'latest draft';
    el('#journalText').dispatchEvent(new w.Event('input'));
    release();
    assert.equal(await leaving, false);
    assert.equal(el('#journalText').value, 'latest draft');
});

test('attachment names and EDX values remain text', async t => {
    const w = await openEditor(t);
    const filename = '晶体 "A" & B.png';
    w.renderPhotos([{id: 7, filename, filepath: "/store/uploads/S' #1/photo.png"}]);
    const img = w.document.querySelector('.photo-item img');
    assert.equal(img.alt, filename);
    assert.equal(img.parentElement.querySelector('a[download]').download, filename);
    assert.equal(img.parentElement.dataset.preview, '/uploads/S%27%20%231/photo.png');
    assert.equal(img.parentElement.hasAttribute('onclick'), false);
    const table = w.document.createElement('div');
    table.innerHTML = w.buildEdxTableHtml({elements: ['Fe'], spectra: [{values: ['<1> & <b>']}]});
    assert.equal(table.querySelector('td:last-child').textContent, '<1> & <b>');
    assert.equal(table.querySelector('b'), null);
});


test('failed EDX recognition retains the table and original download', async t => {
    const w = await openEditor(t);
    assert.equal(w.getUploadUrl('/uploads/project/uploads/D/scan.dat'), '/uploads/D/scan.dat');
    const table = w.document.createElement('div');
    table.id = 'edxTable_42';
    table.textContent = 'Fe 10%';
    w.document.body.append(table);
    w.fetch = async () => ({ok: false, json: async () => ({error: 'offline'})});
    await w.recognizeEdx(42, w.document.createElement('button'));
    assert.equal(table.textContent, 'Fe 10%');
    w.renderPhotos([{id: 7, filename: 'photo.png', filepath: '/uploads/D/photo.png'}]);
    assert.equal(w.document.querySelector('.original-download').getAttribute('href'), '/uploads/D/photo.png');
});


test('parent choices, journal shortcuts and export share the same scope', async t => {
    const w = await openEditor(t);
    const rows = [
        ['M', 'Ta', ['Ru']], ['M', 'Ta', ['Rh']], ['M', 'Nb', ['Ru']], ['M', '', null],
        ['R', 'Pr', []], ['R', 'Tm', null], ['N', '', ['Fe']],
    ].map(([family, parent_compound, dopants], i) => ({id: 'S' + i, family, parent_compound, dopants, is_successful: 1}));
    const el = id => w.document.getElementById(id);
    const tick = () => new Promise(resolve => setImmediate(resolve));
    w.fetch = async url => ({ok: true, json: async () => url.startsWith('/api/family-note')
        ? {family: 'M', content: 'Shared', version: 'a'} : rows});
    w.editor.bindClassification();
    await w.editor.loadSampleList();
    async function choose(id, title) {
        el(id).click();
        el('classificationMenu').querySelector('[title="' + title + '"]').click();
        await tick();
    }
    assert.equal(el('byParent').hidden, true);
    await choose('byFamily', 'R');
    assert.ok(el('byDopant').classList.contains('compact'));
    await choose('byDopant', '未掺杂');
    assert.equal(el('sampleList').children.length, 1);
    await choose('byFamily', 'M');
    assert.equal(el('byDopant').title, '全部掺杂');
    el('journalLink').click();
    await tick();
    const chips = () => [...el('journalOverview').querySelectorAll('.journal-filters button')];
    assert.ok(chips().some(b => b.textContent === '未指定 1'));
    await choose('byDopant', 'Ru');
    chips().find(b => b.textContent === 'Ta 2').click();
    await tick();
    assert.equal(el('byParent').title, 'Ta');
    assert.equal(el('byDopant').title, 'Ru');
    assert.equal(el('journalOverview').querySelectorAll('.status-dot').length, 1);
    assert.match(el('journalOverview').textContent, /共 4 个样品/);
    assert.ok(chips().some(b => b.textContent === 'Ru 1'));
    await w.editor.openExportSelection('csv');
    assert.equal(el('exportParent').value, 'Ta');
    el('exportParent').value = 'Nb';
    el('exportParent').dispatchEvent(new w.Event('change'));
    w.editor.setExportSelectionChecked(true);
    assert.deepEqual([...el('exportSelectionList').querySelectorAll('input:checked')].map(i => i.value), ['S0', 'S2']);
    await choose('byParent', '未指定');
    assert.equal(el('byDopant').title, '全部掺杂');
    assert.match(el('sampleList').textContent, /S3/);
    assert.equal(w.editor.journal.family, 'M');
    assert.match(el('journal').textContent, /Shared/);
    await choose('byFamily', 'N');
    assert.equal(el('byParent').hidden, true);
});

test('parent merge requires confirmation and keeps unsaved fields and current version', async t => {
    const w = await openEditor(t);
    const el = id => w.document.getElementById(id);
    const dialog = el('familyDialog');
    dialog.showModal = () => { dialog.open = true; };
    dialog.close = () => { dialog.open = false; };
    const rows = ['Old', 'New'].map((parent_compound, i) => ({id: 'S' + i, family: 'M', parent_compound}));
    const writes = [];
    w.fetch = async (url, options = {}) => {
        if (options.body) writes.push(options);
        if (url === '/api/families') return {ok: true, json: async () => [{name: 'M', count: 2}]};
        if (url === '/api/families/parents/rename') {
            rows[0].parent_compound = 'New';
            return {ok: true, headers: {get: () => '"v2"'}, json: async () => ({updated_at: 'next'})};
        }
        return {ok: true, headers: {get: () => '"v1"'}, json: async () => url.includes('?') ? rows : {...rows[0]}};
    };
    w.editor.bindClassification();
    await w.editor.loadSampleList();
    await w.editor.selectSample('S0');
    w.editor.notes.value = 'draft';
    el('manageFamilies').click();
    await new Promise(resolve => setImmediate(resolve));
    await [...dialog.querySelectorAll('button')].find(b => b.textContent === '管理母体').onclick();
    [...dialog.querySelectorAll('.family-action')].find(r => r.textContent.startsWith('Old')).querySelector('button').click();
    dialog.querySelector('input').value = 'New';
    dialog.querySelector('footer button:last-child').click();
    assert.equal(writes.length, 0);
    assert.match(dialog.textContent, /确认合并母体/);
    dialog.querySelector('footer button:last-child').click();
    await new Promise(resolve => setImmediate(resolve));
    const payload = JSON.parse(writes[0].body);
    assert.deepEqual(payload.source_ids, ['S0']);
    assert.deepEqual(payload.target_ids, ['S1']);
    assert.equal(payload.merge, true);
    assert.equal(el('byParent').title, 'New');
    assert.equal(el('parentCompound').value, 'New');
    assert.equal(w.editor.notes.value, 'draft');
    await w.editor.saveSample();
    assert.equal(writes[1].headers['If-Match'], '"v2"');
});


test('switching families resets shared and unspecified parents in sidebar and export', async t => {
    const w = await openEditor(t);
    const el = id => w.document.getElementById(id);
    const rows = ['A', 'B'].flatMap(family => ['P', 'Q', ''].map((parent_compound, i) =>
        ({id: family + i, family, parent_compound, dopants: []})));
    w.fetch = async () => ({ok: true, json: async () => rows});
    w.editor.bindClassification();
    await w.editor.loadSampleList();
    async function choose(id, title) {
        el(id).click();
        el('classificationMenu').querySelector('[title="' + title + '"]').click();
        await new Promise(resolve => setImmediate(resolve));
    }
    for (const label of ['P', '未指定']) {
        await choose('byFamily', 'A');
        await choose('byParent', label);
        await choose('byFamily', 'A');
        assert.equal(el('byParent').title, label);
        const opening = w.editor.openExportSelection('csv');
        assert.ok(el('exportParent').hidden);
        await opening;
        assert.equal(el('exportParent').value, label === 'P' ? 'P' : 'unclassified');
        el('exportFamily').value = 'B';
        el('exportFamily').onchange();
        assert.equal(el('exportParent').value, '');
        assert.equal(el('exportSelectionList').querySelectorAll('label:not([hidden])').length, 3);
        assert.equal(el('exportSelectionList').querySelectorAll('input:checked').length, 1);
        await choose('byFamily', 'B');
        assert.equal(el('byParent').title, '全部母体');
        assert.equal(el('sampleList').children.length, 3);
    }
});

test('missing parent on export refresh never broadens the selection', async t => {
    const w = await openEditor(t);
    const el = id => w.document.getElementById(id);
    let rows = [{id: '1', family: 'M', parent_compound: 'P'}, {id: '2', family: 'M', parent_compound: ''}];
    w.fetch = async () => ({ok: true, json: async () => rows});
    w.editor.bindClassification();
    await w.editor.loadSampleList();
    for (const [id, title] of [['byFamily', 'M'], ['byParent', 'P']]) {
        el(id).click();
        el('classificationMenu').querySelector('[title="' + title + '"]').click();
        await new Promise(resolve => setImmediate(resolve));
    }
    rows = rows.slice(1);
    await w.editor.openExportSelection('pptx');
    assert.equal(el('exportParent').hidden, false);
    assert.equal(el('exportParent').selectedOptions[0].textContent, 'P (0)');
    assert.equal(el('exportSelectionList').querySelectorAll('input:checked').length, 0);
    assert.ok(el('exportSelectionConfirmBtn').disabled);
});

test('rapid journal filter clicks preserve both selections before list refresh', async t => {
    const w = await openEditor(t);
    const el = id => w.document.getElementById(id);
    const rows = [['P', 'Ru'], ['Q', 'Ru'], ['P', 'Rh']].map(([parent_compound, d], i) =>
        ({id: 'S' + i, family: 'M', parent_compound, dopants: [d], is_successful: 1}));
    w.fetch = async url => ({ok: true, json: async () => url.startsWith('/api/family-note')
        ? {family: 'M', content: 'Shared', version: 'a'} : rows});
    const tick = () => new Promise(resolve => setImmediate(resolve));
    await w.editor.loadSampleList();
    el('family').value = 'M';
    el('sampleJournal').click();
    await tick();
    const click = text => [...el('journalOverview').querySelectorAll('.journal-filters button')]
        .find(b => b.textContent.startsWith(text + ' ')).click();
    for (const order of [['P', 'Ru'], ['Ru', 'P']]) {
        order.forEach(click);
        await tick();
        assert.equal(el('byParent').title, 'P');
        assert.equal(el('byDopant').title, 'Ru');
        assert.equal(el('sampleList').children.length, 1);
        assert.equal(el('journalOverview').querySelectorAll('.status-dot').length, 1);
        order.forEach(click);
        await tick();
        assert.equal(el('sampleList').children.length, 3);
    }
});

test('parent management refreshes on entry and reconfirms changed members after 409', async t => {
    const w = await openEditor(t);
    const el = id => w.document.getElementById(id);
    const dialog = el('familyDialog');
    dialog.showModal = () => { dialog.open = true; };
    const requests = [];
    let rows = [{id: '1', family: 'M', parent_compound: ''}];
    w.fetch = async (url, options) => {
        if (url === '/api/families') return {ok: true, json: async () => [{name: 'M', count: rows.length}]};
        if (url !== '/api/families/parents/rename') return {ok: true, json: async () => rows};
        requests.push(JSON.parse(options.body));
        rows = [rows[1], {id: '3', family: 'M', parent_compound: 'New'}];
        return {ok: false, status: 409, json: async () => ({error: 'changed'})};
    };
    await w.editor.loadSampleList();
    rows = [{id: '1', family: 'M', parent_compound: 'Old'}];
    await w.editor.manageFamilies();
    rows = [...rows, {id: '2', family: 'M', parent_compound: 'Old'}];
    await [...dialog.querySelectorAll('button')].find(b => b.textContent === '管理母体').onclick();
    assert.equal(dialog.querySelector('.family-action small').textContent, '2 个样品');
    dialog.querySelector('.family-action button').click();
    dialog.querySelector('input').value = 'New';
    const next = () => dialog.querySelector('footer button:last-child').click();
    next();
    next();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(requests.length, 1);
    assert.equal(requests[0].merge, false);
    assert.deepEqual(requests[0].source_ids, ['1', '2']);
    assert.match(dialog.textContent, /确认合并母体/);
    assert.match(dialog.querySelector('[role=alert]').textContent, /重新核对/);
    next();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(requests[1].merge, true);
    assert.deepEqual(requests[1].source_ids, ['2']);
    assert.deepEqual(requests[1].target_ids, ['3']);
});

test('review inbox previews pending proposal images and updates URLs on confirm and cancel', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const all = s => [...w.document.querySelectorAll(s)];
    const tick = () => new Promise(resolve => setImmediate(resolve));
    const reviewId = '0'.repeat(32);
    const img1 = 'a'.repeat(32), img2 = 'b'.repeat(32);
    const noteUpdated = [];
    const reviewConversation = {
        id: reviewId, title: 'External API · 修改审核', revision: 2, updated_at: '2026-12-24T12:00:00',
        external_review: true, pending_count: 2, batch_id: 'b1', newer: null, older: null,
        messages: [
            {id: 'b1', role: 'user', content: 'FeSe', created_at: '2026-12-24T12:00:00', images: []},
            {
                id: 'm1', role: 'assistant', content: '', state: 'pending', can_confirm: true, can_undo: false,
                proposal: {
                    kind: 'family_note', family: 'FeSe', operation: 'append', token: 'tok-1',
                    diff: ['+![相图](/api/family-note/images/' + img1 + ')'],
                    images: [{id: img1, key: 'fig1', filename: 'phase <1>.png', mime: 'image/png', size: 2048}],
                },
            },
            {id: 'b2', role: 'user', content: 'FeSe', created_at: '2026-12-24T12:01:00', images: []},
            {
                id: 'm2', role: 'assistant', content: '', state: 'pending', can_confirm: true, can_undo: false,
                proposal: {
                    kind: 'family_note', family: 'FeSe', operation: 'append', token: 'tok-2',
                    diff: ['+![XRD](/api/family-note/images/' + img2 + ')'],
                    images: [{id: img2, key: 'fig2', filename: 'xrd.webp', mime: 'image/webp', size: 512}],
                },
            },
        ],
    };
    w.fetch = async (url, options = {}) => {
        if (url === '/api/chat/conversations') return {ok: true, json: async () => [{...reviewConversation, messages: undefined}]};
        if (url.startsWith('/api/chat/conversations/')) return {ok: true, json: async () => reviewConversation};
        if (url === '/api/chat/confirm') {
            return {ok: true, json: async () => ({
                note: {family: 'FeSe', content: '![相图](/api/family-note/images/' + img1 + ')', version: 'v2'},
                undo_token: 'undo-1',
                conversation_version: {revision: 4, updated_at: '2026-12-24T12:02:00', external_review: true, pending_count: 1},
            })};
        }
        if (url === '/api/chat/cancel') {
            return {ok: true, json: async () => ({
                conversation_version: {revision: 5, updated_at: '2026-12-24T12:03:00', external_review: true, pending_count: 0},
            })};
        }
        return {ok: true, json: async () => ({})};
    };
    w.eval(`
        window.__journalHook = {
            allowAI: () => true,
            updated: note => window.__noteUpdated.push(note),
            family: 'FeSe',
        };
        window.__noteUpdated = [];
    `);
    w.eval("let currentLang = 'zh', isNewSample = false, currentSampleId = null, journal = window.__journalHook;\n" +
        fs.readFileSync('static/js/chat.js', 'utf8') +
        "\nwindow.__setChatLang = lang => { currentLang = lang; updateChatLanguage(); };");
    await tick();

    const card1 = el('[data-message-id="m1"]');
    const card2 = el('[data-message-id="m2"]');
    assert.match(card1.querySelector('.ai-proposal-images').textContent, /待上传插图 \(1\)/);
    const link1 = card1.querySelector('a.ai-proposal-image');
    assert.equal(link1.getAttribute('href'), '/api/chat/proposal-images/' + img1);
    assert.equal(link1.getAttribute('rel'), 'noopener noreferrer');
    assert.equal(link1.querySelector('img').getAttribute('src'), '/api/chat/proposal-images/' + img1);
    assert.equal(link1.querySelector('img').alt, 'phase <1>.png');
    assert.equal(link1.querySelector('span').textContent, 'phase <1>.png');
    assert.equal(link1.querySelector('script'), null);

    // Confirming card1 switches thumbnail URL from staging preview to committed /api/family-note/images/.
    card1.querySelector('.ai-chat-primary').click();
    await tick();
    const savedCard1 = el('[data-message-id="m1"]');
    assert.match(savedCard1.querySelector('.ai-proposal-images').textContent, /已保存插图 \(1\)/);
    const savedLink1 = savedCard1.querySelector('a.ai-proposal-image');
    assert.equal(savedLink1.getAttribute('href'), '/api/family-note/images/' + img1);
    assert.equal(savedLink1.querySelector('img').getAttribute('src'), '/api/family-note/images/' + img1);
    assert.equal(w.__noteUpdated.length, 1);

    // Cancelling card2 removes the <img> preview and shows unsaved label without broken requests.
    card2.querySelectorAll('.ai-chat-proposal-actions button')[1].click();
    await tick();
    const cancelledCard2 = el('[data-message-id="m2"]');
    assert.match(cancelledCard2.querySelector('.ai-proposal-images').textContent, /未保存插图 \(1\)/);
    assert.equal(cancelledCard2.querySelector('.ai-proposal-images img'), null);
    assert.match(cancelledCard2.querySelector('.ai-proposal-image-discarded').textContent, /xrd\.webp/);
    assert.ok(all('.ai-proposal-images').length === 2);

    // English UI toggle switches proposal image labels cleanly.
    w.__setChatLang('en');
    assert.match(el('[data-message-id="m1"] .ai-proposal-images').textContent, /Saved images \(1\)/);
    assert.match(el('[data-message-id="m2"] .ai-proposal-images').textContent, /Unsaved images \(1\)/);
});

test('open review card expires automatically, drops preview links and clears timers on switch', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const tick = () => new Promise(resolve => setImmediate(resolve));
    const reviewId = '0'.repeat(32);
    const otherId = '1'.repeat(32);
    const img1 = 'c'.repeat(32);
    let nowMs = 1_700_000_000_000;
    const scheduled = new Map();
    let nextTimerId = 1;
    const cleared = [];
    w.Date.now = () => nowMs;
    w.setTimeout = (fn, delay) => {
        const id = nextTimerId++;
        scheduled.set(id, {fn, delay});
        return id;
    };
    w.clearTimeout = id => {
        if (scheduled.delete(id)) cleared.push(id);
    };

    const reviewConv = () => ({
        id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-24T12:00:00',
        external_review: true, pending_count: 1, batch_id: 'b1', newer: null, older: null,
        messages: [
            {id: 'b1', role: 'user', content: 'FeSe', created_at: '2026-12-24T12:00:00', images: []},
            {
                id: 'm-exp', role: 'assistant', content: '', state: 'pending', can_confirm: true, can_undo: false,
                proposal_expires: nowMs / 1000 + 60,
                proposal: {
                    kind: 'family_note', family: 'FeSe', operation: 'append', token: 'tok-exp',
                    diff: ['+![相图](/api/family-note/images/' + img1 + ')'],
                    images: [{id: img1, key: 'fig1', filename: 'temp.png', mime: 'image/png', size: 1024}],
                },
            },
        ],
    });
    const otherConv = {id: otherId, title: 'Normal', revision: 1, updated_at: '2026-12-24T11:00:00', messages: []};
    w.fetch = async url => {
        const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000)});
        if (url === '/api/chat/conversations') {
            return {ok: true, headers, json: async () => [
                {id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-24T12:00:00', external_review: true, pending_count: 1},
                {id: otherId, title: 'Normal', revision: 1, updated_at: '2026-12-24T11:00:00'},
            ]};
        }
        if (url.endsWith('/' + reviewId)) return {ok: true, headers, json: async () => reviewConv()};
        return {ok: true, headers, json: async () => otherConv};
    };
    w.localStorage.setItem('crystal-chat-conversation', reviewId);
    w.eval("let currentLang = 'zh', isNewSample = false, currentSampleId = null, journal = {};\n" +
        fs.readFileSync('static/js/chat.js', 'utf8'));
    await tick();

    // Pending card renders preview image and schedules an expiry timer.
    assert.equal(el('[data-message-id="m-exp"] a.ai-proposal-image').getAttribute('href'), '/api/chat/proposal-images/' + img1);
    assert.equal(el('[data-message-id="m-exp"] .ai-chat-primary').disabled, false);
    assert.equal(scheduled.size, 1);
    const [timerId, entry] = [...scheduled.entries()][0];
    assert.equal(entry.delay, 60000);

    // Advance mock clock past expiry and trigger timer: card disables confirm, removes <img>, decrements pending_count.
    nowMs += 61_000;
    scheduled.delete(timerId);
    entry.fn();
    const expiredCard = el('[data-message-id="m-exp"]');
    assert.equal(expiredCard.querySelector('.ai-chat-primary').disabled, true);
    assert.equal(expiredCard.querySelector('.ai-proposal-images img'), null);
    assert.equal(expiredCard.querySelector('a.ai-proposal-image'), null);
    assert.match(expiredCard.querySelector('.ai-proposal-images').textContent, /未保存插图 \(1\)/);
    assert.match(expiredCard.querySelector('.ai-chat-outcome').textContent, /已过期/);
    assert.match(el('#aiChatConversations').selectedOptions[0].textContent, /待确认 0/);

    // Reload review conversation, then switch to normal chat before expiry: timer must be cleared cleanly.
    el('#aiChatRefresh').click();
    await tick();
    assert.equal(scheduled.size, 1);
    el('#aiChatConversations').value = otherId;
    el('#aiChatConversations').dispatchEvent(new w.Event('change'));
    await tick();
    assert.equal(scheduled.size, 0);
    assert.ok(cleared.length >= 1);
});

test('first-time normal chat with fast client clock calibrates via X-Server-Epoch and keeps new proposal enabled', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const tick = () => new Promise(resolve => setImmediate(resolve));
    const serverEpochSec = 1_700_000_000;
    const convId = '2'.repeat(32);
    const scheduled = [];
    // Client clock is 1 hour ahead of server clock (larger than 30-minute proposal lifetime).
    w.Date.now = () => (serverEpochSec + 3600) * 1000;
    w.setTimeout = (fn, delay) => {
        scheduled.push({fn, delay});
        return scheduled.length;
    };
    w.clearTimeout = () => {};

    const createdConv = {id: convId, title: '', revision: 0, updated_at: '2026-12-25T10:00:00', messages: []};
    const repliedConv = {
        id: convId, title: 'Create S1', revision: 1, updated_at: '2026-12-25T10:00:01',
        messages: [
            {id: 'u1', role: 'user', content: 'create S1', created_at: '2026-12-25T10:00:01', images: []},
            {
                id: 'p1', role: 'assistant', content: '', state: 'pending', can_confirm: true, can_undo: false,
                proposal_expires: serverEpochSec + 1800,
                proposal: {operation: 'create', sample_id: 'S1', token: 'tok-s1', diff: [{field: 'family', before: null, after: 'FeSe'}]},
            },
        ],
    };
    w.fetch = async (url, options = {}) => {
        const headers = new w.Headers({'X-Server-Epoch': String(serverEpochSec)});
        if (url === '/api/chat/conversations' && options.method === 'POST') {
            return {ok: true, status: 201, headers, json: async () => createdConv};
        }
        if (url === '/api/chat/conversations') {
            return {ok: true, status: 200, headers, json: async () => []};
        }
        if (url === '/api/chat') {
            const ndjson = new TextEncoder().encode(
                JSON.stringify({type: 'complete', conversation: repliedConv, server_now: serverEpochSec + 1}) + '\n'
            );
            let done = false;
            return {
                ok: true, status: 200,
                headers: new w.Headers({'Content-Type': 'application/x-ndjson', 'X-Server-Epoch': String(serverEpochSec)}),
                body: {getReader: () => ({read: async () => done ? {done: true} : (done = true, {done: false, value: ndjson}), releaseLock: () => {}})},
            };
        }
        throw new Error('Unexpected fetch: ' + url);
    };
    w.eval("let currentLang = 'zh', isNewSample = false, currentSampleId = null, journal = {};\n" +
        fs.readFileSync('static/js/chat.js', 'utf8'));
    await tick();

    // Send first chat message in the newly created conversation.
    el('#aiChatInput').value = 'create S1';
    el('#aiChatForm').dispatchEvent(new w.Event('submit', {cancelable: true}));
    await tick();
    await tick();

    const card = el('[data-message-id="p1"]');
    assert.ok(card);
    const buttons = [...card.querySelectorAll('.ai-chat-proposal-actions button')];
    assert.equal(buttons[0].disabled, false);
    assert.equal(buttons[1].disabled, false);
    assert.doesNotMatch(card.querySelector('.ai-chat-outcome').textContent, /已过期/);
    assert.equal(scheduled.length, 1);
    assert.ok(scheduled[0].delay >= 1_790_000 && scheduled[0].delay <= 1_800_000, String(scheduled[0].delay));
});

test('multi-image review card orders thumbnails by diff appearance and displays matching image IDs', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const all = s => [...w.document.querySelectorAll(s)];
    const tick = () => new Promise(resolve => setImmediate(resolve));
    const reviewId = '0'.repeat(32);
    const idA = 'a'.repeat(32), idB = 'b'.repeat(32);
    const reviewConv = {
        id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-25T10:00:00',
        external_review: true, pending_count: 1, batch_id: 'b1', newer: null, older: null,
        messages: [
            {id: 'b1', role: 'user', content: 'FeSe', created_at: '2026-12-25T10:00:00', images: []},
            {
                id: 'm-multi', role: 'assistant', content: '', state: 'pending', can_confirm: true, can_undo: false,
                proposal_expires: Date.now() / 1000 + 1800,
                proposal: {
                    kind: 'family_note', family: 'FeSe', operation: 'append', token: 'tok-multi',
                    diff: [
                        '+![First](/api/family-note/images/' + idA + ')',
                        '+![Second](/api/family-note/images/' + idB + ')',
                    ],
                    // Reversed order from multipart parts: B first, A second.
                    images: [
                        {id: idB, key: 'b', filename: 'second.png', mime: 'image/png', size: 2048},
                        {id: idA, key: 'a', filename: 'first.png', mime: 'image/png', size: 1024},
                    ],
                },
            },
        ],
    };
    w.fetch = async url => {
        const headers = new w.Headers({'X-Server-Epoch': String(Date.now() / 1000)});
        if (url === '/api/chat/conversations') {
            return {ok: true, headers, json: async () => [
                {id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-25T10:00:00', external_review: true, pending_count: 1},
            ]};
        }
        return {ok: true, headers, json: async () => reviewConv};
    };
    w.localStorage.setItem('crystal-chat-conversation', reviewId);
    w.eval("let currentLang = 'zh', isNewSample = false, currentSampleId = null, journal = {};\n" +
        fs.readFileSync('static/js/chat.js', 'utf8'));
    await tick();

    const thumbs = all('[data-message-id="m-multi"] a.ai-proposal-image');
    assert.equal(thumbs.length, 2);
    assert.equal(thumbs[0].querySelector('span').textContent, 'first.png');
    assert.equal(thumbs[0].querySelector('.ai-proposal-image-id').textContent, idA);
    assert.equal(thumbs[1].querySelector('span').textContent, 'second.png');
    assert.equal(thumbs[1].querySelector('.ai-proposal-image-id').textContent, idB);
});

test('delayed expiry timer does not double-decrement pending_count after server cancel refresh', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const tick = () => new Promise(resolve => setImmediate(resolve));
    const reviewId = '0'.repeat(32);
    let nowMs = 1_700_000_000_000;
    const timers = new Map();
    let nextId = 1;
    w.Date.now = () => nowMs;
    w.setTimeout = (fn, delay) => {
        const id = nextId++;
        timers.set(id, {fn, delay});
        return id;
    };
    w.clearTimeout = id => { timers.delete(id); };

    const t0 = nowMs / 1000;
    const mkCard = (id, sampleId, expiresAt) => ({
        id, role: 'assistant', content: '', state: 'pending', can_confirm: true, can_undo: false,
        proposal_expires: expiresAt,
        proposal: {operation: 'create', sample_id: sampleId, token: 'tok-' + id, diff: [{field: 'family', before: null, after: 'FeSe'}]},
    });
    const reviewConv = {
        id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-25T10:00:00',
        external_review: true, pending_count: 3, batch_id: 'b1', newer: null, older: null,
        messages: [
            {id: 'b1', role: 'user', content: 'S1, S2, S3', created_at: '2026-12-25T10:00:00', images: []},
            mkCard('c1', 'S1', t0 + 60),
            mkCard('c2', 'S2', t0 + 1800),
            mkCard('c3', 'S3', t0 + 1800),
        ],
    };
    w.fetch = async (url, options = {}) => {
        const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000)});
        if (url === '/api/chat/conversations') {
            return {ok: true, headers, json: async () => [
                {id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-25T10:00:00', external_review: true, pending_count: 3},
            ]};
        }
        if (url === '/api/chat/cancel' && options.method === 'POST') {
            // At nowMs = t0 + 65, c1 is already expired and c2 is cancelled (+1 rev -> 2), so server reports pending_count = 1 (c3 only).
            return {ok: true, headers, json: async () => ({conversation_version: {revision: 2, pending_count: 1}})};
        }
        return {ok: true, headers, json: async () => reviewConv};
    };
    w.localStorage.setItem('crystal-chat-conversation', reviewId);
    w.eval("let currentLang = 'zh', isNewSample = false, currentSampleId = null, journal = {};\n" +
        fs.readFileSync('static/js/chat.js', 'utf8'));
    await tick();

    assert.equal(timers.size, 3);
    const c1Timer = [...timers.entries()].find(([, entry]) => entry.delay === 60000);
    assert.ok(c1Timer);

    // Advance clock past c1 expiry (c1 timer still delayed), then cancel c2.
    nowMs += 65_000;
    const c2Buttons = [...el('[data-message-id="c2"]').querySelectorAll('.ai-chat-proposal-actions button')];
    c2Buttons[1].click();
    await tick();
    assert.match(el('#aiChatConversations').selectedOptions[0].textContent, /待确认 1/);

    // Now c1's delayed timer fires: c1 marks itself expired, but pending_count MUST remain 1 (not 0).
    nowMs += 1_000;
    timers.delete(c1Timer[0]);
    c1Timer[1].fn();
    assert.equal(el('[data-message-id="c1"] .ai-chat-primary').disabled, true);
    assert.match(el('#aiChatConversations').selectedOptions[0].textContent, /待确认 1/);

    // Finally c3 expires later: pending_count decrements cleanly from 1 to 0.
    const c3Timer = [...timers.entries()][0];
    assert.ok(c3Timer);
    nowMs += 1_800_000;
    timers.delete(c3Timer[0]);
    c3Timer[1].fn();
    assert.equal(el('[data-message-id="c3"] .ai-chat-primary').disabled, true);
    assert.match(el('#aiChatConversations').selectedOptions[0].textContent, /待确认 0/);
});

test('pending_count_at decrements cards expiring between SQL count and slow confirm response', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const tick = () => new Promise(resolve => setImmediate(resolve));
    const reviewId = '0'.repeat(32);
    let nowMs = 1_700_000_000_000;
    const timers = new Map();
    let nextId = 1;
    w.Date.now = () => nowMs;
    w.setTimeout = (fn, delay) => {
        const id = nextId++;
        timers.set(id, {fn, delay});
        return id;
    };
    w.clearTimeout = id => { timers.delete(id); };

    const t0 = nowMs / 1000;
    const mkCard = (id, sampleId, expiresAt) => ({
        id, role: 'assistant', content: '', state: 'pending', can_confirm: true, can_undo: false,
        proposal_expires: expiresAt,
        proposal: {operation: 'create', sample_id: sampleId, token: 'tok-' + id, diff: [{field: 'family', before: null, after: 'FeSe'}]},
    });
    const reviewConv = {
        id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-25T10:00:00',
        external_review: true, pending_count: 3, pending_count_at: t0, batch_id: 'b1', newer: null, older: null,
        messages: [
            {id: 'b1', role: 'user', content: 'S1, S2, S3', created_at: '2026-12-25T10:00:00', images: []},
            mkCard('c1', 'S1', t0 + 60),
            mkCard('c2', 'S2', t0 + 1800),
            mkCard('c3', 'S3', t0 + 1800),
        ],
    };
    let resolveConfirm;
    w.fetch = async (url, options = {}) => {
        if (url === '/api/chat/conversations') {
            const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000)});
            return {ok: true, headers, json: async () => [
                {id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-25T10:00:00', external_review: true, pending_count: 3, pending_count_at: t0},
            ]};
        }
        if (url === '/api/chat/confirm' && options.method === 'POST') {
            const countAt = nowMs / 1000; // SQL counted at t0 + 59 (before c1 expires at t0 + 60) -> pending_count = 2
            await new Promise(resolve => { resolveConfirm = resolve; });
            // Slow _sync_todo finishes at t0 + 62 (after c1 expired)
            const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000)});
            return {ok: true, headers, json: async () => ({
                id: 'S2', undo_token: 'undo-c2', todo_msg: '',
                conversation_version: {revision: 3, external_review: true, pending_count: 2, pending_count_at: countAt},
            })};
        }
        if (url.startsWith('/api/samples')) {
            return {ok: true, headers: new w.Headers(), json: async () => []};
        }
        const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000)});
        return {ok: true, headers, json: async () => reviewConv};
    };
    w.localStorage.setItem('crystal-chat-conversation', reviewId);
    w.eval("let currentLang = 'zh', isNewSample = false, currentSampleId = null, journal = {};\n" +
        "async function loadSamples() {}\n" +
        "async function loadFamilies() {}\n" +
        fs.readFileSync('static/js/chat.js', 'utf8'));
    await tick();

    const c1Timer = [...timers.entries()].find(([, entry]) => entry.delay === 60000);
    assert.ok(c1Timer);

    // At t0 + 59 (1s before c1 expires), user confirms c2. Slow _sync_todo delays response until t0 + 62.
    nowMs += 59_000;
    el('[data-message-id="c2"] .ai-chat-primary').click();
    await tick();
    nowMs += 3_000; // now t0 + 62
    resolveConfirm();
    await tick();
    await tick();
    // Server returned pending_count=2 (from t0+59) while X-Server-Epoch is t0+62.
    assert.match(el('#aiChatConversations').selectedOptions[0].textContent, /待确认 2/);

    // Delayed c1 timer now fires: c1.proposal_expires (t0+60) > pending_count_at (t0+59) -> MUST decrement to 1!
    timers.delete(c1Timer[0]);
    c1Timer[1].fn();
    assert.equal(el('[data-message-id="c1"] .ai-chat-primary').disabled, true);
    assert.match(el('#aiChatConversations').selectedOptions[0].textContent, /待确认 1/);
});

test('in-flight expiry during slow confirm and render-time expiry adjust pending_count via pending_count_at', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const tick = () => new Promise(resolve => setImmediate(resolve));
    const reviewId = '0'.repeat(32);
    let nowMs = 1_700_000_000_000;
    const timers = new Map();
    let nextId = 1;
    w.Date.now = () => nowMs;
    w.setTimeout = (fn, delay) => {
        const id = nextId++;
        timers.set(id, {fn, delay});
        return id;
    };
    w.clearTimeout = id => { timers.delete(id); };

    const t0 = nowMs / 1000;
    const mkCard = (id, sampleId, expiresAt) => ({
        id, role: 'assistant', content: '', state: 'pending', can_confirm: true, can_undo: false,
        proposal_expires: expiresAt,
        proposal: {operation: 'create', sample_id: sampleId, token: 'tok-' + id, diff: [{field: 'family', before: null, after: 'FeSe'}]},
    });
    // Render-time expiry: SQL ran at t0 (pending_count=3 including c0 expiring at t0+1), but response arrives at t0+2.
    const reviewConv = {
        id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-25T10:00:00',
        external_review: true, pending_count: 3, pending_count_at: t0, batch_id: 'b1', newer: null, older: null,
        messages: [
            {id: 'b1', role: 'user', content: 'S0, S1, S2', created_at: '2026-12-25T10:00:00', images: []},
            mkCard('c0', 'S0', t0 + 1),
            mkCard('c1', 'S1', t0 + 60),
            mkCard('c2', 'S2', t0 + 1800),
        ],
    };
    let resolveConfirm;
    nowMs += 2_000; // response arrives at t0 + 2
    w.fetch = async (url, options = {}) => {
        if (url === '/api/chat/conversations') {
            const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000)});
            return {ok: true, headers, json: async () => [
                {id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-25T10:00:00', external_review: true, pending_count: 3, pending_count_at: t0},
            ]};
        }
        if (url === '/api/chat/confirm' && options.method === 'POST') {
            const countAt = nowMs / 1000; // SQL ran at t0 + 59 -> counts c1 only (pending_count=1)
            await new Promise(resolve => { resolveConfirm = resolve; });
            const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000)});
            return {ok: true, headers, json: async () => ({
                id: 'S2', undo_token: 'undo-c2', todo_msg: '',
                conversation_version: {revision: 3, external_review: true, pending_count: 1, pending_count_at: countAt},
            })};
        }
        if (url.startsWith('/api/samples')) {
            return {ok: true, headers: new w.Headers(), json: async () => []};
        }
        const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000)});
        return {ok: true, headers, json: async () => reviewConv};
    };
    w.localStorage.setItem('crystal-chat-conversation', reviewId);
    w.eval("let currentLang = 'zh', isNewSample = false, currentSampleId = null, journal = {};\n" +
        "async function loadSamples() {}\n" +
        "async function loadFamilies() {}\n" +
        fs.readFileSync('static/js/chat.js', 'utf8'));
    await tick();

    // c0 expired between pending_count_at (t0) and render (t0+2) -> immediately disabled and pending_count drops 3 -> 2.
    assert.equal(el('[data-message-id="c0"] .ai-chat-primary').disabled, true);
    assert.match(el('#aiChatConversations').selectedOptions[0].textContent, /待确认 2/);

    // At t0 + 59, confirm c2. While request is in flight, c1 expires ON TIME at t0 + 61!
    const c1Timer = [...timers.entries()].find(([, entry]) => entry.delay === 58000);
    assert.ok(c1Timer);
    nowMs = (t0 + 59) * 1000;
    el('[data-message-id="c2"] .ai-chat-primary').click();
    await tick();

    nowMs = (t0 + 61) * 1000;
    timers.delete(c1Timer[0]);
    c1Timer[1].fn();
    assert.equal(el('[data-message-id="c1"] .ai-chat-primary').disabled, true);

    // Slow confirm response arrives at t0 + 62 with pending_count=1 (from t0+59): MUST adjust for in-flight c1 expiry -> 0!
    nowMs = (t0 + 62) * 1000;
    resolveConfirm();
    await tick();
    await tick();
    assert.match(el('#aiChatConversations').selectedOptions[0].textContent, /待确认 0/);
});

test('card expiring client-side during its own slow confirm is not double-subtracted', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const tick = () => new Promise(resolve => setImmediate(resolve));
    const reviewId = '0'.repeat(32);
    let nowMs = 1_700_000_000_000;
    const timers = new Map();
    let nextId = 1;
    w.Date.now = () => nowMs;
    w.setTimeout = (fn, delay) => {
        const id = nextId++;
        timers.set(id, {fn, delay});
        return id;
    };
    w.clearTimeout = id => { timers.delete(id); };

    const t0 = nowMs / 1000;
    const mkCard = (id, sampleId, expiresAt) => ({
        id, role: 'assistant', content: '', state: 'pending', can_confirm: true, can_undo: false,
        proposal_expires: expiresAt,
        proposal: {operation: 'create', sample_id: sampleId, token: 'tok-' + id, diff: [{field: 'family', before: null, after: 'FeSe'}]},
    });
    const reviewConv = {
        id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-25T10:00:00',
        external_review: true, pending_count: 2, pending_count_at: t0, batch_id: 'b1', newer: null, older: null,
        messages: [
            {id: 'b1', role: 'user', content: 'S1, S2', created_at: '2026-12-25T10:00:00', images: []},
            mkCard('c1', 'S1', t0 + 60),
            mkCard('c2', 'S2', t0 + 1800),
        ],
    };
    let resolveConfirm;
    w.fetch = async (url, options = {}) => {
        if (url === '/api/chat/conversations') {
            const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000)});
            return {ok: true, headers, json: async () => [
                {id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-25T10:00:00', external_review: true, pending_count: 2, pending_count_at: t0},
            ]};
        }
        if (url === '/api/chat/confirm' && options.method === 'POST') {
            const countAt = nowMs / 1000; // SQL at t0+59 saves c1 -> pending_count = 1 (c2 only)
            await new Promise(resolve => { resolveConfirm = resolve; });
            const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000)});
            return {ok: true, headers, json: async () => ({
                id: 'S1', undo_token: 'undo-c1', todo_msg: '',
                conversation_version: {revision: 3, external_review: true, pending_count: 1, pending_count_at: countAt},
            })};
        }
        if (url.startsWith('/api/samples')) {
            return {ok: true, headers: new w.Headers(), json: async () => []};
        }
        const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000)});
        return {ok: true, headers, json: async () => reviewConv};
    };
    w.localStorage.setItem('crystal-chat-conversation', reviewId);
    w.eval("let currentLang = 'zh', isNewSample = false, currentSampleId = null, journal = {};\n" +
        "async function loadSamples() {}\n" +
        "async function loadFamilies() {}\n" +
        fs.readFileSync('static/js/chat.js', 'utf8'));
    await tick();

    const c1Timer = [...timers.entries()].find(([, entry]) => entry.delay === 60000);
    assert.ok(c1Timer);
    // Confirm c1 at t0 + 59; c1's own timer fires at t0 + 61 while _sync_todo is still running!
    nowMs = (t0 + 59) * 1000;
    el('[data-message-id="c1"] .ai-chat-primary').click();
    await tick();
    nowMs = (t0 + 61) * 1000;
    timers.delete(c1Timer[0]);
    c1Timer[1].fn();

    // Confirm finishes at t0 + 62: c1 is now saved (not pending), so pending_count MUST be 1 (not 0).
    nowMs = (t0 + 62) * 1000;
    resolveConfirm();
    await tick();
    await tick();
    assert.match(el('#aiChatConversations').selectedOptions[0].textContent, /待确认 1/);
});

test('concurrent cancel from another tab triggers review page reload and prevents stale timer double-decrement', async t => {
    const w = await openEditor(t);
    const el = s => w.document.querySelector(s);
    const tick = () => new Promise(resolve => setImmediate(resolve));
    const reviewId = '0'.repeat(32);
    let nowMs = 1_700_000_000_000;
    const timers = new Map();
    let nextId = 1;
    w.Date.now = () => nowMs;
    w.setTimeout = (fn, delay) => {
        const id = nextId++;
        timers.set(id, {fn, delay});
        return id;
    };
    w.clearTimeout = id => { timers.delete(id); };

    const t0 = nowMs / 1000;
    const mkCard = (id, sampleId, expiresAt, state = 'pending', canConfirm = true) => ({
        id, role: 'assistant', content: '', state, can_confirm: canConfirm, can_undo: false,
        proposal_expires: expiresAt,
        proposal: {operation: 'create', sample_id: sampleId, token: 'tok-' + id, diff: [{field: 'family', before: null, after: 'FeSe'}]},
    });
    let serverConv = {
        id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-25T10:00:00',
        external_review: true, pending_count: 3, pending_count_at: t0, batch_id: 'b1', newer: null, older: null,
        messages: [
            {id: 'b1', role: 'user', content: 'A, B, C', created_at: '2026-12-25T10:00:00', images: []},
            mkCard('cA', 'A', t0 + 60),
            mkCard('cB', 'B', t0 + 1800),
            mkCard('cC', 'C', t0 + 1800),
        ],
    };
    let getConvCalls = 0;
    w.fetch = async (url, options = {}) => {
        const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000)});
        if (url === '/api/chat/conversations') {
            return {ok: true, headers, json: async () => [
                {id: reviewId, title: 'External API · 修改审核', revision: serverConv.revision, updated_at: serverConv.updated_at,
                 external_review: true, pending_count: serverConv.pending_count, pending_count_at: serverConv.pending_count_at},
            ]};
        }
        if (url === '/api/chat/cancel' && options.method === 'POST') {
            // Another tab ALREADY cancelled cA (rev 1 -> 2), now this tab cancels cB (rev 2 -> 3), leaving only cC!
            const countAt = nowMs / 1000;
            serverConv = {
                ...serverConv,
                revision: 3,
                pending_count: 1,
                pending_count_at: countAt,
                messages: [
                    {id: 'b1', role: 'user', content: 'A, B, C', created_at: '2026-12-25T10:00:00', images: []},
                    mkCard('cA', 'A', t0 + 60, 'cancelled', false),
                    mkCard('cB', 'B', t0 + 1800, 'cancelled', false),
                    mkCard('cC', 'C', t0 + 1800, 'pending', true),
                ],
            };
            return {ok: true, headers, json: async () => ({
                conversation_version: {revision: 3, updated_at: serverConv.updated_at, external_review: true, pending_count: 1, pending_count_at: countAt},
            })};
        }
        if (url.startsWith('/api/chat/conversations/' + reviewId)) {
            getConvCalls++;
            return {ok: true, headers, json: async () => structuredClone(serverConv)};
        }
        return {ok: true, headers, json: async () => []};
    };
    w.localStorage.setItem('crystal-chat-conversation', reviewId);
    w.eval("let currentLang = 'zh', isNewSample = false, currentSampleId = null, journal = {};\n" +
        fs.readFileSync('static/js/chat.js', 'utf8'));
    await tick();

    assert.equal(getConvCalls, 1);
    assert.equal(timers.size, 3);
    const staleATimerEntry = [...timers.entries()].find(([, entry]) => entry.delay === 60000);
    assert.ok(staleATimerEntry);

    // Cancel cB on this tab at t0 + 10: revision jumped 1 -> 3 (expected 2), so review page reloads cleanly.
    nowMs += 10_000;
    const cBButtons = [...el('[data-message-id="cB"]').querySelectorAll('.ai-chat-proposal-actions button')];
    cBButtons[1].click();
    await tick();
    await tick();
    await tick();

    // Reload happened, cA is now rendered as cancelled, stale cA timer was cleared, only cC timer remains!
    assert.equal(getConvCalls, 2);
    assert.equal(timers.size, 1);
    assert.equal(timers.has(staleATimerEntry[0]), false);
    assert.equal(el('[data-message-id="cA"] .ai-chat-primary').hidden, true);
    assert.match(el('#aiChatConversations').selectedOptions[0].textContent, /待确认 1/);

    // Even if a stale callback reference fired after cA's expiry time, pending_count MUST remain 1 (cC still pending).
    nowMs = (t0 + 65) * 1000;
    staleATimerEntry[1].fn();
    assert.match(el('#aiChatConversations').selectedOptions[0].textContent, /待确认 1/);

    // Finally cC expires: pending_count drops cleanly 1 -> 0.
    const cCTimer = [...timers.entries()][0];
    assert.ok(cCTimer);
    nowMs = (t0 + 1805) * 1000;
    timers.delete(cCTimer[0]);
    cCTimer[1].fn();
    assert.match(el('#aiChatConversations').selectedOptions[0].textContent, /待确认 0/);
});

test('sample_attachments review card previews staged files, refreshes open sample on confirm/undo, and drops links on expiry', async t => {
    const dom = new JSDOM(fs.readFileSync('templates/index.html', 'utf8'), {
        url: 'https://example.test/', runScripts: 'outside-only', pretendToBeVisual: true,
    });
    const w = dom.window;
    t.after(() => w.close());
    await new Promise(resolve => w.addEventListener('load', resolve));
    w.matchMedia = () => ({matches: false, addEventListener() {}});
    for (const file of ['markdown-it.umd.min', 'markdown-it-dollarmath.umd.min', 'katex.min']) {
        w.eval(fs.readFileSync('static/js/vendor/' + file + '.js', 'utf8'));
    }
    const el = s => w.document.querySelector(s);
    const tick = () => new Promise(resolve => setImmediate(resolve));
    const reviewId = '0'.repeat(32);
    const imgId = 'a'.repeat(32);
    const datId = 'b'.repeat(32);
    let nowMs = 1_700_000_000_000;
    const timers = new Map();
    let nextId = 1;
    w.Date.now = () => nowMs;
    w.setTimeout = (fn, delay) => {
        const id = nextId++;
        timers.set(id, {fn, delay});
        return id;
    };
    w.clearTimeout = id => { timers.delete(id); };

    const t0 = nowMs / 1000;
    let sampleState = {
        id: 'H050', target_product: 'FeSe', is_successful: 2, has_electric: 0, has_magnetic: 0,
        has_specific_heat: 0, has_xrd: 0, has_edx: 0, has_pdf: 0, growth_process: '', growth_process_en: '',
        element_ratios: [], actual_masses: [], notes: 'orig', results: '', results_en: '',
        sintering_start: '', sintering_duration: null, sintering_end: '', growth_method: '', actual_product: '',
        family: 'FeSe', parent_compound: '', dopants: null, tags: [], updated_at: '2026-12-31T10:00:00',
        photos: [], xrd_images: [], edx_images: [], data_files: [], other_files: [],
    };
    let sampleVer = '"v1"';
    const reviewConv = {
        id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-31T10:00:00',
        external_review: true, pending_count: 2, pending_count_at: t0, batch_id: 'b1', newer: null, older: null,
        messages: [
            {id: 'b1', role: 'user', content: 'H050', created_at: '2026-12-31T10:00:00', images: []},
            {
                id: 'att1', role: 'assistant', content: '', state: 'pending', can_confirm: true, can_undo: false,
                proposal_expires: t0 + 1800,
                proposal: {
                    kind: 'sample_attachments', operation: 'attach', sample_id: 'H050', token: 'tok-att1',
                    attachments: [
                        {id: imgId, key: 'p1', collection: 'photos', filename: 'crystal.png', mime: 'image/png', size: 2048, is_image: true},
                        {id: datId, key: 'o1', collection: 'other_files', filename: 'report.pdf', mime: 'application/octet-stream', size: 4096, is_image: false},
                    ],
                },
            },
            {
                id: 'att2', role: 'assistant', content: '', state: 'pending', can_confirm: true, can_undo: false,
                proposal_expires: t0 + 30,
                proposal: {
                    kind: 'sample_attachments', operation: 'attach', sample_id: 'H050', token: 'tok-att2',
                    attachments: [
                        {id: 'c'.repeat(32), key: 'p2', collection: 'photos', filename: 'expiring.png', mime: 'image/png', size: 1024, is_image: true},
                    ],
                },
            },
        ],
    };

    w.fetch = async (url, options = {}) => {
        const headers = new w.Headers({'X-Server-Epoch': String(nowMs / 1000), 'X-Sample-Version': sampleVer});
        if (url === '/api/chat/conversations') {
            return {ok: true, headers, json: async () => [{...reviewConv, messages: undefined}]};
        }
        if (url.startsWith('/api/chat/conversations/')) {
            return {ok: true, headers, json: async () => structuredClone(reviewConv)};
        }
        if (url === '/api/samples/H050') {
            return {ok: true, headers, json: async () => structuredClone(sampleState)};
        }
        if (url.startsWith('/api/samples')) {
            return {ok: true, headers, json: async () => [structuredClone(sampleState)]};
        }
        if (url === '/api/chat/confirm' && options.method === 'POST') {
            sampleState = {
                ...sampleState,
                has_pdf: 1,
                photos: [{id: 11, filename: 'crystal.png', filepath: '/uploads/H050/photos/x.png'}],
                other_files: [{id: 22, filename: 'report.pdf', filepath: '/uploads/H050/others/y.pdf'}],
            };
            sampleVer = '"v2"';
            return {ok: true, headers, json: async () => ({
                sample_id: 'H050',
                flags_set: ['has_pdf'],
                attachments: [
                    {id: imgId, collection: 'photos', attachment_id: 11},
                    {id: datId, collection: 'other_files', attachment_id: 22},
                ],
                undo_token: 'undo-att1',
                conversation_version: {revision: 3, updated_at: '2026-12-31T10:01:00', external_review: true, pending_count: 1, pending_count_at: nowMs / 1000},
            })};
        }
        if (url === '/api/chat/undo' && options.method === 'POST') {
            sampleState = {...sampleState, has_pdf: 0, photos: [], other_files: []};
            sampleVer = '"v3"';
            return {ok: true, headers, json: async () => ({
                sample_id: 'H050',
                flags_cleared: ['has_pdf'],
                conversation_version: {revision: 5, updated_at: '2026-12-31T10:02:00', external_review: true, pending_count: 1, pending_count_at: nowMs / 1000},
            })};
        }
        return {ok: true, headers, json: async () => []};
    };

    w.localStorage.setItem('crystal-chat-conversation', reviewId);
    w.eval(['app', 'markdown', 'journal', 'chat'].map(file => fs.readFileSync('static/js/' + file + '.js', 'utf8')).join('\n')
        + '\nwindow.__selectSample = selectSample; window.__notes = notesFieldInput;');
    await w.__selectSample('H050');
    // User has unsaved draft text in notes while confirming attachments.
    w.__notes.value = 'unsaved local note';
    await tick();

    // Pending card renders inline thumbnail for PNG and download link for PDF.
    const card1 = el('[data-message-id="att1"]');
    assert.ok(card1.querySelector(`img[src="/api/chat/proposal-attachments/${imgId}"]`));
    assert.ok(card1.querySelector(`a[href="/api/chat/proposal-attachments/${datId}?download=1"]`));

    // Confirm card 1 -> updates card to committed attachment URLs, refreshes open sample PDF toggle, preserves unsaved note!
    card1.querySelector('.ai-chat-primary').click();
    await tick();
    await tick();
    await tick();
    const savedCard1 = el('[data-message-id="att1"]');
    assert.ok(savedCard1.querySelector('a[href="/api/samples/H050/attachments/photos/11"]'));
    assert.ok(savedCard1.querySelector('a[href="/api/samples/H050/attachments/other_files/22"]'));
    assert.equal(el('#togglePDF').classList.contains('active'), true);
    assert.equal(w.__notes.value, 'unsaved local note');

    // Undo card 1 (two-step) -> clears has_pdf on open sample while preserving unsaved note, removes links from card.
    const undoBtn = [...savedCard1.querySelectorAll('button')].find(b => !b.hidden && b.textContent.includes('撤销'));
    undoBtn.click();
    undoBtn.click();
    await tick();
    await tick();
    await tick();
    const undoneCard1 = el('[data-message-id="att1"]');
    assert.equal(undoneCard1.querySelectorAll('a').length, 0);
    assert.equal(el('#togglePDF').classList.contains('active'), false);
    assert.equal(w.__notes.value, 'unsaved local note');

    // Card 2 expires -> removes staged <img> preview and disables confirm.
    const att2Timer = [...timers.entries()].find(([, entry]) => entry.delay === 30000);
    assert.ok(att2Timer);
    nowMs += 31_000;
    att2Timer[1].fn();
    const expiredCard2 = el('[data-message-id="att2"]');
    assert.equal(expiredCard2.querySelectorAll('img').length, 0);
    assert.equal(expiredCard2.querySelectorAll('a').length, 0);
    assert.equal(expiredCard2.querySelector('.ai-chat-primary').disabled, true);
});

test('undoing confirmed attachment preserves measurement flag pre-checked by user before confirm', async t => {
    const dom = new JSDOM(fs.readFileSync('templates/index.html', 'utf8'), {
        url: 'https://example.test/', runScripts: 'outside-only', pretendToBeVisual: true,
    });
    const w = dom.window;
    t.after(() => w.close());
    await new Promise(resolve => w.addEventListener('load', resolve));
    w.matchMedia = () => ({matches: false, addEventListener() {}});
    for (const file of ['markdown-it.umd.min', 'markdown-it-dollarmath.umd.min', 'katex.min']) {
        w.eval(fs.readFileSync('static/js/vendor/' + file + '.js', 'utf8'));
    }
    const el = s => w.document.querySelector(s);
    const tick = () => new Promise(resolve => setImmediate(resolve));
    const reviewId = '0'.repeat(32);
    const pdfId = 'd'.repeat(32);
    const t0 = 1_700_000_000;
    w.Date.now = () => t0 * 1000;

    let sampleState = {
        id: 'H051', target_product: 'FeSe', is_successful: 2, has_electric: 0, has_magnetic: 0,
        has_specific_heat: 0, has_xrd: 0, has_edx: 0, has_pdf: 0, growth_process: '', growth_process_en: '',
        element_ratios: [], actual_masses: [], notes: '', results: '', results_en: '',
        sintering_start: '', sintering_duration: null, sintering_end: '', growth_method: '', actual_product: '',
        family: 'FeSe', parent_compound: '', dopants: null, tags: [], updated_at: '2026-12-31T10:00:00',
        photos: [], xrd_images: [], edx_images: [], data_files: [], other_files: [],
    };
    let sampleVer = '"v1"';
    const reviewConv = {
        id: reviewId, title: 'External API · 修改审核', revision: 1, updated_at: '2026-12-31T10:00:00',
        external_review: true, pending_count: 1, pending_count_at: t0, batch_id: 'b1', newer: null, older: null,
        messages: [
            {id: 'b1', role: 'user', content: 'H051', created_at: '2026-12-31T10:00:00', images: []},
            {
                id: 'att-pre', role: 'assistant', content: '', state: 'pending', can_confirm: true, can_undo: false,
                proposal_expires: t0 + 1800,
                proposal: {
                    kind: 'sample_attachments', operation: 'attach', sample_id: 'H051', token: 'tok-pre',
                    attachments: [
                        {id: pdfId, key: 'o1', collection: 'other_files', filename: 'paper.pdf', mime: 'application/octet-stream', size: 1024, is_image: false},
                    ],
                },
            },
        ],
    };
    w.fetch = async (url, options = {}) => {
        const headers = new w.Headers({'X-Server-Epoch': String(t0), 'X-Sample-Version': sampleVer});
        if (url === '/api/chat/conversations') return {ok: true, headers, json: async () => [{...reviewConv, messages: undefined}]};
        if (url.startsWith('/api/chat/conversations/')) return {ok: true, headers, json: async () => structuredClone(reviewConv)};
        if (url === '/api/samples/H051') return {ok: true, headers, json: async () => structuredClone(sampleState)};
        if (url.startsWith('/api/samples')) return {ok: true, headers, json: async () => [structuredClone(sampleState)]};
        if (url === '/api/chat/confirm' && options.method === 'POST') {
            sampleState = {...sampleState, has_pdf: 1, other_files: [{id: 31, filename: 'paper.pdf', filepath: '/uploads/H051/others/p.pdf'}]};
            sampleVer = '"v2"';
            return {ok: true, headers, json: async () => ({
                sample_id: 'H051', flags_set: ['has_pdf'],
                attachments: [{id: pdfId, collection: 'other_files', attachment_id: 31}],
                undo_token: 'undo-pre',
                conversation_version: {revision: 3, updated_at: '2026-12-31T10:01:00', external_review: true, pending_count: 0, pending_count_at: t0},
            })};
        }
        if (url === '/api/chat/undo' && options.method === 'POST') {
            sampleState = {...sampleState, has_pdf: 0, other_files: []};
            sampleVer = '"v3"';
            return {ok: true, headers, json: async () => ({
                sample_id: 'H051', flags_cleared: ['has_pdf'],
                conversation_version: {revision: 5, updated_at: '2026-12-31T10:02:00', external_review: true, pending_count: 0, pending_count_at: t0},
            })};
        }
        return {ok: true, headers, json: async () => []};
    };

    w.localStorage.setItem('crystal-chat-conversation', reviewId);
    w.eval(['app', 'markdown', 'journal', 'chat'].map(file => fs.readFileSync('static/js/' + file + '.js', 'utf8')).join('\n')
        + '\nwindow.__selectSample = selectSample;');
    await w.__selectSample('H051');
    await tick();

    // User manually toggles PDF ON (unsaved draft) BEFORE confirming the PDF attachment proposal.
    el('#togglePDF').classList.add('active');
    assert.equal(el('#togglePDF').classList.contains('active'), true);

    // Confirm PDF attachment -> stays active.
    el('[data-message-id="att-pre"] .ai-chat-primary').click();
    await tick();
    await tick();
    await tick();
    assert.equal(el('#togglePDF').classList.contains('active'), true);

    // Undo PDF attachment -> MUST preserve the user's pre-checked PDF toggle!
    const undoBtn = [...el('[data-message-id="att-pre"]').querySelectorAll('button')].find(b => !b.hidden && b.textContent.includes('撤销'));
    undoBtn.click();
    undoBtn.click();
    await tick();
    await tick();
    await tick();
    assert.equal(el('#togglePDF').classList.contains('active'), true);
});

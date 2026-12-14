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
    w.eval(fs.readFileSync('static/js/app.js', 'utf8') +
        '\nwindow.editor = {selectSample, uploadFiles, saveSample, moveEdx, field: sampleIdInput, notes: notesFieldInput};');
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

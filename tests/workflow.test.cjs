// From the repository root, run with node --test tests/workflow.test.cjs (requires jsdom).
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { JSDOM } = require('jsdom');

test('out-of-order selection, attachment refresh and draft version', async t => {
    const dom = new JSDOM(fs.readFileSync('templates/index.html', 'utf8'), {
        url: 'https://example.test/', runScripts: 'outside-only', pretendToBeVisual: true,
    });
    const w = dom.window;
    t.after(() => w.close());
    await new Promise(resolve => w.addEventListener('load', resolve));
    w.updateChatContext = () => {};
    w.eval(fs.readFileSync('static/js/app.js', 'utf8') +
        '\nwindow.editor = {selectSample, uploadFiles, saveSample, field: sampleIdInput, notes: notesFieldInput};');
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

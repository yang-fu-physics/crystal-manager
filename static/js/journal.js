translations.zh.journal = {
    scrollSync: '同步滚动',
    insertImage: '插入图片', imageAlt: '图片说明', imageHint: '可粘贴图片，保存后上传',
    imageLimit: '每次最多新增 8 张静态 PNG、JPEG 或 WebP 图片，每张不超过 12 MB、1200 万像素',
    imageError: '研究记录图片无效或不可用，请检查格式和大小',
    card: {saved: '研究记录已保存，30 分钟内可撤销。', undone: '已撤销，历史版本已保留。',
        uncertain: '请重新打开研究记录核对保存状态。', undoUncertain: '请重新打开研究记录核对撤销状态。'},
    create: '新建研究记录', replace: '局部替换', append: '追加研究记录', rewrite: '替换全文', undo: '确认撤销「{0}」的研究记录修改？',
    export: '导出 MD', missingFamily: '找不到该体系或版本，请先保存样品的体系名称或刷新。', mergeConflict: '样品数或研究记录已变化，请重新确认。',
    title: '体系研究记录', back: '← 返回研究记录', open: '查看记录', empty: '还没有研究记录，点击编辑开始记录。',
    history: '版本历史', manual: '手动', ai: 'AI', merge: '合并', restore: '恢复', restored: '恢复自', merged: '合并自',
    full: '全文预览', compare: '与当前对比', current: '当前', restoreBtn: '恢复此版本', same: '正文相同',
    restoreAsk: '将此版本的正文恢复为新的当前版本？已有历史都会保留。',
    delete: '删除记录', deleteAsk: '确定永久删除「{0}」的研究记录及全部历史版本？',
    mergeWarning: '两个体系都有研究记录，将保留双方历史并将来源正文追加在目标正文后。',
    edit: '编辑', source: '源码', split: '分栏', preview: '预览', toc: '本页目录', missing: '未找到该样品',
    hint: 'Markdown · 使用 [[样品编号]] 引用样品', discard: '有未保存的修改，确定放弃并离开？',
    finish: '请先保存或取消研究记录的编辑。', conflict: '记录已变化，请复制需要保留的草稿，重新打开后再编辑并重新插入未保存的图片。',
    historyConflict: '研究记录已变化，请重新打开记录再对比或恢复版本。',
    deleteConflict: '研究记录已变化，请查看最新内容后再确认删除。', hasSamples: '该体系已有样品，无法删除研究记录。',
    total: '共 {0} 个样品', undecided: '未判定', success: '已成功', pending: '待定 / 进行中',
    more: '展开全部 ({0})', less: '收起', noMatch: '该筛选下暂无非失败样品', filter: '掺杂筛选',
    counts: '共掺样品按元素分别计数', saved: '记录已保存', failed: '研究记录操作失败', changes: '旧版 → 当前',
    tooLong: '研究记录最多 100,000 字符', version: '版本', modified: '草稿未保存'
};
translations.en.journal = {
    scrollSync: 'Sync scrolling',
    insertImage: 'Insert image', imageAlt: 'Image caption', imageHint: 'Paste images here. Upload on save.',
    imageLimit: 'Add up to 8 still PNG, JPEG or WebP images per save, up to 12 MB and 12 MP each',
    imageError: 'Journal image unavailable. Check the format and size.',
    card: {saved: 'Journal saved. Undo is available for 30 minutes.', undone: 'Save undone. Version history preserved.',
        uncertain: 'Reopen the journal to verify the save.', undoUncertain: 'Reopen the journal to verify the undo.'},
    create: 'Create journal', replace: 'Replace excerpt', append: 'Append to journal', rewrite: 'Replace journal',
    undo: 'Undo this journal edit for “{0}”?',
    export: 'Export MD', missingFamily: 'Family or version not found. Save the sample family or refresh.',
    mergeConflict: 'The sample count or journal changed. Review the operation again.', title: 'Family journal', back: '← Back to journal', open: 'View journal', empty: 'No entries yet. Choose Edit to start writing.',
    history: 'Version history', manual: 'Manual', ai: 'AI', merge: 'Merge', restore: 'Restore', restored: 'Restored from', merged: 'Merged from',
    full: 'Preview', compare: 'Compare with current', current: 'Current', restoreBtn: 'Restore version', same: 'Identical text',
    restoreAsk: 'Restore this text as a new version? All existing versions will be kept.',
    delete: 'Delete journal', deleteAsk: 'Permanently delete the journal for “{0}” and all its versions?',
    mergeWarning: 'Both journals have entries. Source text will follow the target text. Both histories will be kept.',
    edit: 'Edit', source: 'Source', split: 'Split', preview: 'Preview', toc: 'Contents', missing: 'Sample not found',
    hint: 'Markdown · Link a sample with [[sample ID]]', discard: 'Discard unsaved changes and leave?',
    finish: 'Save or cancel the journal edit first.', conflict: 'The journal changed. Copy your draft before reopening. Reinsert unsaved images.',
    historyConflict: 'The journal changed. Reopen it before comparing or restoring versions.',
    deleteConflict: 'The journal changed. Review the latest content before deleting it.',
    hasSamples: 'This family now has samples. Its journal cannot be deleted.',
    total: '{0} samples', undecided: 'Undecided', success: 'Successful', pending: 'Pending / ongoing',
    more: 'Show all ({0})', less: 'Collapse', noMatch: 'No non-failed samples match this filter', filter: 'Dopants',
    counts: 'Co-doped samples count once per element', saved: 'Journal saved', failed: 'Journal request failed',
    changes: 'Past → current', tooLong: 'Journals are limited to 100,000 characters', version: 'Version', modified: 'Unsaved draft'
};

function lineDiff(lines) {
    const diff = document.createElement('div');
    diff.className = 'journal-diff';
    if (!lines.length) diff.textContent = t('journal.same');
    for (const line of lines) {
        const row = document.createElement('div');
        row.className = ({'+': 'added', '-': 'removed', '@': 'range'})[line[0]] || '';
        row.textContent = line;
        diff.append(row);
    }
    return diff;
}

const journal = (() => {
    const byId = id => document.getElementById(id);
    const j = (key, ...args) => t('journal.' + key, ...args);
    const panel = byId('mainPanel'), page = byId('journal'), drawer = byId('journalHistory');
    const link = byId('journalLink'), back = byId('journalBack'), sampleButton = byId('sampleJournal');
    const mobile = window.matchMedia('(max-width: 768px)');
    let doc = null, draft = null, saving = false, sampleEdits = 0;
    let lastFamily = '', lastTop = 0, tab = 'source', renderedCatalog;
    let linked = localStorage.getItem('journalScrollSync') !== 'off';
    const expanded = new Set();
    const images = new Map();
    const journalMarkdown = Object.create(safeMarkdown);
    journalMarkdown.validateLink = url => journalImagePath.test(url) || safeMarkdown.validateLink(url);

    function clearImages() {
        for (const {url} of images.values()) URL.revokeObjectURL(url);
        images.clear();
    }

    function button(text, click, className = 'btn-outline') {
        const el = document.createElement('button');
        el.type = 'button';
        el.className = className;
        el.textContent = text;
        el.onclick = click;
        return el;
    }

    function sampleLink() {
        sampleButton.hidden = !familyInput.value.trim();
    }
    familyInput.addEventListener('input', sampleLink);
    sampleForm.addEventListener('input', () => { sampleEdits++; });
    sampleForm.addEventListener('click', event => {
        if (event.target.closest('.chip-box button, .toggle-btn, #undoped, #btnNow, #addElementBtn, .element-row-del')) sampleEdits++;
    });

    const dirty = () => draft !== null && draft !== doc.content;
    function canLeave() {
        return !saving && (!dirty() || confirm(j('discard')));
    }
    window.addEventListener('beforeunload', e => {
        if (dirty() || saving) {
            e.preventDefault();
            e.returnValue = true;
        }
    });

    function leaveForSample() {
        if (!doc) return;
        lastFamily = doc.family;
        lastTop = panel.scrollTop;
        clearImages();
        doc = draft = null;
        page.hidden = true;
        page.replaceChildren();
        back.hidden = false;
        link.classList.remove('selected');
        if (drawer.open) drawer.close();
    }

    function errorMessage(message) {
        if (message.includes('图片')) return currentLang === 'zh' ? message : j('imageError');
        if (message.includes('100,000')) return j('tooLong');
        if (message.includes('不存在') || message.includes('未找到')) return j('missingFamily');
        return currentLang === 'zh' ? message : j('failed');
    }
    function referencedImages(content) {
        return new Set([...content.matchAll(/\/api\/family-note\/images\/([0-9a-f]{32})(?![0-9a-f])/g)].map(m => m[1]));
    }
    async function request(url, options, conflict = 'historyConflict') {
        const res = await apiFetch(url, options);
        if (res.status === 204) return true;
        if (res.status === 413) throw new Error(j('imageLimit'));
        if (!res.ok && res.headers && !res.headers.get('Content-Type')?.toLowerCase().includes('json')) {
            throw new Error(j('failed') + ' (HTTP ' + res.status + ')');
        }
        const data = await res.json();
        if (res.status === 409) {
            const key = data.error.includes('没有样品') ? 'hasSamples' : conflict;
            throw Object.assign(new Error(j(key)), {status: res.status});
        }
        if (!res.ok) throw new Error(errorMessage(data.error));
        return data;
    }
    function report(error) {
        if (drawer.open) drawer.querySelector('[role=alert]').textContent = error.message;
        else if (familyDialog.open) familyDialog.querySelector('[role=alert]').textContent = error.message;
        else showToast(error.message, 'error');
    }
    async function families() {
        try { return await request('/api/families'); }
        catch (error) { report(error); }
    }
    const url = name => '/api/family-note?name=' + encodeURIComponent(name);
    function management(row, name, count, version) {
        row.append(button((version ? '● ' : '') + j('open'), () => open(name)));
        if (count) return;
        row.append(button(j('delete'), async () => {
            if (!allowManagement(name) || !confirm(j('deleteAsk', name))) return;
            try {
                await request(url(name), {method: 'DELETE', headers: {'If-Match': '"' + version + '"'}}, 'deleteConflict');
                if (doc?.family === name) {
                    leaveForSample();
                    emptyState.style.display = 'flex';
                    updateChatContext();
                }
                if (lastFamily === name) back.hidden = true;
                await manageFamilies();
            } catch (error) {
                if (error.status === 409 && familyDialog.open) await manageFamilies({message: error.message});
                else report(error);
            }
        }, 'btn-danger'));
    }
    function allowManagement(source, target) {
        if (draft === null || ![source, target].includes(doc.family)) return true;
        showToast(j('finish'), 'warning');
        familyDialog.querySelector('[role=alert]').textContent = j('finish');
        return false;
    }
    function renamed(source, target) {
        if (lastFamily === source) lastFamily = target;
        if (doc && [source, target].includes(doc.family)) open(target);
    }
    async function open(name, top = 0) {
        if (doc?.family === name && draft !== null) {
            if (familyDialog.open) familyDialog.close();
            if (isFullscreenList()) fullscreenListBtn.click();
            closeSidebar();
            return;
        }
        if (!canLeave()) return;
        if (!doc && sampleForm.style.display !== 'none' && (isNewSample || sampleEdits) && !confirm(j('discard'))) return;
        const edits = sampleEdits;
        const id = ++selectionRequest;
        try {
            const next = await request(url(name));
            if (id !== selectionRequest || edits !== sampleEdits || saving) return;
            if (familyDialog.open) familyDialog.close();
            if (isFullscreenList()) fullscreenListBtn.click();
            closeSidebar();
            if (name !== lastFamily && name !== doc?.family) expanded.clear();
            currentSampleId = originalData = sampleETag = null;
            isEditing = isNewSample = false;
            sampleEdits = 0;
            autoPhase = false;
            sampleForm.style.display = emptyState.style.display = 'none';
            page.hidden = false;
            back.hidden = true;
            clearImages();
            doc = next;
            draft = null;
            if (familyFilter !== name) {
                familyFilter = name;
                parentFilter = '';
                dopantFilter = '';
            }
            highlightActive(null);
            render();
            panel.scrollTop = top;
            updateChatContext();
            await loadSampleList(searchInput.value, true);
        } catch (error) { report(error); }
    }
    back.onclick = () => open(lastFamily, lastTop);
    link.onclick = () => open(familyFilter, familyFilter === lastFamily ? lastTop : 0);
    sampleButton.onclick = () => open(familyInput.value.trim(), familyInput.value.trim() === lastFamily ? lastTop : 0);

    function filters() {
        link.hidden = !familyFilter || familyFilter === 'unclassified';
        link.classList.toggle('selected', doc?.family === familyFilter);
        if (doc && draft === null) {
            const top = panel.scrollTop;
            if (renderedCatalog !== catalog) render();
            else overview();
            panel.scrollTop = top;
        }
    }
    mobile.addEventListener('change', filters);

    function overview() {
        const box = byId('journalOverview');
        const all = catalog.filter(s => s.family === doc.family);
        const active = doc.family === familyFilter ? dopantFilter : '';
        const parent = doc.family === familyFilter ? parentFilter : '';
        const scoped = all.filter(s => matchesParent(s, parent));
        const visible = scoped.filter(s => s.is_successful !== 0 && matchesDopant(s, active))
            .sort((a, b) => (b.sintering_start || b.created_at || '').localeCompare(a.sintering_start || a.created_at || '')
                || (b.created_at || '').localeCompare(a.created_at || ''));
        const success = all.filter(s => s.is_successful === 1).length;
        const fail = all.filter(s => s.is_successful === 0).length;
        box.innerHTML = '<strong>' + [j('total', all.length), getExportStatusLabel(1) + ' ' + success,
            j('undecided') + ' ' + (all.length - success - fail), getExportStatusLabel(0) + ' ' + fail].join(' · ') + '</strong>';
        if (!all.length) return;
        function addFilters(type, options, selected, label) {
            const filters = document.createElement('div');
            filters.className = 'journal-row journal-filters';
            filters.innerHTML = '<small>' + label + '</small>';
            for (const [key, count] of options) {
                const chip = button(filterLabel(key, type) + ' ' + count, () => {
                    if (familyFilter !== doc.family) {
                        familyFilter = doc.family;
                        parentFilter = dopantFilter = '';
                    }
                    if (type === 'parent') parentFilter = key === parentFilter ? '' : key;
                    else dopantFilter = key === dopantFilter ? '' : key;
                    expanded.clear();
                    loadSampleList(searchInput.value);
                }, 'journal-chip');
                chip.setAttribute('aria-pressed', selected === key);
                filters.append(chip);
            }
            box.append(filters);
            return filters;
        }
        if (hasParents(all, doc.family)) {
            addFilters('parent', familyOptions(all, 'parent_compound'), parent, classificationText('parent'));
        }
        const filters = addFilters('dopant', dopantOptions(scoped), active, j('filter'));
        const explanation = document.createElement('small');
        explanation.textContent = j('counts');
        filters.append(explanation);
        const limit = mobile.matches ? 4 : 6;
        for (const key of ['success', 'pending']) {
            const items = visible.filter(s => (s.is_successful === 1) === (key === 'success'));
            if (!items.length) continue;
            const row = document.createElement('div');
            row.className = 'journal-row';
            row.innerHTML = '<small>' + j(key) + '</small>';
            for (const s of expanded.has(key) ? items : items.slice(0, limit)) {
                const chip = button('', () => selectSample(s.id), 'journal-chip');
                const dot = document.createElement('span');
                dot.className = 'status-dot ' + (['', 'success', 'pending', 'growing', 'done'][s.is_successful] || 'pending');
                const label = document.createElement('span');
                label.textContent = s.id + (s.target_product ? ' · ' + s.target_product : '');
                chip.append(dot, label);
                chip.title = [getExportStatusLabel(s.is_successful ?? 2), t('form.fields.actualProduct') + ' · ' + (s.actual_product || '—'),
                    t('form.fields.growthMethod') + ' · ' + (s.growth_method || '—')].join('\n');
                row.append(chip);
            }
            if (items.length > limit) row.append(button(expanded.has(key) ? j('less') : j('more', items.length), () => {
                if (expanded.has(key)) expanded.delete(key);
                else expanded.add(key);
                overview();
            }, 'journal-more'));
            box.append(row);
        }
        if (!visible.length && all.length) {
            const hint = document.createElement('p');
            hint.textContent = j('noMatch');
            box.append(hint);
        }
    }

    function markdown(el, content, markLines = false) {
        const env = {journalImages: images};
        const tokens = journalMarkdown.parse(content, env);
        if (markLines) {
            for (const token of tokens) {
                if (token.map && !token.hidden && token.nesting === 1) {
                    token.attrSet('data-source-line', String(token.map[0]));
                }
            }
        }
        el.innerHTML = journalMarkdown.renderer.render(tokens, journalMarkdown.options, env);
        for (const li of el.querySelectorAll('li')) {
            const node = (li.querySelector(':scope > p:first-child') || li).firstChild;
            if (node?.nodeType !== Node.TEXT_NODE || !/^\[[ xX]\] /.test(node.data)) continue;
            const cb = document.createElement('input');
            cb.type = 'checkbox';
            cb.disabled = true;
            cb.checked = node.data[1] !== ' ';
            node.data = node.data.slice(4);
            node.before(cb);
            li.classList.add('journal-task');
        }
        const samples = new Map(catalog.map(s => [s.id, s]));
        const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
        const nodes = [];
        while (walker.nextNode()) {
            const n = walker.currentNode;
            if (n.data.includes('[[') && !n.parentElement.closest('code, pre, math, a')) nodes.push(n);
        }
        for (const node of nodes) {
            const parts = node.data.split(/\[\[([^\]\[\r\n]{1,120})\]\]/gu);
            node.replaceWith(...parts.map((part, i) => {
                if (i % 2 === 0) return part;
                const s = samples.get(part);
                const ref = button(part, () => selectSample(part), 'journal-ref');
                ref.disabled = !s;
                ref.title = s ? [s.target_product, getExportStatusLabel(s.is_successful)].filter(Boolean).join(' · ') : j('missing');
                return ref;
            }));
        }
        for (const table of el.querySelectorAll('table')) {
            const wrap = document.createElement('div');
            wrap.className = 'journal-table';
            table.replaceWith(wrap);
            wrap.append(table);
        }
    }

    // Measure wrapped source lines with the same font, padding and available width as the textarea.
    function scrollAnchors(input, preview) {
        const sourceMax = input.scrollHeight - input.clientHeight;
        const previewMax = preview.scrollHeight - preview.clientHeight;
        const points = [[0, 0]];
        if (sourceMax <= 0 || previewMax <= 0) return points;
        const mirror = document.createElement('div');
        mirror.className = 'journal-measure';
        mirror.style.width = input.clientWidth + 'px';
        const style = getComputedStyle(input);
        mirror.style.fontSize = style.fontSize;
        mirror.style.lineHeight = style.lineHeight;
        const lines = input.value.split('\n');
        const marks = [];
        let next = 0;
        for (const block of preview.querySelectorAll('[data-source-line]')) {
            const line = Number(block.dataset.sourceLine);
            if (line < next) continue;
            if (line > next) mirror.append(lines.slice(next, line).join('\n') + '\n');
            const marker = document.createElement('span');
            mirror.append(marker, lines[line], '\n');
            marks.push([marker, block]);
            next = line + 1;
        }
        input.parentNode.append(mirror);
        const top = mirror.getBoundingClientRect().top;
        const offset = preview.scrollTop - preview.getBoundingClientRect().top;
        for (const [marker, block] of marks) {
            const x = marker.getBoundingClientRect().top - top;
            const y = block.getBoundingClientRect().top + offset;
            const last = points[points.length - 1];
            if (x > last[0] && y > last[1] && x < sourceMax && y < previewMax) points.push([x, y]);
        }
        mirror.remove();
        points.push([sourceMax, previewMax]);
        return points;
    }

    function linkScroll(input, preview) {
        let anchors, frame, leader = input;
        const applied = new Map();
        function follow() {
            frame = null;
            if (!linked || tab !== 'split' || !input.isConnected) return;
            anchors ??= scrollAnchors(input, preview);
            if (anchors.length < 2) return;
            const from = leader === input ? 0 : 1, to = 1 - from;
            const other = leader === input ? preview : input;
            const pos = Math.max(0, leader.scrollTop);
            let i = 1;
            while (i < anchors.length - 1 && anchors[i][from] < pos) i++;
            const lo = anchors[i - 1], hi = anchors[i];
            const ratio = (pos - lo[from]) / (hi[from] - lo[from]);
            other.scrollTop = lo[to] + ratio * (hi[to] - lo[to]);
            applied.set(other, other.scrollTop);
        }
        function refresh() {
            anchors = null;
            if (!frame) frame = requestAnimationFrame(follow);
        }
        for (const pane of [input, preview]) {
            pane.addEventListener('keydown', event => {
                if (!linked || tab !== 'split' || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
                if (event.key !== 'PageDown' && event.key !== 'PageUp') return;
                // Native textarea paging starts from the caret, which can be far outside the viewport.
                event.preventDefault();
                pane.scrollTop += (event.key === 'PageDown' ? 1 : -1) * pane.clientHeight * 0.9;
            });
            pane.addEventListener('scroll', () => {
                // Ignore the scroll event generated by our own assignment, even after rounding.
                const expected = applied.get(pane);
                applied.delete(pane);
                if (pane.scrollTop === expected || !linked || tab !== 'split') return;
                leader = pane;
                if (!frame) frame = requestAnimationFrame(follow);
            });
        }
        preview.addEventListener('load', refresh, true);
        if (window.ResizeObserver) {
            const observer = new ResizeObserver(refresh);
            observer.observe(input);
            observer.observe(preview);
        }
        return () => {
            leader = input;
            refresh();
        };
    }

    async function save(data) {
        if (saving) return;
        selectionRequest++;
        saving = true;
        const input = byId('journalText');
        const add = byId('journalAddImage');
        if (add) add.disabled = true;
        if (input) input.readOnly = true;
        try {
            const headers = {'If-Match': '"' + doc.version + '"'};
            let body;
            const references = referencedImages(data.content || '');
            const added = [...images].filter(([id]) => references.has(id));
            if (added.length) {
                body = new FormData();
                body.append('content', data.content);
                for (const [id, {file}] of added) body.append(id, file, id);
            } else {
                headers['Content-Type'] = 'application/json';
                body = JSON.stringify(data);
            }
            const next = await request(url(doc.family), {method: 'PUT', headers, body},
                'restore' in data ? 'historyConflict' : 'conflict');
            if (drawer.open) drawer.close();
            clearImages();
            doc = next;
            draft = null;
            render();
            showToast(j('saved'), 'success');
        } catch (error) { report(error); }
        finally {
            saving = false;
            if (input) input.readOnly = false;
            if (add) add.disabled = false;
        }
    }
    function render() {
        page.innerHTML = '<div class="journal-head"><h2></h2><div></div></div>';
        page.querySelector('h2').textContent = doc.family + ' · ' + j('title');
        const actions = page.querySelector('.journal-head div');
        const paper = document.createElement('div');
        paper.className = 'journal-paper';
        if (draft !== null) {
            const cancel = button(t('exportSelection.cancel'), () => {
                if (!canLeave()) return;
                clearImages();
                draft = null;
                render();
            });
            const submit = button(t('form.saveBtn'), () => save({content: draft}), 'btn-primary');
            actions.append(cancel, submit);
            paper.innerHTML = '<div class="journal-tabs"></div><div class="journal-workspace">' +
                '<textarea id="journalText" spellcheck="false"></textarea><article class="journal-md"></article></div><small></small>';
            page.append(paper);
            const input = byId('journalText'), preview = paper.querySelector('article');
            input.setAttribute('aria-label', j('source'));
            preview.tabIndex = 0;
            preview.setAttribute('aria-label', j('preview'));
            input.value = draft;
            input.setSelectionRange(0, 0);
            const tabs = paper.querySelector('.journal-tabs');
            const align = linkScroll(input, preview);
            const scrollButton = button(j('scrollSync'), () => {
                linked = !linked;
                localStorage.setItem('journalScrollSync', linked ? 'on' : 'off');
                scrollButton.setAttribute('aria-pressed', linked);
                if (linked) align();
            }, 'journal-chip');
            scrollButton.id = 'journalScrollSync';
            scrollButton.setAttribute('aria-pressed', linked);
            function sync() {
                draft = input.value;
                const len = [...draft].length;
                submit.disabled = !dirty() || len > 100000;
                paper.querySelector('small').textContent = len > 100000 ? j('tooLong') :
                    len + ' / 100,000　' + (dirty() ? j('modified') : '');
                if (!preview.hidden) markdown(preview, draft, tab === 'split');
                if (tab === 'split' && linked) align();
            }
            function choose(mode) {
                tab = mode;
                input.hidden = mode === 'preview';
                preview.hidden = mode === 'source';
                scrollButton.hidden = mode !== 'split';
                for (const b of tabs.querySelectorAll('[data-mode]')) b.setAttribute('aria-pressed', b.dataset.mode === mode);
                sync();
            }
            for (const mode of ['source', 'split', 'preview']) {
                const b = button(j(mode), () => choose(mode), 'journal-chip');
                b.dataset.mode = mode;
                tabs.append(b);
            }
            const picker = document.createElement('input');
            picker.type = 'file';
            picker.multiple = true;
            picker.accept = 'image/png,image/jpeg,image/webp';
            picker.hidden = true;
            const add = button(j('insertImage'), () => picker.click(), 'journal-chip');
            add.id = 'journalAddImage';
            add.title = j('imageLimit');
            tabs.append(scrollButton, add, picker, j('imageHint'));
            input.placeholder = j('hint');
            function insert(files) {
                if (saving || !files.length) return;
                const references = referencedImages(input.value);
                const retained = [...images.keys()].filter(id => references.has(id));
                if (files.length + retained.length > 8 || files.some(f =>
                    !picker.accept.split(',').includes(f.type) || f.size > 12 * 1024 * 1024)) {
                    showToast(j('imageLimit'), 'warning');
                    return;
                }
                for (const [id, image] of images) {
                    if (!retained.includes(id)) {
                        URL.revokeObjectURL(image.url);
                        images.delete(id);
                    }
                }
                const refs = files.map(file => {
                    const id = Array.from(crypto.getRandomValues(new Uint8Array(16)),
                        n => n.toString(16).padStart(2, '0')).join('');
                    images.set(id, {file, url: URL.createObjectURL(file)});
                    return `![${j('imageAlt')}](/api/family-note/images/${id})`;
                });
                input.setRangeText(refs.join('\n\n'), input.selectionStart, input.selectionEnd, 'end');
                input.dispatchEvent(new Event('input', {bubbles: true}));
                if (!input.hidden) input.focus();
            }
            picker.onchange = () => {
                insert([...picker.files]);
                picker.value = '';
            };
            input.onpaste = event => {
                const files = [...(event.clipboardData?.files || [])].filter(f => f.type.startsWith('image/'));
                if (!files.length) return;
                event.preventDefault();
                insert(files);
            };
            input.oninput = () => {
                // A pending navigation was confirmed for the previous draft only.
                selectionRequest++;
                sync();
            };
            input.onkeydown = e => {
                if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
                    e.preventDefault();
                    submit.click();
                }
            };
            choose(tab);
            return;
        }
        renderedCatalog = catalog;
        const download = button(j('export'), () => {
            const file = document.createElement('a');
            file.download = doc.family.replace(/[\\/:*?"<>|]/g, '_') + '.md';
            file.href = URL.createObjectURL(new Blob([doc.content], {type: 'text/markdown;charset=utf-8'}));
            file.click();
            setTimeout(() => URL.revokeObjectURL(file.href), 1000);
        });
        download.disabled = !doc.content;
        const history = button(j('history'), showHistory);
        history.disabled = !doc.id;
        actions.append(history, download, button(j('edit'), () => {
            draft = doc.content;
            tab = panel.clientWidth > 820 ? 'split' : 'source';
            render();
            panel.scrollTop = 0;
        }, 'btn-primary'));
        const box = document.createElement('section');
        box.id = 'journalOverview';
        page.append(box, paper);
        overview();
        paper.classList.add('journal-read');
        const article = document.createElement('article');
        article.className = 'journal-md';
        paper.append(article);
        if (doc.content) markdown(article, doc.content);
        else article.textContent = j('empty');
        const headings = article.querySelectorAll('h2');
        if (headings.length) {
            const toc = document.createElement('nav');
            toc.innerHTML = '<strong>' + j('toc') + '</strong>';
            for (const h of headings) toc.append(button(h.textContent, () => h.scrollIntoView(), 'journal-more'));
            paper.append(toc);
        }
        if (doc.id) {
            const meta = document.createElement('small');
            meta.textContent = formatDate(doc.created_at) + ' · ' + j(doc.source);
            article.append(meta);
        }
    }

    function description(v) {
        const label = [formatDate(v.created_at), j(v.source)];
        if (v.origin !== doc.family) label.push(v.origin);
        if (v.source === 'restore' && v.summary) label.push(j('restored'), formatDate(v.summary));
        if (v.source === 'merge') label.push(j('merged'), v.summary);
        if (v.source === 'ai') label.push(j(v.summary));
        if (v.id === doc.id) label.push(j('current'));
        return label.join(' · ');
    }
    async function showHistory() {
        const active = doc;
        let selected, compare = false;
        drawer.innerHTML = '<div class="journal-head"><h3 id="journalHistoryTitle"></h3></div>' +
            '<div class="journal-versions"></div><div class="journal-tabs"></div><div role="alert"></div>' +
            '<article class="journal-md"></article>';
        byId('journalHistoryTitle').textContent = j('history') + ' · ' + doc.family;
        drawer.firstChild.append(button(t('exportSelection.close'), () => drawer.close()));
        drawer.showModal();
        const list = drawer.querySelector('.journal-versions'), tabs = drawer.querySelector('.journal-tabs');
        const article = drawer.querySelector('article');
        const full = button(j('full'), () => display(false), 'journal-chip');
        const diff = button(j('compare'), () => display(true), 'journal-chip');
        const restore = button(j('restoreBtn'), () => {
            if (confirm(j('restoreAsk'))) save({restore: selected.id});
        }, 'btn-primary');
        function display(showDiff) {
            compare = showDiff;
            full.setAttribute('aria-pressed', !compare);
            diff.setAttribute('aria-pressed', compare);
            restore.disabled = selected.content === doc.content;
            if (compare) article.replaceChildren(j('changes'), lineDiff(selected.diff));
            else markdown(article, selected.content);
        }
        const path = '/api/family-note/history?name=' + encodeURIComponent(doc.family);
        try {
            const entries = await request(path);
            if (!list.isConnected || !drawer.open || active !== doc) return;
            for (const v of entries) {
                const b = button(description(v), async () => {
                    for (const item of list.children) item.setAttribute('aria-pressed', item === b);
                    tabs.replaceChildren();
                    article.replaceChildren();
                    drawer.querySelector('[role=alert]').textContent = '';
                    const isSelected = () => list.isConnected && drawer.open && b.getAttribute('aria-pressed') === 'true' && active === doc;
                    try {
                        const entry = await request(path + '&id=' + v.id, {headers: {'If-Match': '"' + active.version + '"'}});
                        if (!isSelected()) return;
                        selected = entry;
                        tabs.append(full, diff, restore);
                        display(compare);
                    } catch (e) {
                        if (isSelected()) report(e);
                    }
                }, 'journal-chip');
                list.append(b);
            }
            list.firstChild?.click();
        } catch (e) { report(e); }
    }
    return {errorMessage, filters, management, sampleLink, families, renamed, allowManagement, canLeave, leaveForSample,
        language() { if (doc) render(); },
        resetSample() { sampleEdits = 0; },
        allowAI(name) {
            if (doc?.family !== name || draft === null) return true;
            showToast(j('finish'), 'warning');
            return false;
        },
        updated(note) {
            if (doc?.family !== note.family || draft !== null) return;
            const top = panel.scrollTop;
            doc = note;
            render();
            panel.scrollTop = top;
        },
        get family() { return doc?.family; }
    };
})();

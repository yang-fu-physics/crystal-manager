const chatCopy = {
    zh: {
        review: '外部 AI · 修改审核', reviewHint: '按批次逐卡审核。新提交不会替代旧方案，待确认卡片有效期 30 分钟。',
        older: '更早批次', newer: '较新批次', latest: '最新批次', pendingCount: '待确认',
        title: 'AI 样品助手', close: '收起助手', history: '聊天记录',
        resize: '调整助手宽度（方向键调节，双击恢复默认）',
        notice: '支持上传、粘贴和读取已存图片；每个样品分别确认保存。',
        inputLabel: '告诉助手要查找或修改什么', placeholder: '例如：把当前样品的烧制耗时改为 72 小时',
        reset: '新建会话', sessions: '历史会话（已登录设备共享）', refresh: '刷新会话',
        delete: '删除', deleteConversation: '删除当前会话', deleting: '正在删除会话…',
        deleteConfirm: '确定删除此会话？所有已登录设备都会失去这段聊天记录、聊天上传图片及确认／撤销卡片。已保存的样品和样品附件会保留。此操作不能在界面撤销。',
        loading: '正在加载会话…', expired: '方案已过期，请重新提出要求。',
        undoExpired: '已保存，撤销期限已过。', processing: '操作处理中；若结果未确认，请重新加载并核对样品。',
        send: '发送', stop: '停止', stopped: '已停止生成，草稿已恢复。',
        attach: '添加图片', removeImage: '移除图片', imagePrompt: '请解读这些图片。',
        imageHint: '可粘贴图片；最多 10 张，每张 20 MiB，请求总计 100 MiB。图片随会话保存，不会自动加入样品附件。',
        imageLimit: '每次最多添加 10 张图片。', imageSize: '每张图片不能超过 20 MiB。',
        imageType: '支持 PNG、JPG、WebP、GIF、BMP、TIF 和 TIFF 图片。',
        keyHint: 'Enter 发送 · Shift + Enter 换行',
        context: '当前样品：', none: '未选择', draft: '新建草稿（尚未保存）',
        welcome: '可以上传或粘贴图片，解读已保存的照片、EDX 或 XRD 图片，检索、比较样品，并批量新建或修改制度、时间和比例。每次最多 10 个编号，每个样品分别核对、确认及撤销。',
        examples: ['列出最近的样品', '解读当前样品的 EDX 图片', '将 CG-001、CG-002 的烧制耗时改为 72 小时'],
        user: '你', assistant: '助手', thinking: '正在读取样品并生成回复…', saving: '正在保存已确认的变更…',
        create: '待确认：新建样品 ', update: '待确认：修改样品 ', attachSample: '待确认：上传样品附件 · ',
        before: '修改前', after: '修改后',
        proposalImages: '待上传插图', savedImages: '已保存插图', discardedImages: '未保存插图',
        proposalAttachments: '待上传附件', savedAttachments: '已保存附件', discardedAttachments: '未保存附件',
        attachmentCollections: {photos: '实物照片', xrd_images: 'XRD', edx_images: 'EDX', data_files: '数据文件', other_files: '其他文件'},
        confirm: '确认保存', cancel: '取消', pending: '尚未保存 · 方案 30 分钟内有效',
        cancelled: '已取消，未保存。', replaced: '已由后续消息替代，未保存。',
        saved: '已保存，30 分钟内可撤销。样品列表已刷新，当前表单草稿保留。重新点击样品可查看已保存数据。',
        attachmentsSaved: '附件已保存到样品，30 分钟内可撤销。',
        undo: '撤销本次保存', confirmUndo: '确认撤销', keep: '保留变更', undoing: '正在撤销本次保存…',
        undoCreate: '撤销将删除刚新建的样品，请确认：', undoUpdate: '撤销将恢复本次保存前的样品内容，请确认：',
        undoAttach: '撤销将删除本次上传到该样品的全部附件，请确认：',
        undone: '已撤销本次保存，样品列表已刷新。当前表单内容保留，请重新选择样品查看；已删除样品的表单转为未保存草稿。',
        attachmentsUndone: '已撤销本次附件上传，对应附件已从样品移除。',
        undoUncertain: '撤销状态未确认，请重新读取样品核对。',
        uncertain: '保存状态未确认，请重新读取样品核对后再操作。', failed: '请求失败，请重试。',
        incomplete: '回复连接提前结束，请重试。',
        full: '对话较长，请开启新对话后继续。', yes: '是', no: '否', reference: '参考',
        statuses: ['失败', '成功', '待定', '生长中', '生长完成'],
    },
    en: {
        title: 'AI Sample Assistant', close: 'Close assistant', history: 'Chat history',
        review: 'External AI · Review', reviewHint: 'Review each card separately within 30 minutes. New batches keep earlier proposals active.',
        older: 'Older', newer: 'Newer', latest: 'Latest', pendingCount: 'pending',
        resize: 'Resize assistant (arrow keys to adjust, double-click to reset)',
        notice: 'Upload, paste or read saved images. Confirm each sample separately.',
        inputLabel: 'What would you like to find or change?', placeholder: 'For example: change this sample’s sintering duration to 72 hours',
        reset: 'New conversation', sessions: 'History (shared by signed-in devices)', refresh: 'Refresh conversations',
        delete: 'Delete', deleteConversation: 'Delete current conversation', deleting: 'Deleting conversation…',
        deleteConfirm: 'Delete this conversation for all signed-in devices? Its messages, chat uploads, and confirmation/undo cards will be removed. Saved samples and sample attachments will remain. This cannot be undone in the chat.',
        loading: 'Loading conversation…', expired: 'Proposal expired. Describe your request again.',
        undoExpired: 'Saved. The undo period has expired.', processing: 'Operation processing. Reload and check the sample if the result is unknown.',
        send: 'Send', stop: 'Stop', stopped: 'Generation stopped. Your draft was restored.',
        attach: 'Add images', removeImage: 'Remove image', imagePrompt: 'Please interpret these images.',
        imageHint: 'Paste images: up to 10, 20 MiB each, 100 MiB per request. Images stay in this chat; they are not automatically added to sample attachments.',
        imageLimit: 'Attach up to 10 images per message.', imageSize: 'Each image must be 20 MiB or smaller.',
        imageType: 'Supported images: PNG, JPG, WebP, GIF, BMP, TIF and TIFF.',
        keyHint: 'Enter to send · Shift + Enter for a new line',
        context: 'Current sample: ', none: 'None selected', draft: 'New draft (not saved)',
        welcome: 'Upload or paste images, interpret saved photos, EDX or XRD images, find and compare samples, and create or update records in batches of up to 10 IDs. Review, confirm and undo each sample separately.',
        examples: ['List recent samples', 'Interpret this sample’s saved EDX images', 'Change sintering duration to 72 hours for CG-001 and CG-002'],
        user: 'You', assistant: 'Assistant', thinking: 'Reading samples and preparing a reply…', saving: 'Saving your confirmed changes…',
        create: 'Confirm new sample: ', update: 'Confirm sample update: ', attachSample: 'Confirm sample attachments: ',
        before: 'Before', after: 'After',
        proposalImages: 'Proposed images', savedImages: 'Saved images', discardedImages: 'Unsaved images',
        proposalAttachments: 'Proposed attachments', savedAttachments: 'Saved attachments', discardedAttachments: 'Unsaved attachments',
        attachmentCollections: {photos: 'Photos', xrd_images: 'XRD', edx_images: 'EDX', data_files: 'Data files', other_files: 'Other files'},
        confirm: 'Confirm save', cancel: 'Cancel', pending: 'Not saved · Proposal expires in 30 minutes',
        cancelled: 'Cancelled. Nothing saved.', replaced: 'Superseded by your next message. Nothing saved.',
        saved: 'Saved. Undo is available for 30 minutes. The sample list was refreshed; your form draft was preserved. Select the sample again to view saved data.',
        attachmentsSaved: 'Attachments saved to the sample. Undo is available for 30 minutes.',
        undo: 'Undo this save', confirmUndo: 'Confirm undo', keep: 'Keep changes', undoing: 'Undoing this save…',
        undoCreate: 'Undo will delete the sample just created. Please confirm: ', undoUpdate: 'Undo will restore the sample to its state before this save. Please confirm: ',
        undoAttach: 'Undo will remove all attachments added in this batch. Please confirm: ',
        undone: 'Save undone. The list was refreshed and your form content was preserved. Select the sample again to view saved data; a deleted sample’s form becomes an unsaved draft.',
        attachmentsUndone: 'Attachment upload undone. Added files were removed from the sample.',
        undoUncertain: 'Undo status is unknown. Read the sample again to check.',
        uncertain: 'Save status is unknown. Read the sample again before making further changes.', failed: 'Request failed. Please retry.',
        incomplete: 'The reply connection ended early. Please retry.',
        full: 'This conversation is long. Start a new chat to continue.', yes: 'Yes', no: 'No', reference: 'Ref',
        statuses: ['Fail', 'Success', 'Pending', 'Growing', 'Done'],
    },
};
const chatFields = {
    family: ['材料体系', 'Family'], parent_compound: ['母体化合物', 'Parent compound'],
    dopants: ['掺杂元素', 'Dopants'], tags: ['自定义标签', 'Tags'],
    target_product: ['目标产物', 'Target product'], status: ['状态', 'Status'],
    growth_method: ['生长方法', 'Growth method'], actual_product: ['实际产物', 'Actual product'],
    growth_process: ['生长流程（中文）', 'Growth procedure (Chinese)'], growth_process_en: ['生长流程（英文）', 'Growth procedure (English)'],
    results: ['结果（中文）', 'Results (Chinese)'], results_en: ['结果（英文）', 'Results (English)'],
    notes: ['备注', 'Notes'], sintering_start: ['烧制开始时间', 'Sintering start'],
    sintering_duration: ['烧制耗时（小时）', 'Duration (hours)'], sintering_end: ['烧制结束时间', 'Sintering end'],
    element_ratios: ['元素摩尔比', 'Element ratios'], actual_masses: ['称量质量', 'Weighing masses'],
    has_electric: ['电学测量', 'Electric'], has_magnetic: ['磁性测量', 'Magnetic'],
    has_specific_heat: ['比热测量', 'Specific heat'],
    has_xrd: ['XRD', 'XRD'], has_edx: ['EDX', 'EDX'], has_pdf: ['PDF', 'PDF'],
};
const chatPanel = document.getElementById('aiChatPanel');
const chatResizer = document.getElementById('aiChatResizer');
const chatLauncher = document.getElementById('aiChatToggle');
const chatBackdrop = document.getElementById('aiChatBackdrop');
const chatMessages = document.getElementById('aiChatMessages');
const chatInput = document.getElementById('aiChatInput');
const chatSend = document.getElementById('aiChatSend');
const chatStop = document.getElementById('aiChatStop');
const chatReset = document.getElementById('aiChatReset');
const chatAttach = document.getElementById('aiChatAttach');
const chatImageInput = document.getElementById('aiChatImageInput');
const chatImagePreviews = document.getElementById('aiChatImagePreviews');
const chatConversations = document.getElementById('aiChatConversations');
const chatRefresh = document.getElementById('aiChatRefresh');
const chatDelete = document.getElementById('aiChatDelete');
const chatStatus = document.getElementById('aiChatStatus');
const chatSmallScreen = window.matchMedia('(max-width: 1350px)');
let chatConversation = null;
let chatConversationList = [];
let chatBusy = false;
let chatReplyController = null;
let chatPendingImages = [];
const chatExpiryTimers = new Map();
let chatClockOffsetSec = 0;
let chatClockSynced = false;
let chatPendingCountEpoch = 0;
const rememberedChatWidth = localStorage.getItem('crystal-chat-width');
let chatWidth = rememberedChatWidth === null ? 360 : Number(rememberedChatWidth);
if (!Number.isFinite(chatWidth)) chatWidth = 360;
let chatResizeStart = null;

function chatText(key) { return chatCopy[currentLang][key]; }
function chatElement(tag, className, text) {
    const element = document.createElement(tag);
    element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
}
function updateChatContext() {
    document.getElementById('aiChatContext').textContent = journal.family ?
        t('journal.title') + ' · ' + journal.family : chatText('context') +
        (isNewSample ? chatText('draft') : (currentSampleId || chatText('none')));
}
function updateChatLanguage() {
    document.querySelectorAll('[data-chat-i18n]').forEach(el => { el.textContent = chatText(el.dataset.chatI18n); });
    document.querySelectorAll('[data-chat-i18n-label]').forEach(el => { el.setAttribute('aria-label', chatText(el.dataset.chatI18nLabel)); });
    document.querySelectorAll('[data-chat-i18n-placeholder]').forEach(el => { el.placeholder = chatText(el.dataset.chatI18nPlaceholder); });
    updateChatContext();
    renderPendingChatImages();
    renderChatConversations();
    if (chatConversation && !chatReplyController) renderChatConversation();
    else if (!chatBusy) showChatWelcome();
}
function setChatOpen(open) {
    chatPanel.hidden = !open;
    document.body.classList.toggle('ai-chat-open', open);
    chatLauncher.setAttribute('aria-expanded', String(open));
    chatBackdrop.hidden = !(open && chatSmallScreen.matches);
    chatPanel.setAttribute('role', chatSmallScreen.matches ? 'dialog' : 'complementary');
    [document.querySelector('.top-bar'), document.getElementById('sidebar'), document.getElementById('mainPanel')]
        .forEach(element => { element.inert = open && chatSmallScreen.matches; });
    if (chatSmallScreen.matches && open) chatPanel.setAttribute('aria-modal', 'true');
    else chatPanel.removeAttribute('aria-modal');
    updateChatContext();
    if (open) (chatConversation?.external_review ? chatConversations : chatInput).focus({preventScroll: true});
    else chatLauncher.focus({preventScroll: true});
}
function setChatWidth(width, remember = false) {
    const maximum = chatSmallScreen.matches ? 720 : Math.min(720, Math.floor(window.innerWidth * .4));
    chatWidth = Math.round(Math.max(320, Math.min(maximum, width)));
    chatPanel.style.setProperty('--ai-chat-width', chatWidth + 'px');
    chatResizer.setAttribute('aria-valuemin', '320');
    chatResizer.setAttribute('aria-valuemax', String(maximum));
    chatResizer.setAttribute('aria-valuenow', String(chatWidth));
    if (remember) localStorage.setItem('crystal-chat-width', String(chatWidth));
}
function finishChatResize(event) {
    if (!chatResizeStart || event.pointerId !== chatResizeStart.pointerId) return;
    chatResizeStart = null;
    document.body.classList.remove('ai-chat-resizing');
    setChatWidth(chatWidth, true);
}
function scrollChat() { chatMessages.scrollTop = chatMessages.scrollHeight; }
function chatIsNearBottom() {
    return chatMessages.scrollHeight - chatMessages.clientHeight - chatMessages.scrollTop < 32;
}
function setChatBusy(busy, status = '') {
    chatBusy = busy;
    const review = chatConversation?.external_review;
    const unavailable = busy || !chatConversation || review;
    chatSend.disabled = unavailable;
    chatSend.hidden = Boolean(chatReplyController);
    chatStop.hidden = chatStop.disabled = !chatReplyController;
    chatReset.disabled = busy;
    chatConversations.disabled = busy;
    chatRefresh.disabled = busy;
    chatDelete.disabled = chatInput.disabled = chatAttach.disabled = chatImageInput.disabled = unavailable;
    chatPanel.querySelectorAll('.ai-review-pages button').forEach(b => { b.disabled = busy; });
    chatImagePreviews.querySelectorAll('button').forEach(button => { button.disabled = busy; });
    chatStatus.textContent = status;
    document.getElementById('aiChatForm').setAttribute('aria-busy', String(busy));
    if (busy && chatSmallScreen.matches) document.getElementById('aiChatClose').focus({preventScroll: true});
    if (!busy) openReviewLink();
}
function clearChatExpiryTimer(id) {
    const timer = chatExpiryTimers.get(id);
    if (timer !== undefined) {
        clearTimeout(timer);
        chatExpiryTimers.delete(id);
    }
}
function clearChatExpiryTimers() {
    for (const timer of chatExpiryTimers.values()) clearTimeout(timer);
    chatExpiryTimers.clear();
}
function currentChatEpochSec() {
    return Date.now() / 1000 + chatClockOffsetSec;
}
function showChatWelcome() {
    clearChatExpiryTimers();
    chatMessages.replaceChildren();
    const welcome = chatElement('div', 'ai-chat-welcome', chatText('welcome'));
    const examples = chatElement('div', 'ai-chat-examples');
    chatText('examples').forEach(text => {
        const button = chatElement('button', 'ai-chat-button', text);
        button.type = 'button';
        button.addEventListener('click', () => { chatInput.value = text; chatInput.focus(); });
        examples.append(button);
    });
    welcome.append(examples);
    chatMessages.append(welcome);
}
function chatImagePreview(image) {
    const link = chatElement(image.file ? 'div' : 'a', 'ai-chat-image');
    if (!image.file) {
        link.href = image.url;
        link.target = '_blank';
        link.rel = 'noopener';
    }
    if (!image.file || !/\.tiff?$/i.test(image.filename)) {
        const thumbnail = document.createElement('img');
        thumbnail.src = image.url;
        thumbnail.alt = image.filename;
        link.append(thumbnail);
    }
    link.append(chatElement('span', '', image.filename));
    return link;
}
function renderPendingChatImages() {
    chatImagePreviews.replaceChildren();
    chatPendingImages.forEach((image, index) => {
        const item = chatElement('div', 'ai-chat-pending-image');
        const remove = chatElement('button', 'ai-chat-image-remove', '×');
        remove.type = 'button';
        remove.disabled = chatBusy;
        remove.setAttribute('aria-label', chatText('removeImage') + ': ' + image.filename);
        remove.addEventListener('click', () => {
            URL.revokeObjectURL(image.url);
            chatPendingImages.splice(index, 1);
            renderPendingChatImages();
        });
        item.append(chatImagePreview(image), remove);
        chatImagePreviews.append(item);
    });
}
function clearPendingChatImages() {
    chatPendingImages.forEach(image => URL.revokeObjectURL(image.url));
    chatPendingImages = [];
    renderPendingChatImages();
}
function addChatImages(files) {
    if (chatBusy || !files.length) return;
    let error = '';
    if (chatPendingImages.length + files.length > 10) error = 'imageLimit';
    else if (files.some(file => file.size > 20 * 1024 * 1024)) error = 'imageSize';
    else if (files.some(file => !/\.(png|jpe?g|webp|gif|bmp|tiff?)$/i.test(file.name))) error = 'imageType';
    if (error) { chatStatus.textContent = chatText(error); return; }
    chatPendingImages.push(...files.map(file => ({file, filename: file.name, url: URL.createObjectURL(file)})));
    chatStatus.textContent = '';
    renderPendingChatImages();
}
function appendChatMessage(role, text, error = false, images = [], follow = true) {
    const message = chatElement('div', `ai-chat-message ai-chat-${role}${error ? ' ai-chat-error' : ''}`);
    const body = chatElement('div', '', text);
    if (role === 'assistant' && !error) {
        body.className = 'ai-chat-markdown';
        body.innerHTML = safeMarkdown.render(text);
    }
    message.append(chatElement('small', '', chatText(role === 'user' ? 'user' : 'assistant')), body);
    if (images.length) {
        const gallery = chatElement('div', 'ai-chat-message-images');
        images.forEach(image => gallery.append(chatImagePreview(image)));
        message.append(gallery);
    }
    chatMessages.append(message);
    if (follow) scrollChat();
    return body;
}
function chatValue(field, value) {
    if (field === 'dopants') {
        if (value === null) return classificationText('unclassified');
        return value.join(' + ') || classificationText('undoped');
    }
    if (field === 'tags' && value) return value.join(', ') || '—';
    if (value === null || value === '') return '—';
    if (field === 'status') return chatText('statuses')[value];
    if (field.startsWith('has_')) return chatText(value ? 'yes' : 'no');
    if (field === 'element_ratios') return value.map(item => `${item.element}: ${item.ratio}${item.is_reference ? ` (${chatText('reference')})` : ''}`).join('\n');
    if (field === 'actual_masses') return value.length ? value.map(item => `${item.element}: ${item.mass.toFixed(4)} g`).join('\n') : '—';
    return String(value);
}
function syncChatClockEpoch(epoch) {
    const serverEpoch = Number(epoch);
    if (Number.isFinite(serverEpoch) && serverEpoch > 0) {
        chatClockOffsetSec = serverEpoch - Date.now() / 1000;
        chatClockSynced = true;
    }
}
function syncChatClock(response) {
    syncChatClockEpoch(response?.headers?.get?.('X-Server-Epoch'));
}
async function chatRequest(url, options) {
    const response = await apiFetch(url, options);
    syncChatClock(response);
    const data = await response.json();
    if (!response.ok) throw Object.assign(new Error(data.error), {status: response.status});
    return data;
}
async function readChatReply(options, onEvent) {
    const response = await apiFetch('/api/chat', {
        ...options, headers: {...options.headers, Accept: 'application/x-ndjson'},
    });
    syncChatClock(response);
    if (!response.ok || !response.headers.get('Content-Type')?.startsWith('application/x-ndjson')) {
        if (response.status === 413) throw new Error(currentLang === 'zh' ? '上传内容超过服务器大小限制' : 'Upload exceeds server limit');
        const data = await response.json();
        if (!response.ok) throw new Error(data.error);
        return data.conversation;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    try {
        while (true) {
            const {value, done} = await reader.read();
            if (done) throw new Error(chatText('incomplete'));
            buffer += decoder.decode(value, {stream: true});
            const lines = buffer.split('\n');
            buffer = lines.pop();
            for (const line of lines) {
                const event = JSON.parse(line);
                if (event.type === 'complete') {
                    syncChatClockEpoch(event.server_now);
                    return event.conversation;
                }
                if (event.type === 'error') throw new Error(event.error);
                onEvent(event);
            }
        }
    } finally { reader.releaseLock(); }
}
function renderChatConversations() {
    chatConversations.replaceChildren();
    chatConversationList.forEach(conversation => {
        const label = conversation.external_review
            ? chatText('review') + ' · ' + chatText('pendingCount') + ' ' + conversation.pending_count
            : (conversation.title || chatText('reset')) + ' · ' + conversation.updated_at.slice(5, 16).replace('T', ' ');
        const option = chatElement('option', '', label);
        option.value = conversation.id;
        chatConversations.append(option);
    });
    if (chatConversation) chatConversations.value = chatConversation.id;
}
async function loadChatConversations() {
    chatConversationList = await chatRequest('/api/chat/conversations');
    renderChatConversations();
}
function setChatConversation(conversation, render = true, adjustInFlightExpiry = true) {
    if (render && typeof conversation.server_now === 'number') {
        syncChatClockEpoch(conversation.server_now);
    }
    if (conversation.external_review && typeof conversation.pending_count === 'number') {
        chatPendingCountEpoch = typeof conversation.pending_count_at === 'number'
            ? conversation.pending_count_at
            : currentChatEpochSec();
        if (!render && adjustInFlightExpiry && Array.isArray(conversation.messages)) {
            const expiredSinceCount = conversation.messages.filter(item =>
                item.state === 'pending' && !item.can_confirm
                && typeof item.proposal_expires === 'number'
                && item.proposal_expires > chatPendingCountEpoch
            ).length;
            if (expiredSinceCount > 0) {
                conversation = {
                    ...conversation,
                    pending_count: Math.max(0, conversation.pending_count - expiredSinceCount),
                };
            }
        }
    }
    chatConversation = conversation;
    const {messages, ...summary} = conversation;
    chatConversationList = [summary, ...chatConversationList.filter(item => item.id !== conversation.id)]
        .sort((a, b) => Number(!!b.external_review) - Number(!!a.external_review) ||
            b.updated_at.localeCompare(a.updated_at));
    localStorage.setItem('crystal-chat-conversation', conversation.id);
    renderChatConversations();
    if (render) renderChatConversation();
}
async function loadChatConversation(id, batch) {
    const query = batch ? '?batch=' + encodeURIComponent(batch) : '';
    setChatConversation(await chatRequest('/api/chat/conversations/' + encodeURIComponent(id) + query));
}
async function loadAvailableChatConversation(preferredId) {
    await loadChatConversations();
    const selected = chatConversationList.find(conversation => conversation.id === preferredId) ||
        chatConversationList.find(conversation => !conversation.external_review) || chatConversationList[0];
    const previousId = chatConversation ? chatConversation.id : null;
    if (selected) await loadChatConversation(selected.id);
    else setChatConversation(await chatRequest('/api/chat/conversations', {method: 'POST'}));
    if (chatConversation.id !== previousId) {
        chatInput.value = '';
        clearPendingChatImages();
    }
}
function renderReviewPage() {
    const groups = [];
    for (const message of chatConversation.messages) {
        if (message.role === 'user') {
            const group = chatElement('section', 'ai-review-batch');
            group.dataset.batchId = message.id;
            group.append(chatElement('time', '', message.created_at.slice(0, 16).replace('T', ' ')),
                chatElement('strong', '', message.content));
            groups.push(group);
        } else {
            groups[groups.length - 1].append(chatProposalCard(message));
        }
    }
    chatMessages.append(...groups.reverse());
    const pages = chatElement('div', 'ai-review-pages');
    for (const key of ['latest', 'newer', 'older']) {
        const cursor = chatConversation[key];
        if (key === 'latest' ? !chatConversation.newer : !cursor) continue;
        const button = chatElement('button', 'ai-chat-button', chatText(key));
        button.type = 'button';
        button.onclick = async () => {
            if (chatBusy) return;
            setChatBusy(true, chatText('loading'));
            try {
                await loadChatConversation(chatConversation.id, cursor);
            } catch (error) {
                appendChatMessage('assistant', error.message, true);
            } finally { setChatBusy(false); }
        };
        pages.append(button);
    }
    chatStatus.after(pages);
    chatMessages.scrollTop = 0;
}

function renderChatConversation() {
    clearChatExpiryTimers();
    chatMessages.replaceChildren();
    const review = !!chatConversation.external_review;
    chatPanel.classList.toggle('ai-review', review);
    chatPanel.querySelector('.ai-review-pages')?.remove();
    chatPanel.querySelector('.ai-chat-notice').textContent = chatText(review ? 'reviewHint' : 'notice');
    if (review) return renderReviewPage();
    if (!chatConversation.messages.length) { showChatWelcome(); return; }
    chatConversation.messages.forEach(message => {
        if (message.content || message.images?.length) appendChatMessage(message.role, message.content, false, message.images);
        if (message.proposal) chatMessages.append(chatProposalCard(message));
    });
    scrollChat();
}
async function updateChatProposal(message, state, data) {
    const version = data.conversation_version;
    const expectedDelta = state === 'cancelled' ? 1 : 2;
    const concurrentReviewChange = Boolean(
        chatConversation.external_review
        && typeof version?.revision === 'number'
        && version.revision !== chatConversation.revision + expectedDelta
    );
    clearChatExpiryTimer(message.id);
    Object.assign(message, {
        state, can_confirm: false, can_undo: state === 'saved', outcome: data.todo_msg,
    });
    if (state === 'saved') {
        message.undo_token = data.undo_token;
        if (Array.isArray(data.attachments) && Array.isArray(message.proposal?.attachments)) {
            const byId = new Map(data.attachments.map(item => [item.id, item]));
            message.proposal.attachments.forEach(item => {
                const savedItem = byId.get(item.id);
                if (savedItem && savedItem.attachment_id != null) item.attachment_id = savedItem.attachment_id;
            });
        }
    }
    const scrollTop = chatMessages.scrollTop;
    if (concurrentReviewChange) {
        // Another tab/session modified the review queue; drop stale local expiry timers
        // and reload this review page so card states, timers, and pending_count stay exact.
        clearChatExpiryTimers();
        setChatConversation({...chatConversation, ...version}, false, false);
        chatMessages.querySelector(`[data-message-id="${message.id}"]`)?.replaceWith(chatProposalCard(message));
        chatMessages.scrollTop = scrollTop;
        try {
            await loadChatConversation(chatConversation.id, chatConversation.newer ? chatConversation.batch_id : null);
            chatMessages.scrollTop = scrollTop;
        } catch {
            // Keep authoritative server pending_count and cleared stale timers if reload fails.
        }
        return;
    }
    // Claiming and completing this card each increments the revision once.
    // Leave our revision stale if another device changed the conversation too.
    if (chatConversation.external_review || version.revision === chatConversation.revision + 2) {
        setChatConversation({...chatConversation, ...version}, false);
    }
    chatMessages.querySelector(`[data-message-id="${message.id}"]`).replaceWith(chatProposalCard(message));
    chatMessages.scrollTop = scrollTop;
}
function formatChatBytes(bytes) {
    if (!Number.isFinite(bytes) || bytes < 0) return '';
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + ' KB';
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
}
function chatProposalImages(message) {
    const images = message.proposal?.images;
    if (!images?.length) return null;
    const diffText = Array.isArray(message.proposal?.diff) ? message.proposal.diff.join('\n') : '';
    const orderedImages = images
        .map((image, idx) => {
            const pos = diffText ? diffText.indexOf('/api/family-note/images/' + image.id) : -1;
            return {image, pos: pos < 0 ? Number.MAX_SAFE_INTEGER : pos, idx};
        })
        .sort((a, b) => a.pos - b.pos || a.idx - b.idx)
        .map(item => item.image);
    const prefix = message.state === 'pending' && message.can_confirm
        ? '/api/chat/proposal-images/'
        : (message.state === 'saved' || message.state === 'undone' ? '/api/family-note/images/' : '');
    const headingKey = message.state === 'pending' && message.can_confirm
        ? 'proposalImages'
        : (prefix ? 'savedImages' : 'discardedImages');
    const section = chatElement('div', 'ai-proposal-images');
    section.append(chatElement('div', 'ai-chat-diff-label', `${chatText(headingKey)} (${orderedImages.length})`));
    const gallery = chatElement('div', 'ai-chat-message-images');
    orderedImages.forEach(image => {
        const meta = [image.key, formatChatBytes(image.size)].filter(Boolean).join(' · ');
        const idTag = image.id ? chatElement('code', 'ai-proposal-image-id', image.id) : null;
        if (prefix) {
            const url = prefix + encodeURIComponent(image.id);
            const link = chatElement('a', 'ai-chat-image ai-proposal-image');
            link.href = url;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            const thumbnail = document.createElement('img');
            thumbnail.src = url;
            thumbnail.alt = image.filename;
            thumbnail.loading = 'lazy';
            link.append(thumbnail, chatElement('span', '', image.filename), chatElement('small', '', meta));
            if (idTag) link.append(idTag);
            gallery.append(link);
        } else {
            const item = chatElement('div', 'ai-chat-image ai-proposal-image ai-proposal-image-discarded');
            item.append(chatElement('span', '', image.filename), chatElement('small', '', meta));
            if (idTag) item.append(idTag);
            gallery.append(item);
        }
    });
    section.append(gallery);
    return section;
}
const PROPOSAL_INLINE_IMAGE_MIMES = new Set(['image/png', 'image/jpeg', 'image/webp', 'image/gif', 'image/bmp']);
function chatProposalAttachments(message) {
    const items = message.proposal?.attachments;
    if (!items?.length) return null;
    const isPendingActive = message.state === 'pending' && message.can_confirm;
    const isSaved = message.state === 'saved';
    const headingKey = isPendingActive ? 'proposalAttachments' : (isSaved ? 'savedAttachments' : 'discardedAttachments');
    const colLabels = chatText('attachmentCollections') || {};
    const section = chatElement('div', 'ai-proposal-images');
    section.append(chatElement('div', 'ai-chat-diff-label', `${chatText(headingKey)} (${items.length})`));
    const gallery = chatElement('div', 'ai-chat-message-images ai-proposal-attachment-list');
    items.forEach(att => {
        const colLabel = colLabels[att.collection] || att.collection;
        const meta = [colLabel, formatChatBytes(att.size)].filter(Boolean).join(' · ');
        if (isPendingActive) {
            const inlineImage = att.is_image && PROPOSAL_INLINE_IMAGE_MIMES.has(att.mime);
            const url = '/api/chat/proposal-attachments/' + encodeURIComponent(att.id) + (inlineImage ? '' : '?download=1');
            if (inlineImage) {
                const link = chatElement('a', 'ai-chat-image ai-proposal-image');
                link.href = url;
                link.target = '_blank';
                link.rel = 'noopener noreferrer';
                const thumbnail = document.createElement('img');
                thumbnail.src = url;
                thumbnail.alt = att.filename;
                thumbnail.loading = 'lazy';
                link.append(thumbnail, chatElement('span', '', att.filename), chatElement('small', '', meta));
                gallery.append(link);
            } else {
                const link = chatElement('a', 'ai-proposal-attachment-file');
                link.href = url;
                link.target = '_blank';
                link.rel = 'noopener noreferrer';
                link.append(
                    chatElement('span', 'ai-proposal-attachment-badge', colLabel),
                    chatElement('span', 'ai-proposal-attachment-name', att.filename),
                    chatElement('small', '', formatChatBytes(att.size)),
                );
                gallery.append(link);
            }
        } else if (isSaved && att.attachment_id != null) {
            const url = `/api/samples/${encodeURIComponent(message.proposal.sample_id)}/attachments/${encodeURIComponent(att.collection)}/${encodeURIComponent(att.attachment_id)}`;
            const link = chatElement('a', 'ai-proposal-attachment-file');
            link.href = url;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            link.append(
                chatElement('span', 'ai-proposal-attachment-badge', colLabel),
                chatElement('span', 'ai-proposal-attachment-name', att.filename),
                chatElement('small', '', formatChatBytes(att.size)),
            );
            gallery.append(link);
        } else {
            const item = chatElement('div', 'ai-proposal-attachment-file ai-proposal-image-discarded');
            item.append(
                chatElement('span', 'ai-proposal-attachment-badge', colLabel),
                chatElement('span', 'ai-proposal-attachment-name', att.filename),
                chatElement('small', '', formatChatBytes(att.size)),
            );
            gallery.append(item);
        }
    });
    section.append(gallery);
    return section;
}
function markChatProposalExpired(message) {
    if (message.state !== 'pending' || !message.can_confirm) return false;
    message.can_confirm = false;
    if (chatConversation?.external_review && typeof chatConversation.pending_count === 'number'
            && chatConversation.pending_count > 0
            && typeof message.proposal_expires === 'number'
            && message.proposal_expires > chatPendingCountEpoch) {
        chatConversation.pending_count--;
        const summary = chatConversationList.find(item => item.id === chatConversation.id);
        if (summary && summary.pending_count > 0) summary.pending_count--;
        renderChatConversations();
    }
    return true;
}
function scheduleChatProposalExpiry(message) {
    clearChatExpiryTimer(message.id);
    if (message.state !== 'pending' || !message.can_confirm || typeof message.proposal_expires !== 'number'
            || !chatClockSynced) return;
    const remainingMs = Math.ceil((message.proposal_expires - currentChatEpochSec()) * 1000);
    if (remainingMs <= 0) {
        markChatProposalExpired(message);
        return;
    }
    const timer = setTimeout(() => {
        if (chatExpiryTimers.get(message.id) !== timer) return;
        chatExpiryTimers.delete(message.id);
        if (!chatConversation || message.state !== 'pending' || !message.can_confirm) return;
        const currentCard = chatMessages.querySelector(`[data-message-id="${message.id}"]`);
        if (!currentCard) return;
        const leftMs = Math.ceil((message.proposal_expires - currentChatEpochSec()) * 1000);
        if (leftMs > 0) {
            scheduleChatProposalExpiry(message);
            return;
        }
        markChatProposalExpired(message);
        const scrollTop = chatMessages.scrollTop;
        currentCard.replaceWith(chatProposalCard(message));
        chatMessages.scrollTop = scrollTop;
    }, Math.min(remainingMs, 2147483647));
    chatExpiryTimers.set(message.id, timer);
}
function chatProposalCard(message) {
    scheduleChatProposalExpiry(message);
    const proposal = message.proposal;
    const card = chatElement('section', 'ai-chat-proposal');
    card.dataset.messageId = message.id;
    const note = proposal.kind === 'family_note';
    const sampleAttachments = proposal.kind === 'sample_attachments';
    if (note) {
        card.append(chatElement('h3', '', t('journal.' + proposal.operation) + ' · ' + proposal.family),
            lineDiff(proposal.diff));
        const gallery = chatProposalImages(message);
        if (gallery) card.append(gallery);
    } else if (sampleAttachments) {
        card.append(chatElement('h3', '', chatText('attachSample') + proposal.sample_id));
        const gallery = chatProposalAttachments(message);
        if (gallery) card.append(gallery);
    } else {
        card.append(chatElement('h3', '', chatText(proposal.operation) + proposal.sample_id));
    }
    if (!note && !sampleAttachments) proposal.diff.forEach(change => {
        const diff = chatElement('div', 'ai-chat-diff');
        diff.append(chatElement('h4', '', chatFields[change.field][currentLang === 'zh' ? 0 : 1]),
            chatElement('div', 'ai-chat-diff-label', chatText('before')),
            chatElement('div', 'ai-chat-diff-value', chatValue(change.field, change.before)),
            chatElement('div', 'ai-chat-diff-label', chatText('after')),
            chatElement('div', 'ai-chat-diff-value ai-chat-diff-after', chatValue(change.field, change.after)));
        card.append(diff);
    });
    const actions = chatElement('div', 'ai-chat-proposal-actions');
    const confirm = chatElement('button', 'ai-chat-button ai-chat-primary', chatText('confirm'));
    const cancel = chatElement('button', 'ai-chat-button', chatText('cancel'));
    const undo = chatElement('button', 'ai-chat-button', chatText('undo'));
    const keep = chatElement('button', 'ai-chat-button', chatText('keep'));
    confirm.type = cancel.type = undo.type = keep.type = 'button';
    confirm.hidden = cancel.hidden = message.state !== 'pending';
    confirm.disabled = cancel.disabled = !message.can_confirm;
    undo.hidden = message.state !== 'saved';
    undo.disabled = !message.can_undo;
    keep.hidden = true;
    let undoReady = false;
    const labels = {
        pending: message.can_confirm ? 'pending' : 'expired',
        saved: message.can_undo ? 'saved' : 'undoExpired',
        cancelled: 'cancelled', superseded: 'replaced', undone: 'undone',
        confirming: 'processing', undoing: 'processing', failed: 'failed',
    };
    const messageText = key => {
        if (note && ['saved', 'undone', 'uncertain', 'undoUncertain'].includes(key)) return t('journal.card.' + key);
        if (sampleAttachments && key === 'saved') return chatText('attachmentsSaved');
        if (sampleAttachments && key === 'undone') return chatText('attachmentsUndone');
        return chatText(key);
    };
    const outcome = chatElement('p', 'ai-chat-outcome', messageText(labels[message.state]) +
        (message.outcome ? '\n' + message.outcome : ''));
    actions.append(confirm, cancel, undo, keep);
    card.append(actions, outcome);
    cancel.addEventListener('click', async () => {
        if (chatBusy) return;
        setChatBusy(true);
        try {
            const conversation = await chatRequest('/api/chat/cancel', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({token: proposal.token}),
            });
            if (chatConversation.external_review) await updateChatProposal(message, 'cancelled', conversation);
            else setChatConversation(conversation);
        } catch (error) {
            outcome.textContent = error.message;
        } finally { setChatBusy(false); }
    });
    confirm.addEventListener('click', async () => {
        if (chatBusy) return;
        if (note && !journal.allowAI(proposal.family)) return;
        confirm.disabled = cancel.disabled = true;
        setChatBusy(true, chatText('saving'));
        try {
            const data = await chatRequest('/api/chat/confirm', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({token: proposal.token}),
            });
            await updateChatProposal(message, 'saved', data);
            if (note) journal.updated(data.note);
            else if (sampleAttachments && currentSampleId === proposal.sample_id && typeof refreshAttachments === 'function') {
                await refreshAttachments(proposal.sample_id, data.flags_set || []);
            } else await loadSampleList(searchInput.value, true);
        } catch (error) {
            outcome.textContent = messageText('uncertain') + '\n' + error.message;
        } finally { setChatBusy(false); }
    });
    keep.addEventListener('click', () => {
        if (chatBusy) return;
        undoReady = false;
        keep.hidden = true;
        undo.textContent = chatText('undo');
        outcome.textContent = messageText('saved') + (message.outcome ? '\n' + message.outcome : '');
    });
    undo.addEventListener('click', async () => {
        if (chatBusy) return;
        if (!undoReady) {
            undoReady = true;
            keep.hidden = false;
            undo.textContent = chatText('confirmUndo');
            outcome.textContent = note ? t('journal.undo', proposal.family) :
                (sampleAttachments ? chatText('undoAttach') :
                    chatText(proposal.operation === 'create' ? 'undoCreate' : 'undoUpdate')) + proposal.sample_id;
            return;
        }
        if (note && !journal.allowAI(proposal.family)) return;
        undo.disabled = keep.disabled = true;
        setChatBusy(true, chatText('undoing'));
        try {
            const data = await chatRequest('/api/chat/undo', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({token: message.undo_token}),
            });
            if (data.deleted && currentSampleId === proposal.sample_id) {
                selectionRequest++;
                currentSampleId = null;
                originalData = null;
                isNewSample = true;
                sampleIdInput.disabled = false;
                showForm(t('form.newSampleTitle'), false, false);
                updateChatContext();
            }
            await updateChatProposal(message, 'undone', data);
            if (note) journal.updated(data.note);
            else if (sampleAttachments && currentSampleId === proposal.sample_id && typeof refreshAttachments === 'function') {
                await refreshAttachments(proposal.sample_id, [], data.flags_cleared || []);
            } else await loadSampleList(searchInput.value, true);
        } catch (error) {
            outcome.textContent = messageText('undoUncertain') + '\n' + error.message;
        } finally { setChatBusy(false); }
    });
    return card;
}
async function sendChatMessage(event) {
    event.preventDefault();
    const draft = chatInput.value.trim();
    if ((!draft && !chatPendingImages.length) || chatBusy || chatConversation.external_review) return;
    const content = draft || chatText('imagePrompt');
    appendChatMessage('user', content, false, chatPendingImages);
    chatInput.value = '';
    const controller = new AbortController();
    chatReplyController = controller;
    setChatBusy(true, chatText('thinking'));
    chatMessages.setAttribute('aria-busy', 'true');
    let replyBody = null;
    let replyText = '';
    let frame = 0;
    let status = '';
    try {
        const payload = {conversation_id: chatConversation.id, revision: chatConversation.revision,
            message: content, sample_id: currentSampleId, selected_family: journal.family || null, lang: currentLang};
        let options;
        if (chatPendingImages.length) {
            const body = new FormData();
            Object.entries(payload).forEach(([key, value]) => { if (value !== null) body.append(key, value); });
            chatPendingImages.forEach(image => body.append('images', image.file, image.filename));
            options = {method: 'POST', body};
        } else {
            options = {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)};
        }
        const conversation = await readChatReply({...options, signal: controller.signal}, event => {
            if (event.type === 'delta') replyText += event.text;
            else if (event.type === 'reset') replyText = '';
            else return;
            if (frame) return;
            frame = requestAnimationFrame(() => {
                frame = 0;
                const follow = chatIsNearBottom();
                if (replyText) {
                    if (!replyBody) replyBody = appendChatMessage('assistant', '', false, [], false);
                    replyBody.innerHTML = safeMarkdown.render(replyText);
                } else if (replyBody) {
                    replyBody.parentElement.remove();
                    replyBody = null;
                }
                if (follow) scrollChat();
            });
        });
        const follow = chatIsNearBottom();
        const scrollTop = chatMessages.scrollTop;
        setChatConversation(conversation);
        if (!follow) chatMessages.scrollTop = scrollTop;
        clearPendingChatImages();
    } catch (error) {
        const scrollTop = chatMessages.scrollTop;
        renderChatConversation();
        chatInput.value = draft;
        if (controller.signal.aborted) {
            chatMessages.scrollTop = scrollTop;
            status = chatText('stopped');
        } else {
            controller.abort();
            appendChatMessage('assistant', error.message, true);
        }
    } finally {
        cancelAnimationFrame(frame);
        chatReplyController = null;
        chatMessages.setAttribute('aria-busy', 'false');
        setChatBusy(false, status);
        chatInput.focus({preventScroll: true});
    }
}
function openReviewLink() {
    const review = /^#review=([a-f0-9]{32})(?:&batch=([a-f0-9]{32}))?$/.exec(location.hash);
    if (!review || chatBusy) return;
    // Consume this link before loading so a newer link can wait for the current request.
    history.replaceState(history.state, '', location.pathname + location.search);
    initializeChat(review[1], review[2]);
    return true;
}
async function initializeChat(reviewId, batch) {
    setChatBusy(true, chatText('loading'));
    try {
        if (!reviewId) {
            await loadAvailableChatConversation(localStorage.getItem('crystal-chat-conversation'));
            return;
        }
        setChatOpen(true);
        const previousId = chatConversation?.id;
        await loadChatConversations();
        try {
            await loadChatConversation(reviewId, batch);
        } catch (error) {
            if (error.status !== 404 && !(batch && error.status === 400)) throw error;
            await loadAvailableChatConversation(previousId || localStorage.getItem('crystal-chat-conversation'));
            appendChatMessage('assistant', error.message, true);
            return;
        }
        if (reviewId !== previousId) {
            chatInput.value = '';
            clearPendingChatImages();
        }
        chatMessages.scrollTop = 0;
    } catch (error) {
        appendChatMessage('assistant', error.message, true);
    } finally { setChatBusy(false); }
}
chatResizer.addEventListener('pointerdown', event => {
    if (chatSmallScreen.matches || event.button !== 0 || chatResizeStart) return;
    event.preventDefault();
    chatResizer.focus({preventScroll: true});
    chatResizeStart = {pointerId: event.pointerId, x: event.clientX, width: chatWidth};
    chatResizer.setPointerCapture(event.pointerId);
    document.body.classList.add('ai-chat-resizing');
});
chatResizer.addEventListener('pointermove', event => {
    if (chatResizeStart && event.pointerId === chatResizeStart.pointerId && !chatSmallScreen.matches) {
        setChatWidth(chatResizeStart.width + chatResizeStart.x - event.clientX);
    }
});
['pointerup', 'pointercancel', 'lostpointercapture'].forEach(type => chatResizer.addEventListener(type, finishChatResize));
chatResizer.addEventListener('keydown', event => {
    if (chatSmallScreen.matches) return;
    const widths = {ArrowLeft: chatWidth + 20, ArrowRight: chatWidth - 20, Home: 320, End: 720};
    if (!(event.key in widths)) return;
    event.preventDefault();
    setChatWidth(widths[event.key], true);
});
chatResizer.addEventListener('dblclick', () => { if (!chatSmallScreen.matches) setChatWidth(360, true); });
window.addEventListener('resize', () => setChatWidth(chatWidth));
chatLauncher.addEventListener('click', () => setChatOpen(true));
document.getElementById('aiChatClose').addEventListener('click', () => setChatOpen(false));
chatBackdrop.addEventListener('click', () => setChatOpen(false));
document.getElementById('aiChatForm').addEventListener('submit', sendChatMessage);
chatStop.addEventListener('click', () => {
    chatStop.disabled = true;
    chatReplyController.abort();
});
chatInput.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) sendChatMessage(event);
});
chatAttach.addEventListener('click', () => chatImageInput.click());
chatImageInput.addEventListener('change', () => {
    addChatImages([...chatImageInput.files]);
    chatImageInput.value = '';
});
chatInput.addEventListener('paste', event => {
    const files = [...event.clipboardData.files];
    if (files.length) { event.preventDefault(); addChatImages(files); }
});
chatReset.addEventListener('click', async () => {
    if (chatBusy) return;
    setChatBusy(true, chatText('loading'));
    try {
        setChatConversation(await chatRequest('/api/chat/conversations', {method: 'POST'}));
        chatInput.value = '';
        clearPendingChatImages();
    } catch (error) {
        appendChatMessage('assistant', error.message, true);
    } finally { setChatBusy(false); chatInput.focus(); }
});
chatConversations.addEventListener('change', async () => {
    setChatBusy(true, chatText('loading'));
    try {
        await loadChatConversation(chatConversations.value);
        chatInput.value = '';
        clearPendingChatImages();
    } catch (error) {
        chatConversations.value = chatConversation ? chatConversation.id : '';
        appendChatMessage('assistant', error.message, true);
    } finally { setChatBusy(false); }
});
chatRefresh.addEventListener('click', async () => {
    setChatBusy(true, chatText('loading'));
    try {
        await loadAvailableChatConversation(chatConversation ? chatConversation.id : null);
    } catch (error) {
        appendChatMessage('assistant', error.message, true);
    } finally { setChatBusy(false); }
});
chatDelete.addEventListener('click', async () => {
    if (chatBusy || !chatConversation || chatConversation.external_review) return;
    const conversation = chatConversation;
    if (!confirm(chatText('deleteConfirm') + '\n\n' + (conversation.title || chatText('reset')))) return;
    setChatBusy(true, chatText('deleting'));
    try {
        await chatRequest('/api/chat/conversations/' + encodeURIComponent(conversation.id), {
            method: 'DELETE', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({revision: conversation.revision}),
        });
        clearChatExpiryTimers();
        chatConversation = null;
        chatConversationList = chatConversationList.filter(item => item.id !== conversation.id);
        localStorage.removeItem('crystal-chat-conversation');
        chatInput.value = '';
        clearPendingChatImages();
        renderChatConversations();
        showChatWelcome();
        await loadAvailableChatConversation(null);
    } catch (error) {
        appendChatMessage('assistant', error.message, true);
    } finally {
        setChatBusy(false);
        if (chatConversation) (chatConversation.external_review ? chatConversations : chatInput).focus({preventScroll: true});
    }
});
chatPanel.addEventListener('keydown', event => {
    if (event.key === 'Escape') setChatOpen(false);
    if (event.key === 'Tab' && chatSmallScreen.matches) {
        const controls = [...chatPanel.querySelectorAll('button:not(:disabled):not([hidden]), select:not(:disabled), textarea:not(:disabled)')];
        const first = controls[0], last = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    }
});
chatSmallScreen.addEventListener('change', () => {
    if (chatResizeStart) finishChatResize(chatResizeStart);
    setChatOpen(!chatPanel.hidden);
});
setChatWidth(chatWidth);
updateChatLanguage();
if (!chatSmallScreen.matches) {
    chatPanel.hidden = false;
    document.body.classList.add('ai-chat-open');
    chatLauncher.setAttribute('aria-expanded', 'true');
}
window.addEventListener('hashchange', openReviewLink);
if (!openReviewLink()) initializeChat();

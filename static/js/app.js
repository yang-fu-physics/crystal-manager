/* ============================================================
   晶体材料样品管理系统 - 前端主逻辑
   ============================================================ */

function apiFetch(url, options = {}) {
    if (options.method && !['GET', 'HEAD'].includes(options.method.toUpperCase())) {
        if (new URL(url, location.href).origin !== location.origin) throw new Error('Invalid origin');
        const headers = options.headers instanceof Headers ? Object.fromEntries(options.headers) : options.headers;
        options = {...options, mode: 'same-origin', headers: {...headers, 'X-Crystal-Request': '1'}};
    }
    return fetch(url, options);
}

// ---- State ----
let currentSampleId = null;   // 当前选中的样品 ID
let selectionRequest = 0;
let attachmentRequest = 0;
const pendingAttachmentFlags = new Set();
const pendingAttachmentClearedFlags = new Set();
const userPrecheckedAttachmentFlags = new Set();
let sampleETag = null;
let isEditing = false;        // 是否在编辑模式
let autoPhase = false;
const serverWallTime = Date.parse(document.querySelector('meta[name=server-time]')?.content + 'Z');
const clockOffset = Number.isFinite(serverWallTime) ? serverWallTime - Date.now() : null;
let isNewSample = false;      // 是否是新建样品
let originalData = null;      // 编辑前的原始数据 (用于退出编辑恢复)
let allElements = {};         // 元素摩尔质量表
let sortMode = localStorage.getItem('crystal_sort_mode') || 'date'; // 排序模式: 'date' or 'manual'
let isReorderMode = false; // 是否处于编辑顺序模式（全屏+手动排序时可激活）

// ---- i18n Dictionary ----
const translations = {
    zh: {
        classification: {
            family: "材料体系",
            parent: "母体化合物", allParents: "全部母体", unspecified: "未指定", optional: "选填",
            useTarget: "填入目标产物", checkParent: "体系已更改，请核对母体化合物。",
            compactDoping: "按掺杂状态筛选",
            invalidParent: "母体化合物最多 120 个字符，不能使用保留值 unclassified。",
            manageParents: "管理母体", editParent: "编辑母体化合物",
            parentHint: "输入新名称，或选择同体系已有母体进行合并。", confirmParent: "确认{0}母体化合物？",
            parentScope: "仅更新 {0} 体系中的 {1} 个样品。研究记录和其他体系保持不变。",
            parentConflict: "母体或样品范围已变化，请重新核对。",
            dopants: "掺杂元素",
            tags: "自定义标签",
            enterFamily: "选择或输入新体系",
            enterTag: "输入标签",
            addElement: "添加掺杂元素",
            addTag: "添加标签",
            unclassified: "未分类",
            undoped: "未掺杂",
            multi: "多元素掺杂",
            remove: "移除 {0}",
            invalidElement: "请填写元素符号，例如 Co",
            allFamilies: "全部体系",
            allDopants: "全部掺杂",
            manage: "材料体系管理",
            edit: "编辑",
            editFamily: "编辑材料体系",
            editHint: "输入新名称，或选择已有体系进行合并。",
            next: "下一步",
            invalidFamily: "请输入不同的非空名称，unclassified 为保留值",
            merge: "合并",
            rename: "重命名",
            confirm: "确认{0}材料体系？",
            scope: "同步迁移体系记录及历史。涉及 {0} 个样品，编号、附件和其他字段保持不变。",
        },
        title: "晶体材料样品管理系统",
        nav: { sampleList: "样品列表", logoutTitle: "退出登录", logout: "🔒 退出", exportTitle: "导出样品数据", export: "导出", exportPptxTitle: "导出 PPTX", exportPptx: "导出 PPTX" },
        exportSelection: { title: "选择要导出的样品", close: "关闭", selectAll: "全选筛选结果", clearAll: "清空全部已选", outside: "已选 {0} 个（当前显示 {1} 个，另有 {2} 个在筛选外）", selectedCount: "已选择 {0} 个样品", cancel: "取消", confirm: "导出" },
        sidebar: { searchPlaceholder: "搜索编号、产物、体系、标签…", clearSearch: "清除搜索", newSample: "新建样品" },
        main: { emptyStateTitle: "选择或新建一个样品", emptyStateDesc: "从左侧列表选择一个样品查看详情，或点击「新建样品」开始记录" },
        form: {
            newSampleTitle: "新建样品", editSampleTitle: "编辑样品", copySampleTitle: "复制样品 — 请输入新编号",
            copyTitle: "复制此样品的流程、产物、元素配比", copyBtn: "复制样品", cancelBtn: "退出编辑", deleteBtn: "删除", saveBtn: "保存",
            exportWordBtn: "导出 Word", exportWordTitle: "导出为 Word 文档",
            translateResultsBtn: "en to cn", translateResultsTitle: "将英文结果翻译为中文",
            translateGrowthBtn: "en to cn", translateGrowthTitle: "将英文生长流程翻译为中文",
            sections: { basicInfo: "基本信息", growthProcess: "生长流程", results: "结果", notes: "额外备注", calculator: "元素比例 & 质量计算", photos: "实物照片", xrd: "XRD 衍射分析", edx: "EDX 能谱分析", dataFiles: "数据文件 (.dat)", otherFiles: "其他文件" },
            fields: { sampleId: "样品编号", targetProduct: "目标产物", status: "状态", measurements: "测量",
                       growthMethod: "生长方法", actualProduct: "实际产物",
            documents: "文件",
                       sinteringStart: "开始烧制时间", sinteringDuration: "烧制耗时 (小时)", sinteringEnd: "结束时间",
                       sinteringNowBtn: "当前时间", sinteringNowTitle: "设为当前时间" },
            placeholders: { sampleId: "例如: CG-2026-001", targetProduct: "例如: FeSi₂", growthMethod: "例如: 自助熔剂法、CVT、固相法", actualProduct: "填写实际得到的产物", growthProcessZh: "描述晶体的生长方法、温度曲线、时间等参数...", growthProcessEn: "描述晶体的英文生长方法、温度曲线、时间等参数...", resultsZh: "实验结果描述...", resultsEn: "实验结果英文描述...", notes: "其他需要记录的信息..." },
            status: { success: "成功", fail: "失败", pending: "待定", growing: "生长中", done: "生长完成" },
            measurements: { electric: "电学测量", magnetic: "磁性测量", specificHeat: "比热测量", xrd: "XRD", edx: "EDX" },
            documents: { pdf: "PDF" },
            badges: { electric: "电", magnetic: "磁", specificHeat: "比热", xrd: "XRD", edx: "EDX" },
            calc: { symbol: "元素符号", ratio: "摩尔比", molarMass: "摩尔质量 (g/mol)", mass: "实际质量 (g)", reference: "参考", addElement: "添加元素", calcMass: "计算质量" },
            upload: { dragPhoto: "拖拽照片到此处，或", dragXrd: "拖拽 XRD 数据或谱图到此处，或", dragEdx: "拖拽 EDX 谱图到此处，或", dragData: "拖拽 .dat/.csv/.txt 文件到此处，或", dragOther: "拖拽任何其他文件到此处，或", clickUpload: "点击上传", takePhoto: "拍照上传" }
        },
        messages: {
            samplesCount: "{0} 个样品", noMatch: "没有找到匹配的样品", noSamples: "还没有样品，点击上方按钮新建",
            fetchElementsFailed: "获取元素表失败", loadListFailed: "加载样品列表失败", fetchSampleFailed: "获取样品详情失败",
            translateSourceEmpty: "请先填写源语言结果", translating: "正在翻译...", translationCompleteUnsaved: "翻译完成，尚未保存", translationFailed: "翻译失败",
            translateGrowthSourceEmpty: "请先填写源语言生长流程", growthTranslationCompleteUnsaved: "生长流程翻译完成，尚未保存", growthTranslationFailed: "生长流程翻译失败",
            enterId: "请输入样品编号", saveFailed: "保存失败", saveSuccess: "保存成功", restoredOriginal: "已恢复原始数据",
            confirmDelete: "确定要删除样品 \"{0}\" 吗？此操作不可撤销。", deleteFailed: "删除失败", deleteSuccess: "已删除样品",
            copySuccess: "已复制流程、产物、元素配比，请输入新的样品编号", addElementFirst: "请先添加元素", selectReference: "请选择一个参考元素",
            enterReferenceMass: "请输入参考元素的质量", calcFailed: "计算失败", calcSuccess: "计算完成",
            saveBeforeUpload: "请先保存样品后再上传文件", uploadFailed: "上传失败", uploadSuccess: "上传成功",
            recognizing: "正在调用 AI 识别...", recognizeFailed: "识别失败", edxSuccess: "EDX 识别完成",
            noData: "未识别到元素数据", recognizeErrorPrefix: "识别失败: ", confirmDeleteFile: "确定要删除此文件吗？", confirmLogout: "确定要退出登录吗？",
            edxHeader: { element: "元素", wt: "质量百分比 (%)", at: "原子百分比 (%)", nodata: "暂无识别数据，请点击「AI 识别」按钮", spectrum: "谱图", average: "平均值", atomicPercent: "原子百分比", weightPercent: "质量百分比" },
            aiBtn: "🤖 AI 识别", delBtn: "× 删除",
            todoSynced: "已同步到 Microsoft To Do", todoSyncFailed: "To Do 同步失败: {0}",
            exportSuccess: "导出成功", exportFailed: "导出失败",
            exportSelectionLoading: "正在加载样品列表...", exportSelectionLoadFailed: "加载样品列表失败", exportSelectionEmpty: "请至少选择一个样品",
            sortByDate: "按时间排序", sortManual: "手动排序", reorderSaved: "排序已保存", reorderFailed: "保存排序失败",
            editOrder: "✏️ 编辑顺序", doneOrder: "✅ 完成排序"
        },
        msTodo: { expired: "登录已过期，请重新登录", failed: "Microsoft To Do 操作失败", reset: "重置异常的 To Do 连接", connect: "连接 To Do", connected: "已连接 To Do", disconnect: "断开 To Do", notConfigured: "请先在 config.py 配置 MS_CLIENT_ID", confirmDisconnect: "确定要断开 Microsoft To Do 连接吗？" }
    },
    en: {
        classification: {
            family: "Family",
            parent: "Parent compound", allParents: "All parents", unspecified: "Unspecified", optional: "Optional",
            useTarget: "Use target", checkParent: "Family changed. Please check the parent compound.",
            compactDoping: "Filter by doping status",
            invalidParent: "Use at most 120 characters for the parent compound. The name unclassified is reserved.",
            manageParents: "Manage parents", editParent: "Edit parent compound",
            parentHint: "Enter a new name or merge into an existing parent in this family.", confirmParent: "Confirm parent compound change · {0}?",
            parentScope: "Update {1} samples in {0} only. Other families and the journal stay unchanged.",
            parentConflict: "Parents or sample membership changed. Please review again.",
            parentFailed: "Could not update the parent compound. Please review the change.",
            dopants: "Dopants",
            tags: "Tags",
            enterFamily: "Select or enter a family",
            enterTag: "Add a tag",
            addElement: "Add dopant",
            addTag: "Add tag",
            unclassified: "Unclassified",
            undoped: "Undoped",
            multi: "Co-doped",
            remove: "Remove {0}",
            invalidElement: "Use a valid element symbol, e.g. Co",
            allFamilies: "All families",
            allDopants: "All dopants",
            manage: "Manage families",
            edit: "Edit",
            editFamily: "Edit family",
            editHint: "Enter a new name or choose an existing family to merge.",
            next: "Next",
            invalidFamily: "Use a different nonempty name. “unclassified” is reserved.",
            merge: "Merge",
            rename: "Rename",
            confirm: "{0} sample families?",
            scope: "Move the journal and history along with {0} samples. IDs, files and other sample fields are preserved.",
        },
        title: "Crystal Sample Management",
        nav: { sampleList: "Sample List", logoutTitle: "Logout", logout: "🔒 Logout", exportTitle: "Export Sample Data", export: "Export", exportPptxTitle: "Export PPTX", exportPptx: "Export PPTX" },
        exportSelection: { title: "Select Samples to Export", close: "Close", selectAll: "Select filtered", clearAll: "Clear all selected", outside: "{0} selected ({1} visible, {2} outside filters)", selectedCount: "{0} samples selected", cancel: "Cancel", confirm: "Export" },
        sidebar: { searchPlaceholder: "Search ID, product, family, tags…", clearSearch: "Clear", newSample: "New Sample" },
        main: { emptyStateTitle: "Select or Create a Sample", emptyStateDesc: "Select a sample from the list to view details, or click 'New Sample'." },
        form: {
            newSampleTitle: "New Sample", editSampleTitle: "Edit Sample", copySampleTitle: "Copy Sample — Enter New ID",
            copyTitle: "Copy process, product, and elemental ratios", copyBtn: "Copy", cancelBtn: "Cancel", deleteBtn: "Delete", saveBtn: "Save",
            exportWordBtn: "Export Word", exportWordTitle: "Export to Word",
            translateResultsBtn: "cn to en", translateResultsTitle: "Translate Chinese results to English",
            translateGrowthBtn: "cn to en", translateGrowthTitle: "Translate Chinese growth process to English",
            sections: { basicInfo: "Basic Info", growthProcess: "Growth Process", results: "Results", notes: "Notes", calculator: "Element Ratios & Mass", photos: "Photos", xrd: "XRD Analysis", edx: "EDX Analysis", dataFiles: "Data Files (.dat)", otherFiles: "Other Files" },
            fields: { sampleId: "Sample ID", targetProduct: "Target Product", status: "Status", measurements: "Measurements",
                       growthMethod: "Growth Method", actualProduct: "Actual Product",
            documents: "Files",
                       sinteringStart: "Sintering Start", sinteringDuration: "Duration (hours)", sinteringEnd: "End Time",
                       sinteringNowBtn: "Now", sinteringNowTitle: "Set to current time" },
            placeholders: { sampleId: "e.g., CG-2026-001", targetProduct: "e.g., FeSi₂", growthMethod: "e.g., Self-flux, CVT, solid-state synthesis", actualProduct: "Enter the product actually obtained", growthProcessZh: "Describe the growth method, temp profile, time, etc...", growthProcessEn: "Describe the English growth method, temp profile, time, etc...", resultsZh: "Chinese experiment results...", resultsEn: "Experiment results...", notes: "Any other notes..." },
            status: { success: "Success", fail: "Fail", pending: "Pending", growing: "Growing", done: "Done" },
            measurements: { electric: "Electric", magnetic: "Magnetic", specificHeat: "Specific heat", xrd: "XRD", edx: "EDX" },
            documents: { pdf: "PDF" },
            badges: { electric: "Elec", magnetic: "Mag", specificHeat: "Heat", xrd: "XRD", edx: "EDX" },
            calc: { symbol: "Symbol", ratio: "Mol Ratio", molarMass: "Molar Mass (g/mol)", mass: "Actual Mass (g)", reference: "Ref", addElement: "Add Element", calcMass: "Calculate Mass" },
            upload: { dragPhoto: "Drag photos here, or ", dragXrd: "Drag XRD data or spectra here, or ", dragEdx: "Drag EDX spectra here, or ", dragData: "Drag .dat/.csv/.txt files here, or ", dragOther: "Drag any other files here, or ", clickUpload: "Click to Select", takePhoto: "Take Photo" }
        },
        messages: {
            samplesCount: "{0} Samples", noMatch: "No matching samples found", noSamples: "No samples yet, create one.",
            fetchElementsFailed: "Failed to fetch elements", loadListFailed: "Failed to load sample list", fetchSampleFailed: "Failed to fetch sample details",
            translateSourceEmpty: "Please enter results in the source language first", translating: "Translating...", translationCompleteUnsaved: "Translation complete, not saved", translationFailed: "Translation failed",
            translateGrowthSourceEmpty: "Please enter the growth process in the source language first", growthTranslationCompleteUnsaved: "Growth process translation complete, not saved", growthTranslationFailed: "Growth process translation failed",
            enterId: "Please enter Sample ID", saveFailed: "Failed to save", saveSuccess: "Saved successfully", restoredOriginal: "Restored original data",
            confirmDelete: "Are you sure you want to delete sample \"{0}\"? This action cannot be undone.", deleteFailed: "Failed to delete", deleteSuccess: "Sample deleted",
            copySuccess: "Copied process, product, and ratios. Please enter a new ID.", addElementFirst: "Add an element first", selectReference: "Select a reference element",
            enterReferenceMass: "Enter the reference mass", calcFailed: "Calculation failed", calcSuccess: "Calculation complete",
            saveBeforeUpload: "Please save the sample before uploading files", uploadFailed: "Upload failed", uploadSuccess: "Upload successful",
            recognizing: "Calling AI for recognition...", recognizeFailed: "Recognition failed", edxSuccess: "EDX Recognition complete",
            noData: "No element data identified", recognizeErrorPrefix: "Recognition failed: ", confirmDeleteFile: "Are you sure you want to delete this file?", confirmLogout: "Are you sure you want to logout?",
            edxHeader: { element: "Element", wt: "Weight %", at: "Atomic %", nodata: "No data, click 'AI Recognition' button", spectrum: "Spectrum", average: "Average", atomicPercent: "Atomic %", weightPercent: "Weight %" },
            aiBtn: "🤖 AI Recognize", delBtn: "× Delete",
            todoSynced: "Synced to Microsoft To Do", todoSyncFailed: "To Do sync failed: {0}",
            exportSuccess: "Export successful", exportFailed: "Export failed",
            exportSelectionLoading: "Loading sample list...", exportSelectionLoadFailed: "Failed to load sample list", exportSelectionEmpty: "Select at least one sample",
            sortByDate: "Sort by Date", sortManual: "Manual Sort", reorderSaved: "Sort order saved", reorderFailed: "Failed to save sort order",
            editOrder: "✏️ Edit Order", doneOrder: "✅ Done"
        },
        msTodo: { expired: "Session expired. Please sign in again.", failed: "Microsoft To Do request failed", reset: "Reset invalid To Do connection", connect: "Connect To Do", connected: "Connected", disconnect: "Disconnect To Do", notConfigured: "Please configure MS_CLIENT_ID in config.py", confirmDisconnect: "Disconnect Microsoft To Do?" }
    }
};

let currentLang = localStorage.getItem('crystal_lang') || 'zh'; // 默认中文
let pendingExportFormat = null;
let exportSelectionSamples = [];
let exportSelectionBusy = false;
let exportSelectionRequestId = 0;

function t(path, ...args) {
    let result = path.split('.').reduce((obj, key) => (obj && obj[key] !== undefined) ? obj[key] : null, translations[currentLang]);
    if (result === null) {
        result = path.split('.').reduce((obj, key) => (obj && obj[key] !== undefined) ? obj[key] : null, translations['zh']); // Fallback
        if (result === null) return path;
    }
    if (args.length > 0) {
        args.forEach((arg, i) => { result = result.replace(`{${i}}`, arg); });
    }
    return result;
}

function updateI18n() {
    // 翻译常规元素的 textContent
    document.querySelectorAll('[data-i18n]').forEach(el => {
        el.innerHTML = t(el.getAttribute('data-i18n'));
    });
    // 翻译 placeholder
    document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
        el.placeholder = t(el.getAttribute('data-i18n-placeholder'));
    });
    // 翻译 title
    document.querySelectorAll('[data-i18n-title]').forEach(el => {
        el.title = t(el.getAttribute('data-i18n-title'));
    });
    // 翻译混合属性 (e.g. data-i18n-attr="content|description")
    document.querySelectorAll('[data-i18n-attr]').forEach(el => {
        const rules = el.getAttribute('data-i18n-attr').split(',');
        rules.forEach(rule => {
            const [attrName, transKey] = rule.split('|');
            if (attrName && transKey) el.setAttribute(attrName, t(transKey));
        });
    });
    
    // 更新动态文本（如样品数量、表单标题、空列表提示）
    updateFilters();
    journal.language();
    renderChips();
    if(sampleCountEl && sampleCountEl.dataset.count !== undefined) {
        sampleCountEl.textContent = t('messages.samplesCount', sampleCountEl.dataset.count);
    }
    if(isEditing && currentSampleId) {
        formTitle.textContent = t('form.editSampleTitle');
    } else if (isNewSample) {
        if(document.getElementById('copyBtn').style.display === 'none') {
             formTitle.textContent = t('form.newSampleTitle');
        } else {
             // Form is in "Copy" mode but not saved yet, we let it be handled when needed or keep "newSampleTitle" 
        }
    }
    
    // 重新渲染可能的动态块
    if(originalData) {
         renderEdxList(originalData.edx_images || []);
    }

    updateResultsLanguageUI();
    updateGrowthLanguageUI();
    if (pendingExportFormat) updateExportSelectionCount();
    updateChatLanguage();
}

function updateResultsLanguageUI() {
    if (!resultsZhFieldInput || !resultsEnFieldInput) return;

    const showChinese = currentLang === 'zh';
    resultsZhFieldInput.hidden = !showChinese;
    resultsEnFieldInput.hidden = showChinese;
    autoResizeTextarea(showChinese ? resultsZhFieldInput : resultsEnFieldInput);
}

function updateGrowthLanguageUI() {
    if (!growthProcessZhFieldInput || !growthProcessEnFieldInput) return;

    const showChinese = currentLang === 'zh';
    growthProcessZhFieldInput.hidden = !showChinese;
    growthProcessEnFieldInput.hidden = showChinese;
    autoResizeTextarea(showChinese ? growthProcessZhFieldInput : growthProcessEnFieldInput);
}

function toggleLanguage() {
    currentLang = currentLang === 'zh' ? 'en' : 'zh';
    localStorage.setItem('crystal_lang', currentLang);
    updateI18n();
    loadSampleList(searchInput.value);
}


// ---- DOM Elements ----
const sampleList = document.getElementById('sampleList');
const sampleForm = document.getElementById('sampleForm');
const emptyState = document.getElementById('emptyState');
const searchInput = document.getElementById('searchInput');
const clearSearchBtn = document.getElementById('clearSearchBtn');
const newSampleBtn = document.getElementById('newSampleBtn');
const fullscreenListBtn = document.getElementById('fullscreenListBtn');
const saveBtn = document.getElementById('saveBtn');
const cancelBtn = document.getElementById('cancelBtn');
const deleteBtn = document.getElementById('deleteBtn');
const copyBtn = document.getElementById('copyBtn');
const exportWordBtn = document.getElementById('exportWordBtn');
const exportSelectionModal = document.getElementById('exportSelectionModal');
const exportSelectionList = document.getElementById('exportSelectionList');
const exportSelectionCount = document.getElementById('exportSelectionCount');
const exportSelectionSelectAllBtn = document.getElementById('exportSelectionSelectAllBtn');
const exportSelectionClearAllBtn = document.getElementById('exportSelectionClearAllBtn');
const exportSelectionCloseBtn = document.getElementById('exportSelectionCloseBtn');
const exportSelectionCancelBtn = document.getElementById('exportSelectionCancelBtn');
const exportSelectionConfirmBtn = document.getElementById('exportSelectionConfirmBtn');
const prevBtn = document.getElementById('prevBtn');
const nextBtn = document.getElementById('nextBtn');
const formTitle = document.getElementById('formTitle');
const sampleCountEl = document.getElementById('sampleCount');

// Form fields
const sampleIdInput = document.getElementById('sampleId');
const targetProductInput = document.getElementById('targetProduct');
const growthMethodInput = document.getElementById('growthMethod');
const actualProductInput = document.getElementById('actualProduct');
const growthProcessZhFieldInput = document.getElementById('growthProcessZhField');
const growthProcessEnFieldInput = document.getElementById('growthProcessEnField');
const resultsZhFieldInput = document.getElementById('resultsZhField');
const resultsEnFieldInput = document.getElementById('resultsEnField');
const translateResultsBtn = document.getElementById('translateResultsBtn');
const translateGrowthBtn = document.getElementById('translateGrowthBtn');
const notesFieldInput = document.getElementById('notesField');
const toggleSuccess = document.getElementById('toggleSuccess');
const toggleFail = document.getElementById('toggleFail');
const togglePending = document.getElementById('togglePending');
const toggleElectric = document.getElementById('toggleElectric');
const toggleMagnetic = document.getElementById('toggleMagnetic');
const toggleSpecificHeat = document.getElementById('toggleSpecificHeat');
const toggleXRD = document.getElementById('toggleXRD');
const toggleEDX = document.getElementById('toggleEDX');
const togglePDF = document.getElementById('togglePDF');
const toggleGrowing = document.getElementById('toggleGrowing');
const toggleDone = document.getElementById('toggleDone');

// Sintering time
const sinteringStartInput = document.getElementById('sinteringStart');
const sinteringDurationInput = document.getElementById('sinteringDuration');
const sinteringEndInput = document.getElementById('sinteringEnd');
const btnNow = document.getElementById('btnNow');

// Element calculator
const elementTableBody = document.getElementById('elementTableBody');
const addElementBtn = document.getElementById('addElementBtn');
const calculateBtn = document.getElementById('calculateBtn');

// Upload zones
const photoUploadZone = document.getElementById('photoUploadZone');
const photoInput = document.getElementById('photoInput');
const photoGrid = document.getElementById('photoGrid');

const edxUploadZone = document.getElementById('edxUploadZone');
const edxInput = document.getElementById('edxInput');
const edxList = document.getElementById('edxList');

const xrdUploadZone = document.getElementById('xrdUploadZone');
const xrdInput = document.getElementById('xrdInput');
const xrdList = document.getElementById('xrdList');

const dataUploadZone = document.getElementById('dataUploadZone');
const dataInput = document.getElementById('dataInput');
const dataFileList = document.getElementById('dataFileList');

const otherUploadZone = document.getElementById('otherUploadZone');
const otherInput = document.getElementById('otherInput');
const otherFileList = document.getElementById('otherFileList');

// Modal
const imageModal = document.getElementById('imageModal');
const modalImage = document.getElementById('modalImage');
const modalCloseBtn = document.getElementById('modalCloseBtn');

// Classification controls share the same saved list used by the sidebar.
const familyInput = document.getElementById('family');
const parentInput = document.getElementById('parentCompound');
const parentButton = document.getElementById('byParent');
const undopedButton = document.getElementById('undoped');
const familyButton = document.getElementById('byFamily');
const dopantButton = document.getElementById('byDopant');
const filterMenu = document.getElementById('classificationMenu');
const familyDialog = document.getElementById('familyDialog');
let familyFilter = '', parentFilter = '', dopantFilter = '';
let menuAnchor;
let catalog = [];
let listRequest = 0;
let chipValues = {dopants: null, tags: []};

function classificationText(key, ...args) {
    return t('classification.' + key, ...args);
}

function renderChips() {
    undopedButton.setAttribute('aria-pressed', String(chipValues.dopants?.length === 0));
    for (const key of ['dopants', 'tags']) {
        const input = document.getElementById(key);
        const chips = input.parentNode.querySelector('.chips');
        input.placeholder = chipValues[key] === null ? classificationText('unclassified') :
            key === 'tags' && !chipValues.tags.length ? classificationText('enterTag') : '';
        chips.replaceChildren();
        for (const value of chipValues[key] || []) {
            const chip = document.createElement('span');
            chip.className = key === 'dopants' ? 'chip element-chip' : 'chip';
            const remove = document.createElement('button');
            remove.title = classificationText('remove', value);
            remove.setAttribute('aria-label', remove.title);
            remove.textContent = '×';
            const label = document.createElement('span');
            label.textContent = value;
            chip.append(label, remove);
            remove.onclick = () => {
                chipValues[key] = chipValues[key].filter(v => v !== value);
                if (key === 'dopants' && !chipValues[key].length) chipValues[key] = null;
                renderChips();
            };
            chips.append(chip);
        }
    }
}

function suggestParents() {
    const family = familyInput.value.trim();
    const names = new Set(catalog.filter(s => s.family === family && s.parent_compound).map(s => s.parent_compound));
    document.getElementById('parentOptions').replaceChildren(...Array.from(names, v => new Option(v, v)));
}

function fillClassification({family = '', parent_compound = '', dopants = null, tags = []}) {
    familyInput.value = family;
    parentInput.value = parent_compound;
    suggestParents();
    journal.sampleLink();
    chipValues = {dopants: dopants && [...dopants], tags: [...tags]};
    document.getElementById('dopants').value = '';
    document.getElementById('tags').value = '';
    renderChips();
}

function addChip(key) {
    const input = document.getElementById(key);
    let value = input.value.trim();
    if (!value) return true;
    if (key === 'dopants') {
        value = Object.keys(allElements).find(el => el.toLowerCase() === value.toLowerCase());
        if (!value) {
            showToast(classificationText('invalidElement'), 'warning');
            input.focus();
            return false;
        }
    }
    chipValues[key] = [...new Set([...(chipValues[key] || []), value])];
    if (key === 'dopants') chipValues[key].sort();
    input.value = '';
    renderChips();
    return true;
}

function byFrequency([a, countA], [b, countB]) {
    return countB - countA || a.localeCompare(b);
}

function familyOptions(samples, field = 'family') {
    const counts = new Map();
    let unknown = 0;
    for (const sample of samples) {
        const family = sample[field];
        if (family) counts.set(family, (counts.get(family) || 0) + 1);
        else unknown++;
    }
    const options = new Map([['', samples.length]]);
    for (const [key, n] of [...counts].sort(byFrequency)) options.set(key, n);
    if (unknown) options.set('unclassified', unknown);
    return options;
}

function dopantOptions(samples) {
    const counts = new Map();
    let unknown = 0, undoped = 0, multi = 0;
    for (const {dopants} of samples) {
        if (!dopants) unknown++;
        else if (!dopants.length) undoped++;
        else if (dopants.length > 1) multi++;
        for (const key of dopants || []) counts.set(key, (counts.get(key) || 0) + 1);
    }
    const options = new Map([['', samples.length]]);
    if (unknown) options.set('unclassified', unknown);
    if (undoped) options.set('undoped', undoped);
    for (const [key, n] of [...counts].sort(byFrequency)) options.set(key, n);
    if (multi) options.set('multi', multi);
    return options;
}

function matchesFamily(s, family) {
    return !family || (s.family || 'unclassified') === family;
}

function hasParents(samples, family) {
    return !!family && family !== 'unclassified' && samples.some(s => s.parent_compound);
}

function matchesParent(s, key) {
    return !key || (s.parent_compound || 'unclassified') === key;
}

function matchesDopant(s, key) {
    if (!key) return true;
    if (key === 'unclassified') return s.dopants == null;
    if (key === 'undoped') return s.dopants?.length === 0;
    if (key === 'multi') return s.dopants?.length > 1;
    return s.dopants?.includes(key);
}

function filterLabel(key, type) {
    if (!key) return classificationText({family: 'allFamilies', parent: 'allParents', dopant: 'allDopants'}[type]);
    if (key === 'unclassified') return classificationText(type === 'parent' ? 'unspecified' : key);
    if (type === 'dopant' && ['undoped', 'multi'].includes(key)) return classificationText(key);
    return key;
}

function updateFilters() {
    const samples = catalog.filter(s => matchesFamily(s, familyFilter));
    parentButton.hidden = !hasParents(samples, familyFilter);
    const compact = !parentButton.hidden && !dopantFilter && !samples.some(s => s.dopants?.length);
    dopantButton.classList.toggle('compact', compact);
    for (const [button, key, type] of [[familyButton, familyFilter, 'family'], [parentButton, parentFilter, 'parent'],
                                       [dopantButton, dopantFilter, 'dopant']]) {
        button.firstElementChild.textContent = button.title = compact && button === dopantButton
            ? classificationText('compactDoping') : filterLabel(key, type);
        button.classList.toggle('selected', !!key);
    }
    journal.filters();
}

function showFilterMenu(button) {
    const family = button === familyButton, parent = button === parentButton;
    const samples = catalog.filter(s => matchesFamily(s, familyFilter));
    const options = family ? familyOptions(catalog) : parent ? familyOptions(samples, 'parent_compound')
        : dopantOptions(samples.filter(s => matchesParent(s, parentFilter)));
    filterMenu.replaceChildren();
    let firstElement = true;
    for (const [key, count] of options) {
        const isElement = button === dopantButton && !['', 'unclassified', 'undoped', 'multi'].includes(key);
        if ((button === dopantButton && key === 'multi') || (firstElement && isElement)) {
            filterMenu.append(document.createElement('hr'));
            firstElement = false;
        }
        const option = document.createElement('button');
        const label = document.createElement('span');
        label.textContent = option.title = filterLabel(key, family ? 'family' : parent ? 'parent' : 'dopant');
        const number = document.createElement('small');
        number.textContent = count;
        option.append(label, number);
        option.classList.toggle('selected', key === (family ? familyFilter : parent ? parentFilter : dopantFilter));
        option.onclick = () => {
            filterMenu.hidden = true;
            if (family) {
                if (key !== familyFilter) parentFilter = '';
                familyFilter = key;
            } else if (parent) parentFilter = key;
            else dopantFilter = key;
            loadSampleList(searchInput.value);
        };
        filterMenu.append(option);
    }
    positionMenu(button);
}

function positionMenu(button) {
    menuAnchor = button;
    const rect = button.getBoundingClientRect();
    const width = Math.min(innerWidth - 24, Math.max(210, rect.width));
    const left = button === dopantButton && innerWidth <= 600 ? rect.right - width : rect.left;
    filterMenu.style.width = width + 'px';
    filterMenu.style.left = Math.max(12, Math.min(innerWidth - 12 - width, left)) + 'px';
    const above = rect.top - 12, below = innerHeight - rect.bottom - 12;
    filterMenu.style.maxHeight = Math.min(380, Math.max(above, below)) + 'px';
    filterMenu.hidden = false;
    const height = filterMenu.offsetHeight;
    filterMenu.style.top = (below >= height || below >= above ? rect.bottom + 5 : rect.top - height - 5) + 'px';
    filterMenu.scrollTop = 0;
}

function classificationBadges(sample) {
    const family = sample.family ? '<span class="family-mark">' + escapeHtml(sample.family) + '</span>' : '';
    const dopants = sample.dopants ? '<span class="dopant-mark">' +
        escapeHtml(sample.dopants.join(' + ') || classificationText('undoped')) + '</span>' : '';
    const tags = (sample.tags || []).map(tag => '<span>' + escapeHtml(tag) + '</span>').join('');
    const parent = sample.parent_compound ? '<span class="parent-mark">' + escapeHtml(sample.parent_compound) + '</span>' : '';
    return family + parent + dopants + tags;
}

function hasListFilter() {
    return Boolean(familyFilter || parentFilter || dopantFilter || searchInput.value.trim());
}

function suggestChips(input) {
    const key = input.id;
    const query = input.value.trim().toLowerCase();
    const choices = key === 'tags' ? new Set(catalog.flatMap(s => s.tags)) : Object.keys(allElements);
    filterMenu.replaceChildren();
    for (const value of choices) {
        const text = value.toLowerCase();
        if (chipValues[key]?.includes(value)) continue;
        if (!(key === 'tags' ? text.includes(query) : text.startsWith(query))) continue;
        const option = document.createElement('button');
        option.textContent = value;
        option.onclick = () => {
            input.value = value;
            addChip(key);
            filterMenu.hidden = true;
        };
        filterMenu.append(option);
    }
    if (filterMenu.childElementCount) positionMenu(input.parentNode);
    else filterMenu.hidden = true;
}

function bindClassification() {
    familyInput.addEventListener('input', suggestParents);
    familyInput.addEventListener('change', () => {
        if (parentInput.value.trim()) showToast(classificationText('checkParent'), 'warning');
    });
    document.getElementById('useTarget').onclick = () => {
        const target = targetProductInput.value.trim();
        if (target && parentInput.value !== target) {
            parentInput.value = target;
            parentInput.dispatchEvent(new Event('input', {bubbles: true}));
        }
        parentInput.focus();
    };
    undopedButton.onclick = () => {
        chipValues.dopants = chipValues.dopants?.length === 0 ? null : [];
        document.getElementById('dopants').value = '';
        renderChips();
    };
    for (const key of ['tags', 'dopants']) {
        const input = document.getElementById(key);
        input.parentNode.onclick = event => {
            const plus = event.target.closest('.add-chip');
            if (!plus && event.target !== input.parentNode) return;
            if (plus && input.value.trim()) {
                filterMenu.hidden = true;
                addChip(key);
                return;
            }
            input.focus();
            suggestChips(input);
        };
        input.onkeydown = event => {
            if (event.key === 'Enter' && !event.isComposing) {
                event.preventDefault();
                filterMenu.hidden = true;
                addChip(key);
            }
        };
        input.oninput = input.onclick = () => suggestChips(input);
    }
    for (const button of [familyButton, parentButton, dopantButton]) {
        button.onclick = () => {
            if (!filterMenu.hidden && menuAnchor === button) filterMenu.hidden = true;
            else showFilterMenu(button);
        };
    }
    document.addEventListener('pointerdown', event => {
        if (filterMenu.hidden || filterMenu.contains(event.target)) return;
        if ([familyButton, parentButton, dopantButton].includes(menuAnchor) && menuAnchor.contains(event.target)) return;
        filterMenu.hidden = true;
    });
    window.addEventListener('resize', () => filterMenu.hidden = true);
    document.addEventListener('scroll', event => {
        if (!filterMenu.contains(event.target)) filterMenu.hidden = true;
    }, true);
    document.getElementById('manageFamilies').onclick = () => manageFamilies();
    familyDialog.querySelector('h3 button').onclick = () => familyDialog.close();
}

async function manageFamilies(retry, scope = '') {
    const title = document.getElementById('familyDialogTitle');
    const body = document.getElementById('familyDialogBody');
    const error = familyDialog.querySelector('[role=alert]');
    const wasOpen = familyDialog.open;
    if (!retry && !await loadSampleList(searchInput.value, true)) return;
    const scoped = scope ? catalog.filter(s => s.family === scope && s.parent_compound) : [];
    const entries = scope ? [...familyOptions(scoped, 'parent_compound')].filter(([key]) => key)
        .map(([name, count]) => ({name, count})) : await journal.families();
    if (!entries || (wasOpen && !familyDialog.open)) return;
    const counts = new Map(entries.map(row => [row.name, row.count]));
    const versions = new Map(entries.map(row => [row.name, row.version]));
    title.textContent = scope ? scope + ' · ' + classificationText('manageParents') : classificationText('manage');
    error.textContent = '';
    body.textContent = counts.size || scope ? '' : classificationText('enterFamily');
    for (const [source, count] of counts) {
        const row = document.createElement('div');
        row.className = 'family-action';
        row.innerHTML = '<strong>' + escapeHtml(source) + '</strong><small>' + t('messages.samplesCount', count) +
            '</small><button class="btn-outline">' + classificationText('edit') + '</button>';
        row.querySelector('button').onclick = () => edit(source);
        if (!scope) {
            if (catalog.some(s => s.family === source && s.parent_compound)) {
                const parents = document.createElement('button');
                parents.className = 'btn-outline';
                parents.textContent = classificationText('manageParents');
                parents.onclick = () => manageFamilies(null, source);
                row.append(parents);
            }
            journal.management(row, source, count, versions.get(source));
        }
        body.append(row);
    }
    if (scope) {
        const back = document.createElement('button');
        back.className = 'btn-outline';
        back.textContent = '‹ ' + classificationText('manage');
        back.onclick = () => manageFamilies();
        body.append(back);
    }
    if (!familyDialog.open) familyDialog.showModal();
    if (retry) {
        if (counts.has(retry.source)) confirmFamily(retry.source, retry.target);
        error.textContent = retry.message;
    }

    function actions(label, cancel, next) {
        const footer = document.createElement('footer');
        footer.innerHTML = '<button class="btn-outline">' + t('exportSelection.cancel') +
            '</button><button class="btn-primary">' + label + '</button>';
        footer.firstChild.onclick = cancel;
        footer.lastChild.onclick = next;
        body.append(footer);
    }

    function edit(source) {
        title.textContent = classificationText(scope ? 'editParent' : 'editFamily');
        error.textContent = '';
        body.innerHTML = '<strong>' + escapeHtml(source) + '</strong><input type="text" list="mergeFamilies"><datalist id="mergeFamilies"></datalist><p>' +
            classificationText(scope ? 'parentHint' : 'editHint') + '</p>';
        const input = body.querySelector('input');
        body.querySelector('datalist').replaceChildren(...[...counts.keys()].filter(k => k !== source).map(k => new Option(k, k)));
        input.value = source;
        input.setAttribute('aria-label', title.textContent);
        input.select();
        actions(classificationText('next'), () => manageFamilies(null, scope), () => {
            const target = input.value.trim();
            if (scope && [...target].length > 120) {
                error.textContent = classificationText('invalidParent');
                return;
            }
            if (!target || target === source || target === 'unclassified') {
                error.textContent = classificationText('invalidFamily');
                return;
            }
            confirmFamily(source, target);
        });
    }

    function confirmFamily(source, target) {
        const current = counts;
        if (!current.has(source)) {
            manageFamilies();
            return;
        }
        const n = current.get(source), m = current.get(target) || 0;
        const merge = current.has(target);
        const operation = classificationText(merge ? 'merge' : 'rename');
        title.textContent = classificationText(scope ? 'confirmParent' : 'confirm', operation);
        error.textContent = '';
        const group = (name, count) => '<div><strong>' + escapeHtml(name) + '</strong><small>' +
            t('messages.samplesCount', count) + '</small></div>';
        body.innerHTML = '<div class="family-merge">' + group(source, n) + (merge ? '＋' + group(target, m) : '') +
            ' → ' + group(target, n + m) + '</div><p></p>';
        body.querySelector('p').textContent = scope ? classificationText('parentScope', scope, n) : classificationText('scope', n);
        const source_version = versions.get(source), target_version = versions.get(target);
        if (!scope && source_version && target_version) body.append(t('journal.mergeWarning'));
        actions(operation, () => edit(source), async event => {
            if (!scope && !journal.allowManagement(source, target)) return;
            const confirm = event.currentTarget;
            confirm.disabled = true;
            const original = originalData;
            const version = sampleETag;
            try {
                const ids = name => scoped.filter(s => s.parent_compound === name).map(s => s.id);
                const range = scope ? {family: scope, source_ids: ids(source), target_ids: ids(target)}
                    : {source_version, target_version, source_count: n, target_count: m};
                const response = await apiFetch(scope ? '/api/families/parents/rename' : '/api/families/rename', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json', ...(version ? {'If-Match': version} : {})},
                    body: JSON.stringify({source, target, merge, ...range, sample_id: currentSampleId})
                });
                const result = await response.json();
                if (response.status === 409) {
                    if (!await loadSampleList(searchInput.value, true)) return;
                    if (!familyDialog.open || !confirm.isConnected) return;
                    const message = scope ? classificationText('parentConflict') : t('journal.mergeConflict');
                    await manageFamilies({source, target, message}, scope);
                    return;
                }
                if (!response.ok) {
                    if (scope && currentLang === 'en') throw new Error(classificationText('parentFailed'));
                    throw new Error(journal.errorMessage(result.error));
                }
                if (original === originalData && version === sampleETag && sampleVersion(response)) {
                    const input = scope ? parentInput : familyInput;
                    if (input.value.trim() === source && (!scope || familyInput.value.trim() === scope)) input.value = target;
                    original[scope ? 'parent_compound' : 'family'] = target;
                    original.updated_at = result.updated_at;
                    sampleETag = sampleVersion(response);
                }
                if (scope) {
                    familyFilter = scope;
                    parentFilter = target;
                } else if (familyFilter === source) familyFilter = target;
                familyDialog.close();
                journal.sampleLink();
                await loadSampleList(searchInput.value, true);
                if (!scope) journal.renamed(source, target);
            } catch (err) {
                error.textContent = err.message;
            } finally {
                confirm.disabled = false;
            }
        });
    }
}

// ---- Init ----
document.addEventListener('DOMContentLoaded', async () => {
    updateI18n(); // 初始化语言界面
    // 获取元素表
    try {
        const resp = await fetch('/api/elements');
        allElements = await resp.json();
    } catch (e) {
        console.error(t('messages.fetchElementsFailed'), e);
    }

    loadSampleList();
    syncGrowingTasks();
    bindClassification();
    bindEvents();
    bindTextareaResize();
    setInterval(refreshSintering, 15000);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshSintering(); });
    checkMsStatus(); // 检查 Microsoft To Do 连接状态
});

// ============================================================
// To Do Sync
// ============================================================
async function syncGrowingTasks() {
    try {
        const resp = await apiFetch('/api/samples/sync_todo', { method: 'POST' });
        if (resp.ok) {
            const data = await resp.json();
            if (data.success && data.completed_samples && data.completed_samples.length > 0) {
                const ids = data.completed_samples.join(', ');
                showToast(`样品 ${ids} 已生长完成！已自动更新。`, 'success');
                await loadSampleList(searchInput.value, true);
                const id = currentSampleId;
                if (id && data.completed_samples.includes(id)) {
                    const original = originalData;
                    const version = sampleETag;
                    const detail = await fetch(`/api/samples/${encodeURIComponent(id)}`);
                    if (!detail.ok) throw new Error(t('messages.fetchSampleFailed'));
                    const saved = await detail.json();
                    if (original !== originalData || version !== sampleETag || id !== currentSampleId ||
                        saved.status_auto || saved.is_successful !== 4 || sampleForm.style.display === 'none') return;
                    const expected = {...original, is_successful: 4};
                    delete expected.status_auto;
                    if (JSON.stringify(saved) !== JSON.stringify(expected)) return;
                    originalData = saved;
                    sampleETag = sampleVersion(detail);
                    if (autoPhase || toggleGrowing.classList.contains('active')) {
                        autoPhase = false;
                        for (const button of [toggleSuccess, toggleFail, togglePending, toggleGrowing, toggleDone]) {
                            button.classList.toggle('active', button === toggleDone);
                        }
                    }
                }
            }
        }
    } catch (e) {
        console.error("Sync To Do failed:", e);
    }
}

// ============================================================
// Event Binding
// ============================================================
function bindEvents() {
    // Search
    searchInput.addEventListener('input', debounce(() => {
        clearSearchBtn.classList.toggle('visible', searchInput.value.length > 0);
        loadSampleList(searchInput.value);
    }, 300));

    clearSearchBtn.addEventListener('click', () => {
        searchInput.value = '';
        clearSearchBtn.classList.remove('visible');
        loadSampleList();
    });

    // New sample
    newSampleBtn.addEventListener('click', () => createNewSample());

    // Fullscreen list toggle
    if (fullscreenListBtn) {
        fullscreenListBtn.addEventListener('click', () => {
            const sidebar = document.getElementById('sidebar');
            const icon = document.getElementById('fullscreenIcon');
            sidebar.classList.toggle('is-fullscreen');
            
            if (sidebar.classList.contains('is-fullscreen')) {
                fullscreenListBtn.title = '退出全屏';
                icon.innerHTML = '<path d="M8 3v3a2 2 0 0 1-2 2H3m18 0h-3a2 2 0 0 1-2-2V3m0 18v-3a2 2 0 0 1 2-2h3M3 16h3a2 2 0 0 1 2 2v3"/>';
            } else {
                fullscreenListBtn.title = '全屏显示';
                icon.innerHTML = '<path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"/>';
                // 退出全屏时自动退出编辑排序模式
                if (isReorderMode) {
                    isReorderMode = false;
                    updateReorderBtn();
                }
            }
            // 切换全屏时重新渲染列表
            loadSampleList(searchInput.value);
        });
    }

    // Sample list click - event delegation (handles special chars in IDs)
    sampleList.addEventListener('click', async (e) => {
        const item = e.target.closest('.sample-item');
        if (item && item.dataset.id) {
            if (!await selectSample(item.dataset.id)) return;
            // Exit fullscreen if active
            const sidebar = document.getElementById('sidebar');
            if (sidebar.classList.contains('is-fullscreen') && fullscreenListBtn) {
                sidebar.classList.remove('is-fullscreen');
                fullscreenListBtn.title = '全屏显示';
                document.getElementById('fullscreenIcon').innerHTML = '<path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"/>';
            }
        }
    });

    // Save / Cancel / Delete / Copy / Prev / Next
    saveBtn.addEventListener('click', () => saveSample());
    cancelBtn.addEventListener('click', () => cancelEdit());
    deleteBtn.addEventListener('click', () => deleteSample());
    copyBtn.addEventListener('click', () => copySample());
    if (translateResultsBtn) {
        translateResultsBtn.addEventListener('click', () => translateResults());
    }
    if (translateGrowthBtn) {
        translateGrowthBtn.addEventListener('click', () => translateGrowthProcess());
    }
    if (exportWordBtn) {
        exportWordBtn.addEventListener('click', () => {
            if (!currentSampleId) return;
            window.location.href = `/api/samples/${encodeURIComponent(currentSampleId)}/export_word?lang=${currentLang}`;
        });
    }
    if (exportSelectionSelectAllBtn) {
        exportSelectionSelectAllBtn.addEventListener('click', () => setExportSelectionChecked(true));
    }
    if (exportSelectionClearAllBtn) {
        exportSelectionClearAllBtn.addEventListener('click', () => setExportSelectionChecked(false));
    }
    if (exportSelectionCloseBtn) {
        exportSelectionCloseBtn.addEventListener('click', closeExportSelection);
    }
    if (exportSelectionCancelBtn) {
        exportSelectionCancelBtn.addEventListener('click', closeExportSelection);
    }
    if (exportSelectionConfirmBtn) {
        exportSelectionConfirmBtn.addEventListener('click', () => confirmExportSelection());
    }
    if (exportSelectionModal) {
        exportSelectionModal.addEventListener('click', (event) => {
            if (event.target === exportSelectionModal) closeExportSelection();
        });
        document.addEventListener('keydown', (event) => {
            if (event.key === 'Escape' && !exportSelectionModal.hidden) closeExportSelection();
        });
    }
    prevBtn.addEventListener('click', () => navigateSample(1));   // 上一页：往列表后面走（旧数据）
    nextBtn.addEventListener('click', () => navigateSample(-1));  // 下一页：往列表前面走（新数据）

    // Camera input (mobile) - photos
    const cameraInput = document.getElementById('cameraInput');
    if (cameraInput) {
        cameraInput.addEventListener('change', () => {
            if (cameraInput.files.length > 0) {
                uploadFiles(cameraInput.files, 'photos');
                cameraInput.value = '';
            }
        });
    }

    // Camera input (mobile) - EDX
    const edxCameraInput = document.getElementById('edxCameraInput');
    if (edxCameraInput) {
        edxCameraInput.addEventListener('change', () => {
            if (edxCameraInput.files.length > 0) {
                uploadFiles(edxCameraInput.files, 'edx');
                edxCameraInput.value = '';
            }
        });
    }

    // Camera input (mobile) - XRD
    const xrdCameraInput = document.getElementById('xrdCameraInput');
    if (xrdCameraInput) {
        xrdCameraInput.addEventListener('change', () => {
            if (xrdCameraInput.files.length > 0) {
                uploadFiles(xrdCameraInput.files, 'xrd');
                xrdCameraInput.value = '';
            }
        });
    }

    // Toggle success/fail/pending/growing/done
    const toggles = [toggleSuccess, toggleFail, togglePending, toggleGrowing, toggleDone];
    function activateToggle(target) {
        toggles.forEach(t => t && t.classList.remove('active'));
        if (target) target.classList.add('active');
        autoPhase = false;
        if (target === toggleGrowing || target === togglePending) previewPhase();
    }
    
    toggleSuccess.addEventListener('click', () => activateToggle(toggleSuccess));
    toggleFail.addEventListener('click', () => activateToggle(toggleFail));
    togglePending.addEventListener('click', () => activateToggle(togglePending));
    toggleGrowing.addEventListener('click', () => activateToggle(toggleGrowing));
    if (toggleDone) toggleDone.addEventListener('click', () => activateToggle(toggleDone));

    toggleElectric.addEventListener('click', (e) => {
        e.preventDefault();
        toggleElectric.classList.toggle('active');
    });
    toggleMagnetic.addEventListener('click', (e) => {
        e.preventDefault();
        toggleMagnetic.classList.toggle('active');
    });
    toggleSpecificHeat.addEventListener('click', (e) => {
        e.preventDefault();
        toggleSpecificHeat.classList.toggle('active');
    });
    if (toggleXRD) {
        toggleXRD.addEventListener('click', (e) => {
            e.preventDefault();
            toggleXRD.classList.toggle('active');
        });
    }
    if (toggleEDX) {
        toggleEDX.addEventListener('click', (e) => {
            e.preventDefault();
            toggleEDX.classList.toggle('active');
        });
    }
    if (togglePDF) {
        togglePDF.addEventListener('click', (e) => {
            e.preventDefault();
            togglePDF.classList.toggle('active');
        });
    }

    // Sintering time
    btnNow.addEventListener('click', () => {
        if (clockOffset === null) return showToast(t('messages.fetchSampleFailed'), 'error');
        sinteringStartInput.value = new Date(Date.now() + clockOffset).toISOString().slice(0, 16);
        updateSinteringEnd();
    });
    sinteringStartInput.addEventListener('input', updateSinteringEnd);
    sinteringDurationInput.addEventListener('input', updateSinteringEnd);

    sampleIdInput.addEventListener('input', updateCalcDisplays);
    targetProductInput.addEventListener('input', updateCalcDisplays);

    // Element calculator
    addElementBtn.addEventListener('click', () => addElementRow());
    calculateBtn.addEventListener('click', () => calculateMass());

    // Photo upload
    setupUploadZone(photoUploadZone, photoInput, (files) => uploadFiles(files, 'photos'));

    // EDX upload
    setupUploadZone(edxUploadZone, edxInput, (files) => uploadFiles(files, 'edx'));

    // XRD upload
    setupUploadZone(xrdUploadZone, xrdInput, (files) => uploadFiles(files, 'xrd'));

    // Data file upload
    setupUploadZone(dataUploadZone, dataInput, (files) => uploadFiles(files, 'datafiles'));

    // Other file upload
    setupUploadZone(otherUploadZone, otherInput, (files) => uploadFiles(files, 'otherfiles'));

    // Modal
    modalCloseBtn.addEventListener('click', closeModal);
    imageModal.addEventListener('click', (e) => {
        if (e.target === imageModal) closeModal();
    });

    // Keyboard - Escape
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            if (familyDialog.open) return;
            if (!filterMenu.hidden) {
                filterMenu.hidden = true;
                return;
            }
            if (imageModal.style.display !== 'none') closeModal();
            closeSidebar();
        }
    });

    // Mobile sidebar toggle
    const sidebarToggle = document.getElementById('sidebarToggle');
    const sidebar = document.getElementById('sidebar');
    const sidebarOverlay = document.getElementById('sidebarOverlay');

    if (sidebarToggle) {
        sidebarToggle.addEventListener('click', () => {
            sidebar.classList.toggle('open');
            sidebarOverlay.classList.toggle('visible');
        });
    }
    if (sidebarOverlay) {
        sidebarOverlay.addEventListener('click', closeSidebar);
    }
}

function updateTranslateResultsButton() {
    if (!translateResultsBtn) return;
    const label = translateResultsBtn.querySelector('[data-i18n="form.translateResultsBtn"]');
    if (label) label.textContent = t('form.translateResultsBtn');
    translateResultsBtn.title = t('form.translateResultsTitle');
}

function updateTranslateGrowthButton() {
    if (!translateGrowthBtn) return;
    const label = translateGrowthBtn.querySelector('[data-i18n="form.translateGrowthBtn"]');
    if (label) label.textContent = t('form.translateGrowthBtn');
    translateGrowthBtn.title = t('form.translateGrowthTitle');
}

async function translateGrowthProcess() {
    if (!translateGrowthBtn || !growthProcessZhFieldInput || !growthProcessEnFieldInput) return;

    const showChinese = currentLang === 'zh';
    const sourceLang = showChinese ? 'en' : 'zh';
    const targetLang = showChinese ? 'zh' : 'en';
    const sourceField = showChinese ? growthProcessEnFieldInput : growthProcessZhFieldInput;
    const targetField = showChinese ? growthProcessZhFieldInput : growthProcessEnFieldInput;
    const sourceText = sourceField.value.trim();

    if (!sourceText) {
        showToast(t('messages.translateGrowthSourceEmpty'), 'warning');
        return;
    }

    translateGrowthBtn.disabled = true;
    translateGrowthBtn.setAttribute('aria-busy', 'true');

    try {
        const resp = await apiFetch('/api/results/translate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                text: sourceText,
                source_lang: sourceLang,
                target_lang: targetLang
            })
        });

        if (!resp.ok) throw new Error('translation request failed');

        const data = await resp.json();
        const translation = typeof data.translation === 'string' ? data.translation.trim() : '';
        if (!translation) throw new Error('empty translation');

        if (targetField.value !== translation) {
            targetField.value = translation;
            targetField.dispatchEvent(new Event('input', {bubbles: true}));
        }
        autoResizeTextarea(targetField);
        showToast(t('messages.growthTranslationCompleteUnsaved'), 'success');
    } catch (e) {
        showToast(t('messages.growthTranslationFailed'), 'error');
    } finally {
        translateGrowthBtn.disabled = false;
        translateGrowthBtn.removeAttribute('aria-busy');
        updateTranslateGrowthButton();
    }
}

async function translateResults() {
    if (!translateResultsBtn || !resultsZhFieldInput || !resultsEnFieldInput) return;

    const showChinese = currentLang === 'zh';
    const sourceLang = showChinese ? 'en' : 'zh';
    const targetLang = showChinese ? 'zh' : 'en';
    const sourceField = showChinese ? resultsEnFieldInput : resultsZhFieldInput;
    const targetField = showChinese ? resultsZhFieldInput : resultsEnFieldInput;
    const sourceText = sourceField.value.trim();

    if (!sourceText) {
        showToast(t('messages.translateSourceEmpty'), 'warning');
        return;
    }

    translateResultsBtn.disabled = true;
    translateResultsBtn.setAttribute('aria-busy', 'true');

    try {
        const resp = await apiFetch('/api/results/translate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                text: sourceText,
                source_lang: sourceLang,
                target_lang: targetLang
            })
        });

        if (!resp.ok) throw new Error('translation request failed');

        const data = await resp.json();
        const translation = typeof data.translation === 'string' ? data.translation.trim() : '';
        if (!translation) throw new Error('empty translation');

        if (targetField.value !== translation) {
            targetField.value = translation;
            targetField.dispatchEvent(new Event('input', {bubbles: true}));
        }
        autoResizeTextarea(targetField);
        showToast(t('messages.translationCompleteUnsaved'), 'success');
    } catch (e) {
        showToast(t('messages.translationFailed'), 'error');
    } finally {
        translateResultsBtn.disabled = false;
        translateResultsBtn.removeAttribute('aria-busy');
        updateTranslateResultsButton();
    }
}

function closeSidebar() {
    const sidebar = document.getElementById('sidebar');
    const overlay = document.getElementById('sidebarOverlay');
    if (sidebar) sidebar.classList.remove('open');
    if (overlay) overlay.classList.remove('visible');
}

function isFullscreenList() {
    const sidebar = document.getElementById('sidebar');
    return sidebar && sidebar.classList.contains('is-fullscreen');
}

// Auto-resize textareas
function autoResizeTextarea(textarea) {
    textarea.style.height = 'auto'; // Reset height to recalculate
    const newHeight = textarea.scrollHeight;
    if (newHeight > 0) {
        textarea.style.height = (newHeight + 2) + 'px'; // Set to scrollHeight + small buffer for border
    } else {
        textarea.style.height = '74px'; // Fallback default height if hidden
    }
}

function bindTextareaResize() {
    const textareas = document.querySelectorAll('textarea');
    textareas.forEach(textarea => {
        // Initial resize
        autoResizeTextarea(textarea);

        // Resize on input
        textarea.addEventListener('input', function () {
            autoResizeTextarea(this);
        });

        // Resize when window changes (optional, handles edge cases)
        window.addEventListener('resize', () => autoResizeTextarea(textarea));
    });
}


function updateCalcDisplays() {
    const sIds = document.querySelectorAll('.section-sample-id-display');
    const tps = document.querySelectorAll('.section-target-product-display');
    const sIdText = sampleIdInput.value || '-';
    const tpText = targetProductInput.value || '-';
    sIds.forEach(el => el.textContent = sIdText);
    tps.forEach(el => el.textContent = tpText);
    updateChatContext();
}

// ============================================================
// Sample List
// ============================================================
async function loadSampleList(query = '', refreshCatalog = false) {
    const requestId = ++listRequest;
    if (hasListFilter()) isReorderMode = false;
    updateReorderBtn();
    try {
        let url = query ? `/api/samples?q=${encodeURIComponent(query)}` : '/api/samples';
        // 添加排序参数
        const sep = url.includes('?') ? '&' : '?';
        url += `${sep}sort=${sortMode}`;
        const resp = await fetch(url);
        if (!resp.ok) throw new Error(t('messages.loadListFailed'));
        const rows = await resp.json();
        let allRows = rows;
        if (query && (refreshCatalog || !catalog.length)) {
            const all = await fetch('/api/samples');
            if (!all.ok) throw new Error(t('messages.loadListFailed'));
            allRows = await all.json();
        }
        if (requestId !== listRequest) return;
        if (!query || allRows !== rows) {
            catalog = allRows;
            const families = [...familyOptions(catalog).keys()].filter(k => k && k !== 'unclassified');
            document.getElementById('familyOptions').replaceChildren(...families.map(v => new Option(v, v)));
            if (!familyOptions(catalog).has(familyFilter)) familyFilter = '';
        }
        suggestParents();
        const familyRows = catalog.filter(s => matchesFamily(s, familyFilter));
        if (!hasParents(familyRows, familyFilter) || !familyRows.some(s => matchesParent(s, parentFilter))) parentFilter = '';
        if (!dopantOptions(familyRows.filter(s => matchesParent(s, parentFilter))).has(dopantFilter)) dopantFilter = '';
        updateFilters();
        const samples = rows.filter(s => matchesFamily(s, familyFilter) && matchesParent(s, parentFilter) && matchesDopant(s, dopantFilter));

        sampleCountEl.dataset.count = samples.length;
        sampleCountEl.textContent = t('messages.samplesCount', samples.length);

        if (samples.length === 0) {
            sampleList.innerHTML = `
                <li class="list-empty">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                        <circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/>
                    </svg>
                    <p>${hasListFilter() ? t('messages.noMatch') : t('messages.noSamples')}</p>
                </li>`;
            return true;
        }

        const isManual = sortMode === 'manual';
        const canDrag = isManual && isFullscreenList() && isReorderMode && !hasListFilter();
        sampleList.innerHTML = samples.map(s => `
            <li class="sample-item ${s.id === currentSampleId ? 'active' : ''}" 
                data-id="${escapeHtml(s.id)}"
                ${canDrag ? 'draggable="true"' : ''}>
                <div class="sample-item-id" style="align-items: flex-start;">
                    <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 2px;">
                        ${canDrag ? '<span class="drag-handle" title="\u62d6\u62fd\u6392\u5e8f">\u2630</span>' : ''}
                        <span class="status-dot ${s.is_successful === 1 ? 'success' : (s.is_successful === 0 ? 'fail' : (s.is_successful === 3 ? 'growing' : (s.is_successful === 4 ? 'done' : 'pending')))}"></span>
                        <span>${escapeHtml(s.id)}</span>
                    </div>
                    <div style="display: flex; flex-direction: column; gap: 4px; margin-top: 2px;">
                        <div style="display: flex; flex-wrap: wrap; gap: 6px; align-items: center;">
                            ${s.has_electric ? '<span class="badge badge-elect" data-i18n="form.badges.electric">' + t('form.badges.electric') + '</span>' : ''}
                            ${s.has_magnetic ? '<span class="badge badge-magn" data-i18n="form.badges.magnetic">' + t('form.badges.magnetic') + '</span>' : ''}
                            ${s.has_specific_heat ? '<span class="badge badge-heat" data-i18n="form.badges.specificHeat">' + t('form.badges.specificHeat') + '</span>' : ''}
                            ${s.has_xrd ? '<span class="badge badge-xrd" data-i18n="form.badges.xrd">' + t('form.badges.xrd') + '</span>' : ''}
                            ${s.has_edx ? '<span class="badge badge-edx" data-i18n="form.badges.edx">' + t('form.badges.edx') + '</span>' : ''}
                        </div>
                        ${s.has_pdf ? '<div style="display: flex; flex-wrap: wrap; gap: 6px; align-items: center;"><span class="badge badge-pdf" data-i18n="form.documents.pdf" style="background:var(--danger);color:white;">' + (t('form.documents.pdf') || 'PDF') + '</span></div>' : ''}
                    </div>
                </div>
                <div class="sample-item-product">
                    <span class="sample-item-target">${escapeHtml(s.target_product || '\u2014')}</span>
                    ${s.growth_method ? `<span class="sample-item-method">${escapeHtml(s.growth_method)}</span>` : ''}
                </div>
                <div class="sample-item-actual-product"><span data-i18n="form.fields.actualProduct">${t('form.fields.actualProduct')}</span>：${escapeHtml(s.actual_product || '\u2014')}</div>
                <div class="sample-item-date">${escapeHtml(formatDate(s.sintering_start || s.created_at))}</div>
                <div class="sample-meta">${classificationBadges(s)}</div>
            </li>
        `).join('');

        // 只有全屏+手动排序+编辑模式才绑定拖拽事件
        if (canDrag) {
            bindDragAndDrop();
        }

        // 更新编辑排序按钮可见性
        updateReorderBtn();
        return true;
    } catch (e) {
        console.error(t('messages.loadListFailed'), e);
        showToast(t('messages.loadListFailed'), 'error');
    }
}

function sampleVersion(response) {
    return response.headers.get('X-Sample-Version') || response.headers.get('ETag');
}

async function selectSample(id, scrollToTop = true) {
    if (!journal.canLeave()) return false;
    const requestId = ++selectionRequest;
    closeSidebar(); // auto-close on mobile

    try {
        const resp = await fetch(`/api/samples/${encodeURIComponent(id)}`);
        if (!resp.ok) throw new Error(t('messages.fetchSampleFailed'));
        const sample = await resp.json();

        if (requestId !== selectionRequest) return false;
        journal.leaveForSample();
        currentSampleId = id;
        isNewSample = false;
        sampleETag = sampleVersion(resp);
        pendingAttachmentFlags.clear();
        pendingAttachmentClearedFlags.clear();
        userPrecheckedAttachmentFlags.clear();
        originalData = JSON.parse(JSON.stringify(sample));
        fillForm(sample);
        showForm(t('form.editSampleTitle'), true, scrollToTop);
        highlightActive(id);
        return true;
    } catch (e) {
        if (requestId !== selectionRequest) return;
        console.error(e);
        showToast(t('messages.fetchSampleFailed'), 'error');
    }
}

function highlightActive(id) {
    document.querySelectorAll('.sample-item').forEach(el => {
        el.classList.toggle('active', el.dataset.id === id);
    });
}

async function navigateSample(direction) {
    if (!currentSampleId) return;
    
    const items = Array.from(document.querySelectorAll('.sample-item'));
    if (items.length === 0) return;
    
    const currentIndex = items.findIndex(el => el.dataset.id === currentSampleId);
    if (currentIndex === -1) return;
    
    let targetIndex = currentIndex + direction;
    if (targetIndex < 0) {
        showToast(t('messages.alreadyLast') || '已经是最后一个了 (最新)', 'info');
        return;
    }
    if (targetIndex >= items.length) {
        showToast(t('messages.alreadyFirst') || '已经是第一个了 (最早)', 'info');
        return;
    }
    
    const targetId = items[targetIndex].dataset.id;
    if (!await selectSample(targetId, false)) return;
    showToast((t('messages.switchedTo') || '已切换到样品 ') + targetId, 'success');
}

// ============================================================
// Form Operations
// ============================================================
function createNewSample() {
    if (!journal.canLeave()) return;
    journal.leaveForSample();
    selectionRequest++;
    currentSampleId = null;
    isNewSample = true;
    originalData = null;

    // 清空表单
    sampleIdInput.value = '';
    sampleIdInput.disabled = false;
    targetProductInput.value = '';
    growthMethodInput.value = '';
    fillClassification({});
    actualProductInput.value = '';
    growthProcessZhFieldInput.value = '';
    growthProcessEnFieldInput.value = '';
    resultsZhFieldInput.value = '';
    resultsEnFieldInput.value = '';
    notesFieldInput.value = '';

    // Auto-resize empty textareas back to minimal height
    autoResizeTextarea(growthProcessZhFieldInput);
    autoResizeTextarea(growthProcessEnFieldInput);
    autoResizeTextarea(resultsZhFieldInput);
    autoResizeTextarea(resultsEnFieldInput);
    autoResizeTextarea(notesFieldInput);
    toggleSuccess.classList.remove('active');
    toggleFail.classList.remove('active');
    togglePending.classList.add('active');
    toggleGrowing.classList.remove('active');
    if (toggleDone) toggleDone.classList.remove('active');
    
    toggleElectric.classList.remove('active');
    toggleMagnetic.classList.remove('active');
    toggleSpecificHeat.classList.remove('active');

    // Clear sintering time
    autoPhase = false;
    sinteringStartInput.value = '';
    sinteringDurationInput.value = '';
    sinteringEndInput.value = '';

    elementTableBody.innerHTML = '';
    photoGrid.innerHTML = '';
    edxList.innerHTML = '';
    if (xrdList) xrdList.innerHTML = '';
    dataFileList.innerHTML = '';
    otherFileList.innerHTML = '';

    // 默认添加两行元素
    addElementRow();
    addElementRow();

    showForm(t('form.newSampleTitle'), false);
    highlightActive(null);
    updateCalcDisplays();
}

function fillForm(sample) {
    sampleIdInput.value = sample.id;
    sampleIdInput.disabled = false; // 允许修改 ID
    targetProductInput.value = sample.target_product || '';
    growthMethodInput.value = sample.growth_method || '';
    fillClassification(sample);
    actualProductInput.value = sample.actual_product || '';
    growthProcessZhFieldInput.value = sample.growth_process || '';
    growthProcessEnFieldInput.value = sample.growth_process_en || '';
    resultsZhFieldInput.value = sample.results || '';
    resultsEnFieldInput.value = sample.results_en || '';
    notesFieldInput.value = sample.notes || '';

    // Auto-resize populated textareas
    autoResizeTextarea(growthProcessZhFieldInput);
    autoResizeTextarea(growthProcessEnFieldInput);
    autoResizeTextarea(resultsZhFieldInput);
    autoResizeTextarea(resultsEnFieldInput);
    autoResizeTextarea(notesFieldInput);

    toggleSuccess.classList.remove('active');
    toggleFail.classList.remove('active');
    togglePending.classList.remove('active');
    toggleGrowing.classList.remove('active');
    if (toggleDone) toggleDone.classList.remove('active');

    autoPhase = !!sample.status_auto;
    let sVal = sample.status !== undefined ? sample.status : sample.is_successful;
    if (sVal === 2) {
        togglePending.classList.add('active');
    } else if (sVal === 3) {
        toggleGrowing.classList.add('active');
    } else if (sVal === 4) {
        if (toggleDone) toggleDone.classList.add('active');
    } else if (sVal === 1 || sVal === true) {
        toggleSuccess.classList.add('active');
    } else {
        toggleFail.classList.add('active');
    }

    if (sample.has_electric) toggleElectric.classList.add('active');
    else toggleElectric.classList.remove('active');

    if (sample.has_magnetic) toggleMagnetic.classList.add('active');
    else toggleMagnetic.classList.remove('active');

    toggleSpecificHeat.classList.toggle('active', Boolean(sample.has_specific_heat));

    if (toggleXRD) {
        if (sample.has_xrd || (sample.xrd_images && sample.xrd_images.length > 0)) toggleXRD.classList.add('active');
        else toggleXRD.classList.remove('active');
    }

    if (toggleEDX) {
        if (sample.has_edx || (sample.edx_images && sample.edx_images.length > 0)) toggleEDX.classList.add('active');
        else toggleEDX.classList.remove('active');
    }
    if (togglePDF) {
        if (sample.has_pdf) togglePDF.classList.add('active');
        else togglePDF.classList.remove('active');
    }

    // Sintering time
    sinteringStartInput.value = isoToDatetimeLocal(sample.sintering_start || '');
    sinteringDurationInput.value = (sample.sintering_duration != null && sample.sintering_duration !== '') ? sample.sintering_duration : '';
    updateSinteringEnd();

    // 元素表
    elementTableBody.innerHTML = '';
    const ratios = sample.element_ratios || [];
    const masses = sample.actual_masses || [];

    // Check if any element has is_reference set (for older saved samples)
    const hasExplicitRef = ratios.some(r => r.is_reference);

    if (ratios.length > 0) {
        ratios.forEach((item, idx) => {
            const mass = masses[idx] ? masses[idx].mass : '';
            const molarMass = allElements[item.element] || '';
            const isRef = hasExplicitRef ? item.is_reference : (idx === 0);
            addElementRow(item.element, item.ratio, molarMass, mass, isRef);
        });
    }

    renderAttachments(sample);
    updateCalcDisplays();
}

function showForm(title, showDelete, scrollToTop = true) {
    emptyState.style.display = 'none';
    sampleForm.style.display = 'block';

    // Auto-resize textareas now that they are visible and have dimensions
    const formTextareas = sampleForm.querySelectorAll('textarea');
    formTextareas.forEach(ta => autoResizeTextarea(ta));

    formTitle.textContent = title;
    deleteBtn.style.display = showDelete ? 'inline-flex' : 'none';
    copyBtn.style.display = showDelete ? 'inline-flex' : 'none';
    if (exportWordBtn) exportWordBtn.style.display = showDelete ? 'inline-flex' : 'none';
    if (prevBtn) prevBtn.style.display = showDelete ? 'inline-flex' : 'none';
    if (nextBtn) nextBtn.style.display = showDelete ? 'inline-flex' : 'none';
    isEditing = true;
    journal.resetSample();
    if (scrollToTop) {
        document.getElementById('mainPanel').scrollTop = 0;
    }
}

async function saveSample() {
    const id = sampleIdInput.value.trim();
    if (!id) {
        showToast(t('messages.enterId'), 'warning');
        sampleIdInput.focus();
        return;
    }

    const parent = parentInput.value.trim();
    if (parent === 'unclassified' || [...parent].length > 120) {
        showToast(classificationText('invalidParent'), 'warning');
        parentInput.focus();
        return;
    }
    if (!addChip('dopants') || !addChip('tags')) return;

    // Capture sample ID at start to detect navigation during async save
    const savingForSampleId = currentSampleId || id;
    const savingSelection = selectionRequest;
    const savingOriginal = originalData;

    let statusVal = 1;
    if (toggleFail.classList.contains('active')) statusVal = 0;
    else if (togglePending.classList.contains('active')) statusVal = 2;
    else if (toggleGrowing.classList.contains('active')) statusVal = 3;
    else if (toggleDone && toggleDone.classList.contains('active')) statusVal = 4;
    
    const hasElectric = toggleElectric.classList.contains('active') ? 1 : 0;
    const hasMagnetic = toggleMagnetic.classList.contains('active') ? 1 : 0;
    const hasSpecificHeat = toggleSpecificHeat.classList.contains('active') ? 1 : 0;
    const hasXrd = (toggleXRD && toggleXRD.classList.contains('active')) ? 1 : 0;
    const hasEdx = (toggleEDX && toggleEDX.classList.contains('active')) ? 1 : 0;
    const hasPdf = (togglePDF && togglePDF.classList.contains('active')) ? 1 : 0;

    // 收集元素数据
    const elementRows = elementTableBody.querySelectorAll('tr');
    const elementRatios = [];
    const actualMasses = [];
    elementRows.forEach(row => {
        const elInput = row.querySelector('.el-symbol');
        const ratioInput = row.querySelector('.el-ratio');
        const massInput = row.querySelector('.el-mass');
        const refRadio = row.querySelector('.ref-radio');

        if (elInput && elInput.value.trim()) {
            elementRatios.push({
                element: elInput.value.trim(),
                ratio: parseFloat(ratioInput.value) || 0,
                is_reference: refRadio ? refRadio.checked : false
            });
            actualMasses.push({
                element: elInput.value.trim(),
                mass: parseFloat(massInput.value) || 0
            });
        }
    });

    const data = {
        id: id,
        target_product: targetProductInput.value.trim(),
        family: familyInput.value.trim(),
        parent_compound: parent,
        ...chipValues,
        growth_method: growthMethodInput.value.trim(),
        actual_product: actualProductInput.value.trim(),
        status: autoPhase ? 2 : statusVal,
        has_electric: hasElectric,
        has_magnetic: hasMagnetic,
        has_specific_heat: hasSpecificHeat,
        has_xrd: hasXrd,
        has_edx: hasEdx,
        has_pdf: hasPdf,
        growth_process: growthProcessZhFieldInput.value.trim(),
        growth_process_en: growthProcessEnFieldInput.value.trim(),
        results: resultsZhFieldInput.value.trim(),
        results_en: resultsEnFieldInput.value.trim(),
        notes: notesFieldInput.value.trim(),
        element_ratios: elementRatios,
        actual_masses: actualMasses,
        sintering_start: datetimeLocalToIso(sinteringStartInput.value),
        sintering_duration: sinteringDurationInput.value !== '' ? parseFloat(sinteringDurationInput.value) : null,
        sintering_end: sinteringEndInput.value
    };

    try {
        let resp;
        if (isNewSample) {
            resp = await apiFetch('/api/samples', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
        } else {
            resp = await apiFetch(`/api/samples/${encodeURIComponent(savingForSampleId)}`, {
                method: 'PUT',
                headers: {
                    'Content-Type': 'application/json',
                    ...(sampleETag ? {'If-Match': sampleETag} : {}),
                },
                body: JSON.stringify(data)
            });
        }

        if (!resp.ok) {
            let errMessage = t('messages.saveFailed');
            try {
                const err = await resp.json();
                errMessage = err.error || errMessage;
            } catch (e) {
                // Ignore JSON parse error, server returned HTML (e.g. 502 Gateway, or 500 error page)
                errMessage += ` (HTTP ${resp.status})`;
            }
            throw new Error(errMessage);
        }

        let saved;
        try {
            saved = await resp.json();
        } catch (e) {
            throw new Error("保存失败：服务器返回了无效的数据格式");
        }

        // Race condition guard: only update form if the user is still viewing
        // the same sample that was being saved. If they navigated away during
        // the async save, just refresh the sample list silently.
        if (selectionRequest === savingSelection && originalData === savingOriginal) {
            sampleETag = sampleVersion(resp);
            currentSampleId = saved.id;
            isNewSample = false;
            pendingAttachmentFlags.clear();
            pendingAttachmentClearedFlags.clear();
            originalData = JSON.parse(JSON.stringify(saved));
            fillForm(saved);
            showForm(t('form.editSampleTitle'), true, false);
            highlightActive(saved.id);
        } else {
            // User navigated away — don't overwrite the form, just update the list
            console.log(`[saveSample] Skipped form update: saved ${saved.id} but now viewing ${currentSampleId}`);
        }

        await loadSampleList(searchInput.value, true);
        showToast(t('messages.saveSuccess'), 'success');

        // 显示 To Do 同步结果
        if (saved.todo_synced) {
            showToast(t('messages.todoSynced'), 'info');
        } else if (saved.todo_msg && saved.todo_msg !== '') {
            // 仅在有同步尝试时才显示失败
            if (saved.todo_msg !== '未连接 Microsoft To Do') {
                showToast(t('messages.todoSyncFailed', saved.todo_msg), 'warning');
            }
        }
    } catch (e) {
        console.error(e);
        showToast(e.message, 'error');
    }
}

function cancelEdit() {
    selectionRequest++;
    if (isNewSample) {
        // 退出新建
        autoPhase = false;
        sampleForm.style.display = 'none';
        emptyState.style.display = 'flex';
        isEditing = false;
        isNewSample = false;
        currentSampleId = null;
        highlightActive(null);
    } else if (originalData) {
        // 恢复原始数据
        fillForm(originalData);
        journal.resetSample();
        showToast(t('messages.restoredOriginal'), 'info');
    }
    updateChatContext();
}

async function deleteSample() {
    if (!currentSampleId) return;
    if (!confirm(t('messages.confirmDelete', currentSampleId))) return;
    const deletingSelection = ++selectionRequest;

    try {
        const resp = await apiFetch(`/api/samples/${encodeURIComponent(currentSampleId)}`, {
            method: 'DELETE'
        });
        if (!resp.ok) throw new Error(t('messages.deleteFailed'));

        if (selectionRequest !== deletingSelection) return loadSampleList(searchInput.value, true);
        showToast(t('messages.deleteSuccess'), 'success');
        autoPhase = false;
        sampleForm.style.display = 'none';
        emptyState.style.display = 'flex';
        currentSampleId = null;
        isEditing = false;
        updateChatContext();
        await loadSampleList(searchInput.value, true);
    } catch (e) {
        showToast(e.message, 'error');
    }
}

function copySample() {
    selectionRequest++;
    if (!originalData) return;

    // 切换为新建模式，但保留关键字段
    currentSampleId = null;
    isNewSample = true;

    // 清空 ID，让用户输入新编号
    sampleIdInput.value = '';
    sampleIdInput.disabled = false;
    sampleIdInput.focus();

    // 保留的字段：目标产物、生长方法、中英文生长流程、元素比例、质量
    targetProductInput.value = originalData.target_product || '';
    growthMethodInput.value = originalData.growth_method || '';
    fillClassification({...originalData, tags: []});
    actualProductInput.value = '';
    growthProcessZhFieldInput.value = originalData.growth_process || '';
    growthProcessEnFieldInput.value = originalData.growth_process_en || '';

    // 清空这些字段
    resultsZhFieldInput.value = '';
    resultsEnFieldInput.value = '';
    notesFieldInput.value = '';

    // Auto-resize empty/populated textareas
    autoResizeTextarea(growthProcessZhFieldInput);
    autoResizeTextarea(growthProcessEnFieldInput);
    autoResizeTextarea(resultsZhFieldInput);
    autoResizeTextarea(resultsEnFieldInput);
    autoResizeTextarea(notesFieldInput);
    toggleSuccess.classList.remove('active');
    toggleFail.classList.remove('active');
    togglePending.classList.add('active');
    toggleGrowing.classList.remove('active');
    toggleDone.classList.remove('active');

    toggleElectric.classList.remove('active');
    toggleMagnetic.classList.remove('active');
    toggleSpecificHeat.classList.remove('active');
    if (toggleXRD) toggleXRD.classList.remove('active');
    if (toggleEDX) toggleEDX.classList.remove('active');
    if (togglePDF) togglePDF.classList.remove('active');

    // Clear sintering time for copy
    autoPhase = false;
    sinteringStartInput.value = '';
    sinteringDurationInput.value = '';
    sinteringEndInput.value = ''

    // Find currently selected reference element before clearing
    let selectedRefElement = null;
    const currentRefRadio = elementTableBody.querySelector('.ref-radio:checked');
    if (currentRefRadio) {
        const row = currentRefRadio.closest('tr');
        if (row) {
            const symInput = row.querySelector('.el-symbol');
            if (symInput) selectedRefElement = symInput.value.trim();
        }
    }

    // 元素表 - 复制比例和质量
    elementTableBody.innerHTML = '';
    const ratios = originalData.element_ratios || [];
    const masses = originalData.actual_masses || [];
    if (ratios.length > 0) {
        ratios.forEach((item, idx) => {
            const mass = masses[idx] ? masses[idx].mass : '';
            const molarMass = allElements[item.element] || '';
            const isRef = selectedRefElement ? (item.element === selectedRefElement) : (idx === 0);
            addElementRow(item.element, item.ratio, molarMass, mass, isRef);
        });
    } else {
        addElementRow();
        addElementRow();
    }

    // 清空附件区（新样品不复制附件）
    photoGrid.innerHTML = '';
    edxList.innerHTML = '';
    dataFileList.innerHTML = '';

    showForm(t('form.copySampleTitle'), false);
    highlightActive(null);
    showToast(t('messages.copySuccess'), 'info');
}

// ============================================================
// Element Calculator
// ============================================================
function addElementRow(element = '', ratio = '', molarMass = '', mass = '', isRef = false) {
    const formattedMass = (mass !== '' && mass !== 0 && !isNaN(mass)) ? parseFloat(mass).toFixed(4) : mass;
    const tr = document.createElement('tr');
    tr.innerHTML = `
        <td><input type="text" class="el-symbol" value="${escapeHtml(String(element))}" placeholder="Fe" 
             oninput="onElementInput(this)"></td>
        <td><input type="number" class="el-ratio" value="${escapeHtml(ratio)}" placeholder="1" step="0.01" min="0.01" max="150"></td>
        <td><input type="text" class="el-molar readonly-mass" value="${escapeHtml(molarMass)}" readonly tabindex="-1"></td>
        <td><input type="number" class="el-mass" value="${escapeHtml(formattedMass)}" placeholder="—" step="0.0001" min="0" max="50"></td>
        <td style="text-align:center"><input type="radio" name="refElement" class="ref-radio" ${isRef ? 'checked' : ''}></td>
        <td><button class="element-row-del" onclick="this.closest('tr').remove()">×</button></td>
    `;
    elementTableBody.appendChild(tr);

    // 如果是第一行且没有选中参考元素，则选中
    if (elementTableBody.querySelectorAll('tr').length === 1) {
        tr.querySelector('.ref-radio').checked = true;
    }
}

// 当输入元素符号时，自动填充摩尔质量
window.onElementInput = function (input) {
    const val = input.value.trim();
    const row = input.closest('tr');
    const molarInput = row.querySelector('.el-molar');

    // 首字母大写，第二个字母小写
    if (val.length > 0) {
        const formatted = val.charAt(0).toUpperCase() + val.slice(1).toLowerCase();
        if (allElements[formatted] !== undefined) {
            molarInput.value = allElements[formatted];
            input.value = formatted;
        } else {
            molarInput.value = '';
        }
    } else {
        molarInput.value = '';
    }
};

async function calculateMass() {
    const rows = elementTableBody.querySelectorAll('tr');
    if (rows.length === 0) {
        showToast(t('messages.addElementFirst'), 'warning');
        return;
    }

    // 找参考元素
    let refElement = null;
    let refMass = 0;
    const elements = [];

    rows.forEach(row => {
        const el = row.querySelector('.el-symbol').value.trim();
        const ratio = parseFloat(row.querySelector('.el-ratio').value) || 0;
        const mass = parseFloat(row.querySelector('.el-mass').value) || 0;
        const isRef = row.querySelector('.ref-radio').checked;

        if (el) {
            elements.push({ element: el, ratio: ratio });
            if (isRef) {
                refElement = el;
                refMass = mass;
            }
        }
    });

    if (!refElement) {
        showToast(t('messages.selectReference'), 'warning');
        return;
    }

    if (refMass <= 0) {
        showToast(t('messages.enterReferenceMass'), 'warning');
        return;
    }

    try {
        const resp = await apiFetch('/api/calculate_mass', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                elements: elements,
                reference_element: refElement,
                reference_mass: refMass
            })
        });

        if (!resp.ok) {
            const err = await resp.json();
            throw new Error(err.error || t('messages.calcFailed'));
        }

        const data = await resp.json();

        // 填充结果
        const resultMap = {};
        data.results.forEach(r => { resultMap[r.element] = r; });

        rows.forEach(row => {
            const el = row.querySelector('.el-symbol').value.trim();
            if (resultMap[el]) {
                const mass = row.querySelector('.el-mass');
                const value = parseFloat(resultMap[el].mass).toFixed(4);
                if (mass.value !== value) {
                    mass.value = value;
                    mass.dispatchEvent(new Event('input', {bubbles: true}));
                }
                row.querySelector('.el-molar').value = resultMap[el].molar_mass;
            }
        });

        showToast(t('messages.calcSuccess'), 'success');
    } catch (e) {
        showToast(e.message, 'error');
    }
}

// ============================================================
// File Upload
// ============================================================
function setupUploadZone(zone, input, onFiles) {
    zone.addEventListener('click', (e) => {
        if (e.target.closest('button')) return; // 避免点击删除按钮时触发
        input.click();
    });

    input.addEventListener('change', () => {
        if (input.files.length > 0) {
            onFiles(input.files);
            input.value = '';
        }
    });

    zone.addEventListener('dragover', (e) => {
        e.preventDefault();
        zone.classList.add('dragover');
    });

    zone.addEventListener('dragleave', () => {
        zone.classList.remove('dragover');
    });

    zone.addEventListener('drop', (e) => {
        e.preventDefault();
        zone.classList.remove('dragover');
        if (e.dataTransfer.files.length > 0) {
            onFiles(e.dataTransfer.files);
        }
    });
}

function renderAttachments(sample) {
    renderPhotos(sample.photos || []);
    renderXrd(sample.xrd_images || []);
    renderEdxList(sample.edx_images || []);
    renderDataFiles(sample.data_files || []);
    renderOtherFiles(sample.other_files || []);
}

async function refreshAttachments(id, flag, clearedFlags = []) {
    const requestId = ++attachmentRequest;
    const addedList = Array.isArray(flag) ? flag : (flag ? [flag] : []);
    const clearedList = Array.isArray(clearedFlags) ? clearedFlags : (clearedFlags ? [clearedFlags] : []);
    for (const key of addedList) {
        pendingAttachmentClearedFlags.delete(key);
        pendingAttachmentFlags.add(key);
    }
    for (const key of clearedList) {
        pendingAttachmentFlags.delete(key);
        pendingAttachmentClearedFlags.add(key);
    }
    const original = originalData;
    const resp = await fetch(`/api/samples/${encodeURIComponent(id)}`);
    if (!resp.ok) throw new Error(t('messages.fetchSampleFailed'));
    const sample = await resp.json();
    if (requestId !== attachmentRequest || currentSampleId !== id || original !== originalData) return;

    const collections = ['photos', 'xrd_images', 'edx_images', 'data_files', 'other_files'];
    // 上传或撤销只能改变对应测量标记。其他字段发生变化时保留旧版本，交由保存时提示冲突。
    const sameRecord = !!original.status_auto === !!sample.status_auto && Object.keys(sample).every(key =>
        (key === 'is_successful' && original.status_auto && sample.status_auto) ||
        collections.includes(key) || (pendingAttachmentFlags.has(key) && sample[key] === 1) ||
        (pendingAttachmentClearedFlags.has(key) && sample[key] === 0) ||
        JSON.stringify(original[key]) === JSON.stringify(sample[key]));
    for (const key of collections) original[key] = sample[key];
    if (sameRecord) {
        const buttons = {has_edx: toggleEDX, has_xrd: toggleXRD, has_pdf: togglePDF};
        for (const key of pendingAttachmentFlags) {
            if (sample[key] !== original[key]) {
                if (buttons[key].classList.contains('active')) {
                    userPrecheckedAttachmentFlags.add(key);
                } else {
                    buttons[key].classList.add('active');
                }
                original[key] = sample[key];
            }
        }
        for (const key of pendingAttachmentClearedFlags) {
            if (sample[key] !== original[key]) {
                if (!userPrecheckedAttachmentFlags.delete(key)) {
                    buttons[key].classList.remove('active');
                }
                original[key] = sample[key];
            }
        }
        sampleETag = sampleVersion(resp);
        // 另一份附件可能已入库但上传响应尚未返回，等标记齐全再清空。
        pendingAttachmentFlags.clear();
        pendingAttachmentClearedFlags.clear();
    }
    renderAttachments(sample);
    await loadSampleList(searchInput.value);
}

async function uploadFiles(files, type) {
    // 必须先保存样品
    if (isNewSample || !currentSampleId) {
        showToast(t('messages.saveBeforeUpload'), 'warning');
        return;
    }

    // Capture the sample ID at the start to detect navigation during upload
    const uploadingSampleId = currentSampleId;
    const uploadingDraft = originalData;

    const formData = new FormData();
    for (const file of files) {
        formData.append('file', file);
    }

    const urlMap = {
        photos: `/api/samples/${encodeURIComponent(uploadingSampleId)}/photos`,
        edx: `/api/samples/${encodeURIComponent(uploadingSampleId)}/edx`,
        xrd: `/api/samples/${encodeURIComponent(uploadingSampleId)}/xrd`,
        datafiles: `/api/samples/${encodeURIComponent(uploadingSampleId)}/datafiles`,
        otherfiles: `/api/samples/${encodeURIComponent(uploadingSampleId)}/otherfiles`
    };

    try {
        const resp = await apiFetch(urlMap[type], {
            method: 'POST',
            body: formData
        });

        if (!resp.ok) {
            if (resp.status === 413) throw new Error(currentLang === 'zh' ? '上传内容超过服务器大小限制' : 'Upload exceeds server limit');
            const err = await resp.json();
            throw new Error(err.error || t('messages.uploadFailed'));
        }

        // Race condition guard: if user navigated away, don't modify the current form
        if (currentSampleId !== uploadingSampleId || originalData !== uploadingDraft) {
            console.log(`[uploadFiles] Skipped post-upload actions: uploaded to ${uploadingSampleId} but now viewing ${currentSampleId}`);
            showToast(t('messages.uploadSuccess'), 'success');
            return;
        }

        const isPdf = type === 'otherfiles' && Array.from(files).some(file => /[.]pdf$/i.test(file.name));
        const flag = isPdf ? 'has_pdf' : {xrd: 'has_xrd', edx: 'has_edx'}[type];
        await refreshAttachments(uploadingSampleId, flag);
        showToast(t('messages.uploadSuccess'), 'success');
    } catch (e) {
        showToast(e.message, 'error');
    }
}

// ============================================================
// Render attachments
// ============================================================
function renderPhotos(photos) {
    if (photos.length === 0) {
        photoGrid.innerHTML = '';
        return;
    }

    photoGrid.innerHTML = photos.map(p => {
        const src = getUploadUrl(p.filepath);
        const thumbSrc = src + '?thumb=1';
        return `
            <div class="photo-item" data-preview="${src}">
                <img src="${thumbSrc}" alt="${escapeHtml(p.filename)}" loading="lazy">
                <a class="original-download" href="${src}" download="${escapeHtml(p.filename)}" title="${currentLang === 'zh' ? '下载原件' : 'Download original'}">↓</a>
                <button class="photo-delete" onclick="event.stopPropagation(); deleteAttachment('photos', ${p.id})" title="删除">×</button>
            </div>
        `;
    }).join('');
}

function renderXrd(xrdImages) {
    if (!xrdList) return;
    if (xrdImages.length === 0) {
        xrdList.innerHTML = '';
        return;
    }

    xrdList.innerHTML = xrdImages.map(p => {
        const src = getUploadUrl(p.filepath);
        const filename = p.filename || '';
        const ext = filename.split('.').pop().toLowerCase();
        const isImage = ['jpg', 'jpeg', 'png', 'bmp', 'tif', 'tiff'].includes(ext);

        if (isImage) {
            // XRD images should not use thumbnails to preserve clarity, use original src
            return `
                <div class="photo-item xrd-item" data-preview="${src}">
                    <img src="${src}" alt="${escapeHtml(filename)}" loading="lazy">
                    <a class="original-download" href="${src}" download="${escapeHtml(filename)}" title="${currentLang === 'zh' ? '下载原件' : 'Download original'}">↓</a>
                    <button class="photo-delete" onclick="event.stopPropagation(); deleteAttachment('xrd', ${p.id})" title="删除">×</button>
                </div>
            `;
        } else {
            // For non-image files (e.g. .raw, .csv), render as a file box
            return `
                <div class="photo-item file-preview-item" title="${escapeHtml(filename)}">
                    <a href="${src}" download="${escapeHtml(filename)}" class="file-preview-link">
                        <div class="file-preview-icon">📄</div>
                        <div class="file-preview-name">${escapeHtml(filename)}</div>
                    </a>
                    <button class="photo-delete" onclick="event.stopPropagation(); event.preventDefault(); deleteAttachment('xrd', ${p.id})" title="删除">×</button>
                </div>
            `;
        }
    }).join('');
}

/**
 * Build EDX table HTML from recognized data.
 * Supports both new INCA format {elements, spectra, average} and
 * legacy format [{element, weight_percent, atomic_percent}, ...].
 */
function buildEdxTableHtml(recognizedData) {
    if (!recognizedData) {
        return `<div class="edx-no-data">${t('messages.edxHeader.nodata')}</div>`;
    }

    // Helper: translate Chinese EDX labels to English for backward compatibility
    function translateEdxLabel(label) {
        if (!label) return label;
        // Replace Chinese spectrum labels: 谱图1 -> Spectrum 1, 谱图2 -> Spectrum 2, etc.
        const spectrumMatch = label.match(/^谱图\s*(\d+)$/);
        if (spectrumMatch) return `Spectrum ${spectrumMatch[1]}`;
        // Replace Chinese average label
        if (label === '平均值') return 'Average';
        // Replace Chinese result type labels (unlikely in label field, but just in case)
        if (label === '原子百分比') return 'Atomic %';
        if (label === '质量百分比') return 'Weight %';
        return label;
    }

    // New INCA table format
    if (typeof recognizedData === 'object' && !Array.isArray(recognizedData) && recognizedData.elements) {
        const elements = recognizedData.elements || [];
        const spectra = recognizedData.spectra || [];
        const average = recognizedData.average || null;
        const resultType = recognizedData.result_type || 'atomic_percent';
        const typeLabel = resultType === 'weight_percent' ? t('messages.edxHeader.weightPercent') : t('messages.edxHeader.atomicPercent');

        if (elements.length === 0) {
            return `<div class="edx-no-data">${t('messages.edxHeader.nodata')}</div>`;
        }

        let html = `<div class="edx-result-type">${typeLabel}</div>`;
        html += '<table class="edx-table edx-table-inca">';
        // Header row: first column empty, then element names
        html += '<thead><tr><th></th>';
        elements.forEach(el => { html += `<th>${escapeHtml(el)}</th>`; });
        html += '</tr></thead><tbody>';
        // Spectra rows
        spectra.forEach(sp => {
            html += `<tr><td class="edx-row-label">${escapeHtml(translateEdxLabel(sp.label || ''))}</td>`;
            (sp.values || []).forEach(v => { html += `<td>${escapeHtml(v ?? '—')}</td>`; });
            html += '</tr>';
        });
        // Average row (highlighted)
        if (average && average.values) {
            html += `<tr class="edx-avg-row"><td class="edx-row-label">${escapeHtml(translateEdxLabel(average.label || t('messages.edxHeader.average')))}</td>`;
            (average.values || []).forEach(v => { html += `<td>${escapeHtml(v ?? '—')}</td>`; });
            html += '</tr>';
        }
        html += '</tbody></table>';
        return html;
    }

    // Legacy array format
    if (Array.isArray(recognizedData) && recognizedData.length > 0) {
        let html = '<table class="edx-table">';
        html += `<thead><tr><th>${t('messages.edxHeader.element')}</th><th>${t('messages.edxHeader.wt')}</th><th>${t('messages.edxHeader.at')}</th></tr></thead><tbody>`;
        recognizedData.forEach(d => {
            html += `<tr><td>${escapeHtml(d.element)}</td><td>${escapeHtml(d.weight_percent ?? '—')}</td><td>${escapeHtml(d.atomic_percent ?? '—')}</td></tr>`;
        });
        html += '</tbody></table>';
        return html;
    }

    return `<div class="edx-no-data">${t('messages.edxHeader.nodata')}</div>`;
}

function renderEdxList(edxImages) {
    if (edxImages.length === 0) {
        edxList.innerHTML = '';
        return;
    }

    const showReorder = edxImages.length > 1;

    edxList.innerHTML = edxImages.map((edx, idx) => {
        const src = getUploadUrl(edx.filepath);
        const thumbSrc = src + '?thumb=1';
        const tableHtml = buildEdxTableHtml(edx.recognized_data);
        const isFirst = idx === 0;
        const isLast = idx === edxImages.length - 1;

        return `
            <div class="edx-card" data-edx-id="${edx.id}">
                <div class="edx-card-header">
                    <div class="edx-card-title-row">
                        ${showReorder ? `
                            <div class="edx-reorder-btns">
                                <button class="edx-move-btn" ${isFirst ? 'disabled' : ''} onclick="moveEdx(${edx.id}, 'up')" title="Move up">▲</button>
                                <button class="edx-move-btn" ${isLast ? 'disabled' : ''} onclick="moveEdx(${edx.id}, 'down')" title="Move down">▼</button>
                            </div>
                        ` : ''}
                        <span class="edx-card-title">📊 ${escapeHtml(edx.filename)}</span>
                    </div>
                    <div class="edx-card-actions">
                        <button class="btn-accent btn-sm" onclick="recognizeEdx(${edx.id}, this)">
                            ${t('messages.aiBtn')}
                        </button>
                        <button class="btn-danger btn-sm" onclick="deleteAttachment('edx', ${edx.id})">
                            ${t('messages.delBtn')}
                        </button>
                    </div>
                </div>
                <div class="edx-content">
                    <div class="edx-image" data-preview="${src}">
                        <img src="${thumbSrc}" alt="${escapeHtml(edx.filename)}" loading="lazy">
                        <a class="original-download" href="${src}" download="${escapeHtml(edx.filename)}" title="${currentLang === 'zh' ? '下载原件' : 'Download original'}">↓</a>
                    </div>
                    <div class="edx-table-container" id="edxTable_${edx.id}">
                        ${tableHtml}
                    </div>
                </div>
            </div>
        `;
    }).join('');
}

async function moveEdx(edxId, direction) {
    const sampleId = currentSampleId;
    const draft = originalData;
    const cards = Array.from(edxList.querySelectorAll('.edx-card'));
    const currentIdx = cards.findIndex(c => c.dataset.edxId == edxId);
    if (currentIdx === -1) return;

    const targetIdx = direction === 'up' ? currentIdx - 1 : currentIdx + 1;
    if (targetIdx < 0 || targetIdx >= cards.length) return;

    // Swap DOM elements
    const currentCard = cards[currentIdx];
    const targetCard = cards[targetIdx];

    if (direction === 'up') {
        edxList.insertBefore(currentCard, targetCard);
    } else {
        edxList.insertBefore(targetCard, currentCard);
    }

    // Collect new order and save
    const orderedIds = Array.from(edxList.querySelectorAll('.edx-card'))
        .map(c => parseInt(c.dataset.edxId))
        .filter(id => !isNaN(id));

    try {
        const resp = await apiFetch('/api/edx/reorder', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ordered_ids: orderedIds })
        });
        if (!resp.ok) throw new Error('Reorder failed');

        if (sampleId === currentSampleId && draft === originalData) {
            await refreshAttachments(sampleId);
        }
    } catch (e) {
        console.error('EDX reorder failed:', e);
        showToast('Reorder failed', 'error');
    }
}

function renderDataFiles(files) {
    if (files.length === 0) {
        dataFileList.innerHTML = '';
        return;
    }

    dataFileList.innerHTML = files.map(f => `
        <div class="file-item">
            <div class="file-info">
                <div class="file-icon">📄</div>
                <div>
                    <div class="file-name">${escapeHtml(f.filename)}</div>
                    <div class="file-date">${escapeHtml(formatDate(f.uploaded_at))}</div>
                </div>
            </div>
            <div class="file-actions">
                <a href="${getUploadUrl(f.filepath)}" download="${escapeHtml(f.filename)}" class="file-action-btn" title="下载">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16">
                        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
                        <polyline points="7,10 12,15 17,10"/>
                        <line x1="12" y1="15" x2="12" y2="3"/>
                    </svg>
                </a>
                <button class="file-action-btn delete" onclick="deleteAttachment('datafiles', ${f.id})" title="删除">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16">
                        <polyline points="3,6 5,6 21,6"/>
                        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                    </svg>
                </button>
            </div>
        </div>
    `).join('');
}

function renderOtherFiles(files) {
    if (files.length === 0) {
        otherFileList.innerHTML = '';
        return;
    }

    otherFileList.innerHTML = files.map(f => `
        <div class="file-item">
            <div class="file-info">
                <div class="file-icon">📂</div>
                <div>
                    <div class="file-name">${escapeHtml(f.filename)}</div>
                    <div class="file-date">${escapeHtml(formatDate(f.uploaded_at))}</div>
                </div>
            </div>
            <div class="file-actions">
                <a href="${getUploadUrl(f.filepath)}" download="${escapeHtml(f.filename)}" class="file-action-btn" title="下载">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16">
                        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
                        <polyline points="7,10 12,15 17,10"/>
                        <line x1="12" y1="15" x2="12" y2="3"/>
                    </svg>
                </a>
                <button class="file-action-btn delete" onclick="deleteAttachment('otherfiles', ${f.id})" title="删除">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16">
                        <polyline points="3,6 5,6 21,6"/>
                        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                    </svg>
                </button>
            </div>
        </div>
    `).join('');
}

// ============================================================
// EDX Recognition
// ============================================================
async function recognizeEdx(edxId, btn) {
    const tableContainer = document.getElementById(`edxTable_${edxId}`);
    const originalBtnText = btn.innerHTML;
    const previousTable = Array.from(tableContainer.childNodes);

    // Capture the sample ID to detect navigation during long-running AI recognition
    const recognizingForSampleId = currentSampleId;

    btn.disabled = true;
    btn.innerHTML = '⏳ ...';
    tableContainer.innerHTML = `
        <div class="recognizing">
            <span class="loading-dot"></span>
            <span class="loading-dot"></span>
            <span class="loading-dot"></span>
            ${t('messages.recognizing')}
        </div>
    `;

    try {
        const resp = await apiFetch(`/api/edx/${edxId}/recognize`, { method: 'POST' });

        if (!resp.ok) {
            const err = await resp.json();
            throw new Error(err.error || t('messages.recognizeFailed'));
        }

        const data = await resp.json();
        const results = data.recognized_data;

        // Race condition guard: if user navigated away, the DOM elements for this
        // EDX entry may have been replaced. Re-query to check if they still exist.
        const currentTableContainer = document.getElementById(`edxTable_${edxId}`);
        if (currentSampleId !== recognizingForSampleId || !currentTableContainer) {
            console.log(`[recognizeEdx] User navigated away from ${recognizingForSampleId} during AI recognition. Results saved to DB but not rendered.`);
            showToast(t('messages.edxSuccess'), 'success');
            return;
        }

        const html = buildEdxTableHtml(results);
        currentTableContainer.innerHTML = html;

        // Check if we got meaningful data
        const hasData = results && (
            (typeof results === 'object' && !Array.isArray(results) && results.elements && results.elements.length > 0) ||
            (Array.isArray(results) && results.length > 0)
        );

        if (hasData) {
            showToast(t('messages.edxSuccess'), 'success');
        } else {
            showToast(t('messages.noData'), 'warning');
        }
    } catch (e) {
        // Only update DOM if still on the same sample
        const currentTableContainer = document.getElementById(`edxTable_${edxId}`);
        if (currentSampleId === recognizingForSampleId && currentTableContainer === tableContainer) {
            tableContainer.replaceChildren(...previousTable);
        }
        showToast(e.message, 'error');
    } finally {
        // Only restore button if it still exists in the current DOM
        if (btn && btn.isConnected) {
            btn.disabled = false;
            btn.innerHTML = originalBtnText;
        }
    }
}

// Make it globally accessible
window.recognizeEdx = recognizeEdx;

// ============================================================
// Delete Attachment
// ============================================================
async function deleteAttachment(type, id) {
    if (!confirm(t('messages.confirmDeleteFile'))) return;

    // Capture the sample ID to guard against navigation during async delete
    const deletingFromSampleId = currentSampleId;

    const urlMap = {
        photos: `/api/photos/${id}`,
        edx: `/api/edx/${id}`,
        xrd: `/api/xrd/${id}`,
        datafiles: `/api/datafiles/${id}`,
        otherfiles: `/api/otherfiles/${id}`
    };

    try {
        const resp = await apiFetch(urlMap[type], { method: 'DELETE' });
        if (!resp.ok) throw new Error(t('messages.deleteFailed'));

        showToast(t('messages.deleteSuccess'), 'success');
        // 重新加载（保持滚动位置），但仅当用户仍在查看同一个样品时
        if (currentSampleId && currentSampleId === deletingFromSampleId) {
            await refreshAttachments(deletingFromSampleId);
        }
    } catch (e) {
        showToast(e.message, 'error');
    }
}

// Make it globally accessible
window.deleteAttachment = deleteAttachment;

// ============================================================
// Image Modal
// ============================================================
function openModal(src) {
    modalImage.src = src;
    imageModal.style.display = 'flex';
    document.body.style.overflow = 'hidden';
}

function closeModal() {
    imageModal.style.display = 'none';
    document.body.style.overflow = '';
}

// Make globally accessible
window.openModal = openModal;
window.selectSample = selectSample;

// ============================================================
// Utilities
// ============================================================
function getUploadUrl(filepath) {
    // filepath is absolute, convert to relative URL
    // Example: C:\...\uploads\photos\xxx.jpg -> /uploads/photos/xxx.jpg
    if (!filepath) return '';
    const path = filepath.replace(/\\/g, '/');
    const start = path.lastIndexOf('/uploads/');
    if (start < 0) return '';
    const parts = path.slice(start + '/uploads/'.length).split('/');
    if (parts.some(part => !part || part === '.' || part === '..')) return '';
    return '/uploads/' + parts.map(part => encodeURIComponent(part).replaceAll("'", '%27')).join('/');
}

function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    const div = document.createElement('div');
    div.textContent = String(str);
    return div.innerHTML.replaceAll('"', '&quot;').replaceAll("'", '&#39;');
}

document.addEventListener('click', event => {
    const preview = event.target.closest('[data-preview]');
    if (event.target.closest('a[download]')) return;
    if (preview?.dataset.preview) openModal(preview.dataset.preview);
});

function formatDate(dateStr) {
    if (!dateStr) return '';
    const d = new Date(dateStr);
    if (isNaN(d.getTime())) return dateStr;
    return d.toLocaleDateString('zh-CN', {
        year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit'
    });
}

function debounce(fn, ms) {
    let timer;
    return (...args) => {
        clearTimeout(timer);
        timer = setTimeout(() => fn(...args), ms);
    };
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 3000);
}

// ============================================================
// Logout
// ============================================================
async function logout() {
    if (!journal.canLeave()) return;
    if (!confirm(t('messages.confirmLogout'))) return;
    try {
        await apiFetch('/api/logout', { method: 'POST' });
    } catch (e) { /* ignore */ }
    window.location.href = '/login';
}

window.logout = logout;

// ============================================================
// Export Samples
// ============================================================
function getExportStatusLabel(status) {
    const statusKeys = { 0: 'fail', 1: 'success', 2: 'pending', 3: 'growing', 4: 'done' };
    let normalized = Number(status);
    if (!Number.isInteger(normalized) || !statusKeys[normalized]) normalized = 2;
    return t(`form.status.${statusKeys[normalized]}`);
}

const exportFamily = document.getElementById('exportFamily');
const exportParent = document.getElementById('exportParent');
const exportDopant = document.getElementById('exportDopant');

function setFilterOptions(select, counts, current, keepMissing = false) {
    // A filter lost during refresh must start with zero matches, never a broader selection.
    if (keepMissing && !counts.has(current)) counts.set(current, 0);
    select.replaceChildren(...Array.from(counts, ([key, count]) =>
        new Option(filterLabel(key, select === exportFamily ? 'family' : select === exportParent ? 'parent' : 'dopant') + ' (' + count + ')', key)));
    select.value = counts.has(current) ? current : '';
}

function updateExportSelectionCount() {
    const total = exportSelectionList.querySelectorAll('input:checked').length;
    const outside = exportSelectionList.querySelectorAll('label[hidden] input:checked').length;
    exportSelectionCount.textContent = outside
        ? t('exportSelection.outside', total, total - outside, outside)
        : t('exportSelection.selectedCount', total);
    exportSelectionConfirmBtn.textContent = t('exportSelection.confirm') + ' ' +
        pendingExportFormat.toUpperCase() + ' (' + total + ')';
    exportSelectionConfirmBtn.disabled = !total || exportSelectionBusy;
}

// Keep each checkbox mounted so changing filters preserves the selection.
function filterExportRows(initial = false) {
    const family = exportFamily.value;
    let visible = 0;
    exportSelectionSamples.forEach((sample, index) => {
        const row = exportSelectionList.children[index];
        row.hidden = !matchesFamily(sample, family) || !matchesParent(sample, exportParent.value) || !matchesDopant(sample, exportDopant.value);
        if (!row.hidden) visible++;
        else if (initial) row.querySelector('input').checked = false;
    });
    exportSelectionList.lastElementChild.hidden = visible > 0;
    exportSelectionList.scrollTop = 0;
    exportSelectionSelectAllBtn.disabled = !visible;
    updateExportSelectionCount();
}

function refreshExportFilters(parent, dopant, initial = false) {
    const matching = exportSelectionSamples.filter(s => matchesFamily(s, exportFamily.value));
    exportParent.hidden = !hasParents(matching, exportFamily.value) && !(initial && parent);
    setFilterOptions(exportParent, familyOptions(matching, 'parent_compound'), exportParent.hidden ? '' : parent, initial);
    const scoped = matching.filter(s => matchesParent(s, exportParent.value));
    setFilterOptions(exportDopant, dopantOptions(scoped), dopant, initial);
}

function renderExportSelectionSamples(samples) {
    if (!exportSelectionList) return;
    exportSelectionList.replaceChildren();
    exportFamily.onchange = () => {
        refreshExportFilters('', exportDopant.value);
        filterExportRows();
    };
    exportParent.onchange = () => {
        refreshExportFilters(exportParent.value, exportDopant.value);
        filterExportRows();
    };
    exportDopant.onchange = () => filterExportRows();
    samples.forEach(sample => {
        const item = document.createElement('label');
        item.className = 'export-selection-item';

        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.value = sample.id || '';
        checkbox.checked = true;
        checkbox.addEventListener('change', updateExportSelectionCount);

        const info = document.createElement('span');
        info.className = 'export-selection-item-info';
        const id = document.createElement('span');
        id.className = 'export-selection-item-id';
        id.textContent = sample.id || '';
        const meta = document.createElement('span');
        meta.className = 'export-selection-item-meta';
        meta.textContent = `${sample.target_product || '—'} · ${getExportStatusLabel(sample.is_successful)}`;
        if (sample.parent_compound) meta.textContent += ' · ' + sample.parent_compound;
        if (sample.dopants) meta.textContent += ' · ' + (sample.dopants.join(' + ') || classificationText('undoped'));
        info.append(id, meta);

        item.append(checkbox, info);
        exportSelectionList.appendChild(item);
    });
    const empty = document.createElement('div');
    empty.className = 'export-selection-empty';
    empty.textContent = t('messages.noMatch');
    exportSelectionList.appendChild(empty);
    filterExportRows(true);
}

function setExportSelectionChecked(checked) {
    exportSelectionList.querySelectorAll('input[type="checkbox"]').forEach(checkbox => {
        if (!checked || !checkbox.parentNode.hidden) checkbox.checked = checked;
    });
    updateExportSelectionCount();
}

function closeExportSelection(force = false) {
    if (exportSelectionBusy && !force) return;
    exportSelectionRequestId += 1;
    if (exportSelectionModal) exportSelectionModal.hidden = true;
    pendingExportFormat = null;
    exportSelectionSamples = [];
}

async function openExportSelection(format) {
    if (!exportSelectionModal || !exportSelectionList || exportSelectionBusy) return;
    const requestId = ++exportSelectionRequestId;
    const initialFamily = familyFilter, initialParent = parentFilter, initialDopant = dopantFilter;
    pendingExportFormat = format === 'pptx' ? 'pptx' : 'csv';
    exportSelectionModal.hidden = false;
    exportSelectionList.textContent = t('messages.exportSelectionLoading');
    exportSelectionCount.textContent = '';
    exportSelectionConfirmBtn.textContent = t('exportSelection.confirm');
    exportFamily.replaceChildren();
    exportParent.hidden = true;
    exportParent.replaceChildren();
    exportDopant.replaceChildren();
    exportSelectionSelectAllBtn.disabled = true;
    exportSelectionClearAllBtn.disabled = true;
    if (exportSelectionConfirmBtn) exportSelectionConfirmBtn.disabled = true;

    try {
        const response = await fetch('/api/samples');
        if (!response.ok) throw new Error('sample list request failed');
        const samples = await response.json();
        if (!Array.isArray(samples)) throw new Error('invalid sample list');
        if (requestId !== exportSelectionRequestId) return;
        exportSelectionSamples = samples;
        setFilterOptions(exportFamily, familyOptions(samples), initialFamily, true);
        refreshExportFilters(initialParent, initialDopant, true);
        renderExportSelectionSamples(samples);
        exportSelectionClearAllBtn.disabled = false;
    } catch (e) {
        if (requestId !== exportSelectionRequestId) return;
        closeExportSelection();
        showToast(t('messages.exportSelectionLoadFailed'), 'error');
    }
}

async function downloadSelectedExport(format, sampleIds) {
    const endpoint = format === 'pptx'
        ? `/api/samples/export_pptx?lang=${currentLang}`
        : `/api/samples/export?lang=${currentLang}`;
    const response = await apiFetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sample_ids: sampleIds })
    });
    if (!response.ok) throw new Error('selected export request failed');

    const blob = await response.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `samples_export_${currentLang}_${new Date().toISOString().slice(0, 10)}.${format === 'pptx' ? 'pptx' : 'csv'}`;
    document.body.appendChild(a);
    a.click();
    window.URL.revokeObjectURL(url);
    document.body.removeChild(a);
}

async function confirmExportSelection() {
    if (!exportSelectionList || !pendingExportFormat) return;
    const sampleIds = Array.from(
        exportSelectionList.querySelectorAll('input[type="checkbox"]:checked')
    ).map(checkbox => checkbox.value);
    if (sampleIds.length === 0) {
        showToast(t('messages.exportSelectionEmpty'), 'warning');
        return;
    }

    if (exportSelectionConfirmBtn) exportSelectionConfirmBtn.disabled = true;
    exportSelectionBusy = true;
    try {
        await downloadSelectedExport(pendingExportFormat, sampleIds);
        closeExportSelection(true);
        showToast(t('messages.exportSuccess'), 'success');
    } catch (e) {
        showToast(t('messages.exportFailed'), 'error');
    } finally {
        exportSelectionBusy = false;
        if (exportSelectionConfirmBtn) exportSelectionConfirmBtn.disabled = false;
        if (pendingExportFormat) updateExportSelectionCount();
    }
}

function exportSamples() {
    openExportSelection('csv');
}

window.exportSamples = exportSamples;

function exportSamplesPptx() {
    openExportSelection('pptx');
}

window.exportSamplesPptx = exportSamplesPptx;

// ============================================================
// Microsoft To Do Integration
// ============================================================

async function getMsStatus() {
    const resp = await fetch('/api/ms-status');
    if (!resp.ok) throw new Error(t('msTodo.failed'), {cause: resp.status});
    return resp.json();
}

async function checkMsStatus() {
    try {
        const data = await getMsStatus();
        const btn = document.getElementById('msTodoBtn');
        const icon = document.getElementById('msTodoIcon');
        const label = document.getElementById('msTodoLabel');
        if (!btn) return;

        if (!data.configured) {
            btn.classList.add('ms-not-configured');
            btn.classList.remove('ms-connected');
            icon.textContent = '📋';
            label.textContent = t('msTodo.connect');
        } else if (data.connected) {
            btn.classList.add('ms-connected');
            btn.classList.remove('ms-not-configured');
            icon.textContent = '✅';
            label.textContent = t('msTodo.connected');
        } else {
            btn.classList.remove('ms-connected', 'ms-not-configured');
            icon.textContent = '📋';
            label.textContent = t(data.needs_reset ? 'msTodo.reset' : 'msTodo.connect');
        }
    } catch (e) {
        console.error('检查 MS To Do 状态失败', e);
    }
}

async function handleMsTodo() {
    try {
        const data = await getMsStatus();

        if (!data.configured) {
            showToast(t('msTodo.notConfigured'), 'warning');
            return;
        }

        const disconnect = data.connected || data.needs_reset;
        if (disconnect && !confirm(t('msTodo.confirmDisconnect'))) return;
        const result = await apiFetch(disconnect ? '/api/ms-disconnect' : '/auth/microsoft', {method: 'POST'});
        if (!result.ok) throw new Error(t('msTodo.failed'), {cause: result.status});
        if (disconnect) {
            showToast(t('msTodo.disconnect'), 'info');
            await checkMsStatus();
            return;
        }
        const url = new URL((await result.json()).auth_url);
        if (url.protocol !== 'https:') throw new Error(t('msTodo.failed'));
        window.location.href = url.href;
    } catch (e) {
        showToast(t(e.cause === 401 ? 'msTodo.expired' : 'msTodo.failed'), 'error');
    }
}

window.handleMsTodo = handleMsTodo;

// ============================================================
// Sintering Time Helpers
// ============================================================

/**
 * Convert ISO datetime string to datetime-local input value (YYYY-MM-DDTHH:MM)
 */
function isoToDatetimeLocal(isoStr) {
    if (!isoStr) return '';
    if (/^\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d)?$/.test(isoStr)) return isoStr.slice(0, 16).replace(' ', 'T');
    // Support both ISO ("2026-04-16T14:30:00") and already-local formats
    let d;
    try {
        // datetime-local format is already local; if stored as ISO with offset, parse correctly
        d = new Date(isoStr);
        if (isNaN(d.getTime())) return isoStr;
        const pad = n => String(n).padStart(2, '0');
        return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
    } catch (e) {
        return isoStr;
    }
}

/**
 * Convert datetime-local string back to a display-friendly string for storage.
 * We store exactly the string from the input (local time, no timezone offset).
 */
function datetimeLocalToIso(localStr) {
    return localStr || '';
}

// Represent the configured server's local clock as UTC to avoid browser timezone/DST conversions.
function phaseAt(start, hours) {
    if (clockOffset === null || !start || hours == null || String(hours).trim() === '') return null;
    const duration = Number(hours);
    const local = start.replace(' ', 'T');
    if (!/^\d{4}-\d\d-\d\d(?:T\d\d:\d\d(?::\d\d(?:\.\d+)?)?)?$/.test(local)) return null;
    const began = Date.parse((local.length === 10 ? local + 'T00:00' : local) + 'Z');
    const elapsed = Date.now() + clockOffset - began;
    if (!Number.isFinite(elapsed) || !Number.isFinite(duration) || duration < 0) return null;
    return elapsed < 0 ? 2 : elapsed < duration * 3600000 ? 3 : 4;
}

function previewPhase() {
    if (clockOffset === null) return;
    if (!autoPhase && !togglePending.classList.contains('active') && !toggleGrowing.classList.contains('active')) return;
    const phase = phaseAt(sinteringStartInput.value, sinteringDurationInput.value);
    if (phase === null && !autoPhase) return;
    autoPhase = phase !== null;
    togglePending.classList.toggle('active', phase === null || phase === 2);
    toggleGrowing.classList.toggle('active', phase === 3);
    toggleDone.classList.toggle('active', phase === 4);
}

function refreshSintering() {
    if (document.hidden) return;
    if (autoPhase) previewPhase();
    const changed = catalog.some(s => {
        if (!s.status_auto) return false;
        const phase = phaseAt(s.sintering_start, s.sintering_duration);
        return phase !== null && phase !== s.is_successful;
    });
    if (changed && !isReorderMode) loadSampleList(searchInput.value, true);
}

/**
 * Compute sintering end time from start + duration, display in sinteringEndInput.
 */
function updateSinteringEnd() {
    previewPhase();
    const startVal = sinteringStartInput.value;
    const durVal = sinteringDurationInput.value;

    if (!startVal || durVal === '' || durVal === null) {
        sinteringEndInput.value = '';
        return;
    }

    const startDate = new Date(startVal + 'Z');
    const durationHours = parseFloat(durVal);

    if (isNaN(startDate.getTime()) || isNaN(durationHours) || durationHours < 0) {
        sinteringEndInput.value = '';
        return;
    }

    const endDate = new Date(startDate.getTime() + durationHours * 3600 * 1000);
    if (isNaN(endDate.getTime())) { sinteringEndInput.value = ''; return; }
    const weekdays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
    const weekday = weekdays[endDate.getUTCDay()];
    const endStr = endDate.toISOString().slice(0, 16).replace('T', ' ') + '  ' + weekday;
    sinteringEndInput.value = endStr;
}

// ============================================================
// Drag & Drop Reordering (Manual Sort)
// ============================================================
let dragSrcEl = null;

function bindDragAndDrop() {
    const items = sampleList.querySelectorAll('.sample-item[draggable="true"]');
    items.forEach(item => {
        item.addEventListener('dragstart', handleDragStart);
        item.addEventListener('dragover', handleDragOver);
        item.addEventListener('dragenter', handleDragEnter);
        item.addEventListener('dragleave', handleDragLeave);
        item.addEventListener('drop', handleDrop);
        item.addEventListener('dragend', handleDragEnd);
    });

    // Touch support for mobile drag
    let touchStartY = 0;
    let touchItem = null;
    let placeholder = null;

    items.forEach(item => {
        const handle = item.querySelector('.drag-handle');
        if (!handle) return;

        handle.addEventListener('touchstart', (e) => {
            e.preventDefault();
            touchItem = item;
            touchStartY = e.touches[0].clientY;
            item.classList.add('dragging');
        }, { passive: false });

        handle.addEventListener('touchmove', (e) => {
            if (!touchItem) return;
            e.preventDefault();
            const touchY = e.touches[0].clientY;
            const elements = document.elementsFromPoint(e.touches[0].clientX, touchY);
            const targetItem = elements.find(el => el.classList && el.classList.contains('sample-item') && el !== touchItem);
            
            if (targetItem) {
                const rect = targetItem.getBoundingClientRect();
                const midY = rect.top + rect.height / 2;
                if (touchY < midY) {
                    sampleList.insertBefore(touchItem, targetItem);
                } else {
                    sampleList.insertBefore(touchItem, targetItem.nextSibling);
                }
            }
        }, { passive: false });

        handle.addEventListener('touchend', () => {
            if (touchItem) {
                touchItem.classList.remove('dragging');
                touchItem = null;
                saveReorder();
            }
        });
    });
}

function handleDragStart(e) {
    dragSrcEl = this;
    this.classList.add('dragging');
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', this.dataset.id);
}

function handleDragOver(e) {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';

    const draggingEl = dragSrcEl;
    if (!draggingEl || draggingEl === this) return;

    const rect = this.getBoundingClientRect();
    const midY = rect.top + rect.height / 2;

    if (e.clientY < midY) {
        sampleList.insertBefore(draggingEl, this);
    } else {
        sampleList.insertBefore(draggingEl, this.nextSibling);
    }
}

function handleDragEnter(e) {
    e.preventDefault();
    this.classList.add('drag-over');
}

function handleDragLeave() {
    this.classList.remove('drag-over');
}

function handleDrop(e) {
    e.stopPropagation();
    e.preventDefault();
    this.classList.remove('drag-over');
    return false;
}

function handleDragEnd() {
    this.classList.remove('dragging');
    sampleList.querySelectorAll('.sample-item').forEach(item => {
        item.classList.remove('drag-over');
    });
    // 保存新顺序
    saveReorder();
}

async function saveReorder() {
    if (hasListFilter()) return;
    const items = sampleList.querySelectorAll('.sample-item');
    const orderedIds = Array.from(items).map(item => item.dataset.id).filter(Boolean);

    if (orderedIds.length === 0) return;

    try {
        const resp = await apiFetch('/api/samples/reorder', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ordered_ids: orderedIds })
        });

        if (!resp.ok) throw new Error(t('messages.reorderFailed'));
        showToast(t('messages.reorderSaved'), 'success');
    } catch (e) {
        console.error('Reorder failed:', e);
        showToast(t('messages.reorderFailed'), 'error');
    }
}

// ============================================================
// Sort Mode Toggle
// ============================================================
function toggleSortMode() {
    sortMode = sortMode === 'date' ? 'manual' : 'date';
    localStorage.setItem('crystal_sort_mode', sortMode);
    // 切换排序模式时自动退出编辑排序
    isReorderMode = false;
    updateSortBtn();
    updateReorderBtn();
    loadSampleList(searchInput.value);
}

function updateSortBtn() {
    const btn = document.getElementById('sortToggleBtn');
    if (!btn) return;
    const icon = btn.querySelector('.sort-icon');
    const label = btn.querySelector('.sort-label');
    if (sortMode === 'manual') {
        btn.classList.add('sort-manual-active');
        if (icon) icon.textContent = '✋';
        if (label) label.textContent = t('messages.sortManual');
    } else {
        btn.classList.remove('sort-manual-active');
        if (icon) icon.textContent = '📅';
        if (label) label.textContent = t('messages.sortByDate');
    }
}

window.toggleSortMode = toggleSortMode;

// ============================================================
// Reorder Mode Toggle (编辑顺序按钮)
// ============================================================
function toggleReorderMode() {
    isReorderMode = !isReorderMode;
    updateReorderBtn();
    loadSampleList(searchInput.value);
}

function updateReorderBtn() {
    const btn = document.getElementById('reorderBtn');
    if (!btn) return;

    // 只在全屏 + 手动排序模式下显示按钮
    const shouldShow = sortMode === 'manual' && isFullscreenList() && !hasListFilter();
    btn.style.display = shouldShow ? 'inline-flex' : 'none';

    if (isReorderMode) {
        btn.classList.add('reorder-active');
        btn.innerHTML = t('messages.doneOrder');
    } else {
        btn.classList.remove('reorder-active');
        btn.innerHTML = t('messages.editOrder');
    }
}

window.toggleReorderMode = toggleReorderMode;

// Initialize buttons on load
document.addEventListener('DOMContentLoaded', () => {
    updateSortBtn();
    updateReorderBtn();
});

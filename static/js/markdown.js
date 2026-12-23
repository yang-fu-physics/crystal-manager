const safeMarkdown = window.markdownit({html: false, breaks: true})
    .use(window.markdownitDollarmath.dollarmathPlugin, {
        allow_space: false,
        allow_digits: false,
        allow_labels: false,
        renderer: (content, {displayMode}) => window.katex.renderToString(content, {
            displayMode, output: 'mathml', throwOnError: false, trust: false,
        }),
    });
const journalImagePath = /^\/api\/family-note\/images\/([a-f0-9]{32})$/;
safeMarkdown.renderer.rules.image = (tokens, index, options, env, renderer) => {
    const alt = safeMarkdown.utils.escapeHtml(renderer.renderInlineAsText(tokens[index].children, options, env));
    const src = tokens[index].attrGet('src');
    const match = journalImagePath.exec(src);
    if (!match || !env.journalImages) return alt;
    const url = env.journalImages.get(match[1])?.url || src;
    return `<img class="journal-image" loading="lazy" src="${safeMarkdown.utils.escapeHtml(url)}" alt="${alt}">`;
};
safeMarkdown.renderer.rules.link_open = (tokens, index, options, env, renderer) => {
    tokens[index].attrSet('target', '_blank');
    tokens[index].attrSet('rel', 'noopener noreferrer');
    return renderer.renderToken(tokens, index, options);
};
safeMarkdown.validateLink = url => /^(https?:\/\/|mailto:)/i.test(url);

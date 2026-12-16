const safeMarkdown = window.markdownit({html: false, breaks: true})
    .use(window.markdownitDollarmath.dollarmathPlugin, {
        allow_space: false,
        allow_digits: false,
        allow_labels: false,
        renderer: (content, {displayMode}) => window.katex.renderToString(content, {
            displayMode, output: 'mathml', throwOnError: false, trust: false,
        }),
    });
safeMarkdown.renderer.rules.image = (tokens, index, options, env, renderer) =>
    safeMarkdown.utils.escapeHtml(renderer.renderInlineAsText(tokens[index].children, options, env));
safeMarkdown.renderer.rules.link_open = (tokens, index, options, env, renderer) => {
    tokens[index].attrSet('target', '_blank');
    tokens[index].attrSet('rel', 'noopener noreferrer');
    return renderer.renderToken(tokens, index, options);
};
safeMarkdown.validateLink = url => /^(https?:\/\/|mailto:)/i.test(url);

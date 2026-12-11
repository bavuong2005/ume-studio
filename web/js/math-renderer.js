'use strict';
/* Offline-safe renderer for the small LaTeX subset commonly returned by Vivi. */
(() => {
  function group(source, at) {
    if (source[at] !== '{') return [source[at] || '', at + 1];
    let depth = 1, value = '', i = at + 1;
    for (; i < source.length && depth; i++) {
      const ch = source[i];
      if (ch === '\\' && i + 1 < source.length) { value += ch + source[++i]; continue; }
      if (ch === '{') depth++;
      else if (ch === '}' && --depth === 0) break;
      value += ch;
    }
    return [value, i + 1];
  }
  function appendLatex(parent, source) {
    let i = 0;
    const add = value => parent.append(document.createTextNode(value));
    const arg = () => { while (/\s/.test(source[i] || '')) i++; const result = group(source, i); i = result[1]; return result[0]; };
    const symbols = {rightarrow:'→',leftarrow:'←',rightleftarrows:'⇄',to:'→',times:'×',cdot:'·',pm:'±',le:'≤',leq:'≤',ge:'≥',geq:'≥',neq:'≠',approx:'≈',infty:'∞',sum:'∑',prod:'∏',alpha:'α',beta:'β',gamma:'γ',theta:'θ',lambda:'λ',pi:'π',sigma:'σ',Delta:'Δ',quad:'\u00a0\u00a0',qquad:'\u00a0\u00a0\u00a0\u00a0'};
    while (i < source.length) {
      const ch = source[i++];
      if (ch === '{' || ch === '}') continue;
      if (ch === '_' || ch === '^') { const mark = document.createElement(ch === '_' ? 'sub' : 'sup'); appendLatex(mark, arg()); parent.append(mark); continue; }
      if (ch !== '\\') { add(ch); continue; }
      if (source[i] === '\\') { i++; parent.append(document.createElement('br')); continue; }
      const start = i; while (/[A-Za-z]/.test(source[i] || '')) i++;
      if (start === i) { add(source[i++] || ''); continue; }
      const command = source.slice(start, i);
      if (command === 'text' || command === 'mathrm' || command === 'operatorname') { add(arg()); continue; }
      if (command === 'frac' || command === 'dfrac' || command === 'tfrac') {
        const fraction = document.createElement('span'); fraction.className = 'math-fraction';
        const top = document.createElement('span'), bottom = document.createElement('span'); top.className = 'math-numerator'; bottom.className = 'math-denominator';
        appendLatex(top, arg()); appendLatex(bottom, arg()); fraction.append(top, bottom); parent.append(fraction); continue;
      }
      if (command === 'underbrace') {
        const brace = document.createElement('span'); brace.className = 'math-underbrace'; const content = document.createElement('span'); content.className = 'math-underbrace-content'; appendLatex(content, arg()); brace.append(content);
        if (source[i] === '_') { i++; const note = document.createElement('span'); note.className = 'math-underbrace-label'; appendLatex(note, arg()); brace.append(note); }
        parent.append(brace); continue;
      }
      if (command !== 'left' && command !== 'right') add(symbols[command] || command);
    }
  }
  function render(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, { acceptNode(node) { return /[\\$]/.test(node.nodeValue || '') && !node.parentElement?.closest('pre,code,.math-expression') ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT; } });
    const nodes = []; while (walker.nextNode()) nodes.push(walker.currentNode);
    const delimiters = /\$\$([\s\S]+?)\$\$|\$([^$\n]+)\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)/g;
    for (const node of nodes) { const text = node.nodeValue, fragment = document.createDocumentFragment(); let last = 0, match, found = false; delimiters.lastIndex = 0;
      while ((match = delimiters.exec(text))) { found = true; fragment.append(document.createTextNode(text.slice(last, match.index))); const display = match[1] !== undefined || match[3] !== undefined; const expression = match[1] ?? match[2] ?? match[3] ?? match[4]; const wrapper = document.createElement(display ? 'div' : 'span'); wrapper.className = `math-expression ${display ? 'math-display' : 'math-inline'}`; wrapper.setAttribute('role', 'math'); wrapper.setAttribute('aria-label', expression.trim()); appendLatex(wrapper, expression.trim()); fragment.append(wrapper); last = delimiters.lastIndex; }
      if (found) { fragment.append(document.createTextNode(text.slice(last))); node.replaceWith(fragment); }
    }
  }
  window.MathRenderer = { render };
  const attach = () => {
    if (!window.Chatbot || window.Chatbot.__mathRendererAttached) return;
    const original = window.Chatbot.markdown;
    if (typeof original !== 'function') return;
    window.Chatbot.markdown = function (root, text) { original.call(this, root, text); render(root); };
    window.Chatbot.__mathRendererAttached = true;
  };
  attach();
})();

'use strict';
/* Small CommonMark-style renderer for chat replies. Builds DOM nodes only (never innerHTML),
 * so model output cannot inject markup. Supports: **strong**, *em*, ***both***, `code`,
 * fenced code blocks, headings, lists (nested), blockquotes, hr, http(s) links, soft breaks.
 * Emphasis follows the CommonMark delimiter-run rules, so *"quoted text"* and emoji/punctuation work. */
(() => {
  const PUNCT = /[\p{P}\p{S}]/u, SPACE = /\s/u, ESCAPABLE = /[!-\/:-@\[-`{-~]/;
  const isSpace = c => c === undefined || c === '' || SPACE.test(c);
  const isPunct = c => !!c && PUNCT.test(c);

  function parseInline(src) {
    const nodes = []; let text = '';
    const flush = () => { if (text) { nodes.push({ type: 'text', text }); text = ''; } };
    for (let i = 0; i < src.length;) {
      const ch = src[i];
      if (ch === '\\' && i + 1 < src.length && ESCAPABLE.test(src[i + 1])) { text += src[i + 1]; i += 2; continue; }
      if (ch === '`') {
        let n = 1; while (src[i + n] === '`') n++;
        let j = i + n, end = -1;
        while (j < src.length) {
          if (src[j] === '`') { let m = 1; while (src[j + m] === '`') m++; if (m === n) { end = j; break; } j += m; } else j++;
        }
        if (end < 0) { text += '`'.repeat(n); i += n; continue; }
        let code = src.slice(i + n, end).replace(/\n/g, ' ');
        if (code.length > 2 && code.startsWith(' ') && code.endsWith(' ') && code.trim()) code = code.slice(1, -1);
        flush(); nodes.push({ type: 'code', text: code }); i = end + n; continue;
      }
      if (ch === '[') {
        const m = /^\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/.exec(src.slice(i));
        if (m) { flush(); nodes.push({ type: 'link', text: m[1], href: m[2] }); i += m[0].length; continue; }
      }
      if (ch === '*' || ch === '_') {
        let n = 1; while (src[i + n] === ch) n++;
        const prev = src[i - 1], next = src[i + n];
        const prevS = isSpace(prev), nextS = isSpace(next), prevP = isPunct(prev), nextP = isPunct(next);
        const left = !nextS && (!nextP || prevS || prevP);
        const right = !prevS && (!prevP || nextS || nextP);
        const open = ch === '*' ? left : left && (!right || prevP);
        const close = ch === '*' ? right : right && (!left || nextP);
        flush(); nodes.push({ type: 'delim', ch, len: n, open, close }); i += n; continue;
      }
      if (ch === '\n') { text = text.replace(/ +$/, ''); flush(); nodes.push({ type: 'br' }); i++; while (src[i] === ' ') i++; continue; }
      text += ch; i++;
    }
    flush();
    // CommonMark "process emphasis": match each closer with the nearest compatible opener.
    for (let c = 0; c < nodes.length; c++) {
      const cl = nodes[c];
      if (cl.type !== 'delim' || !cl.close || cl.len === 0) continue;
      let o = c - 1;
      for (; o >= 0; o--) {
        const op = nodes[o];
        if (op.type === 'delim' && op.ch === cl.ch && op.open && op.len > 0) {
          if ((op.close || cl.open) && (op.len + cl.len) % 3 === 0 && !(op.len % 3 === 0 && cl.len % 3 === 0)) continue;
          break;
        }
      }
      if (o < 0) continue;
      const op = nodes[o], use = op.len >= 2 && cl.len >= 2 ? 2 : 1;
      const children = nodes.splice(o + 1, c - o - 1);
      nodes.splice(o + 1, 0, { type: use === 2 ? 'strong' : 'em', children });
      op.len -= use; cl.len -= use;
      c = o + 1; // closer now sits at o+2; the loop increment revisits it for leftover length
    }
    return nodes;
  }

  function appendNodes(parent, nodes) {
    for (const n of nodes) {
      if (n.type === 'text') parent.append(document.createTextNode(n.text));
      else if (n.type === 'delim') { if (n.len > 0) parent.append(document.createTextNode(n.ch.repeat(n.len))); }
      else if (n.type === 'br') parent.append(document.createElement('br'));
      else if (n.type === 'code') { const e = document.createElement('code'); e.textContent = n.text; parent.append(e); }
      else if (n.type === 'link') { const a = document.createElement('a'); a.textContent = n.text; a.href = n.href; a.target = '_blank'; a.rel = 'noopener noreferrer'; parent.append(a); }
      else { const e = document.createElement(n.type); appendNodes(e, n.children); parent.append(e); }
    }
  }
  const inline = (parent, src) => appendNodes(parent, parseInline(src));

  const KEYWORDS = /(\/\/[^\n]*|#[^\n]*|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\b(?:const|let|var|function|return|if|else|for|while|class|def|import|from|True|False|None|async|await)\b)/g;
  function codeBlock(part) {
    const pre = document.createElement('pre'), code = document.createElement('code');
    let last = 0;
    for (const m of part.matchAll(KEYWORDS)) {
      code.append(document.createTextNode(part.slice(last, m.index)));
      const span = document.createElement('span');
      span.className = /^(\/\/|#)/.test(m[0]) ? 'token-comment' : /^["']/.test(m[0]) ? 'token-string' : 'token-key';
      span.textContent = m[0]; code.append(span); last = m.index + m[0].length;
    }
    code.append(document.createTextNode(part.slice(last)));
    pre.append(code); return pre;
  }

  const LI = /^( *)([-*+]|\d{1,9}[.)])\s+(.*)$/;
  const HEADING = /^ {0,3}(#{1,6})\s+(.*)$/;
  const HR = /^ {0,3}([-*_])(?:\s*\1){2,}\s*$/;
  const FENCE = /^ {0,3}(`{3,}|~{3,})\s*([^\n`]*)$/;
  const QUOTE = /^ {0,3}>/;
  const startsBlock = l => FENCE.test(l) || HEADING.test(l) || HR.test(l) || QUOTE.test(l) || LI.test(l);

  function buildList(lines) {
    const first = LI.exec(lines[0]), base = first[1].length, ordered = /\d/.test(first[2]);
    const list = document.createElement(ordered ? 'ol' : 'ul');
    if (ordered && parseInt(first[2], 10) !== 1) list.start = parseInt(first[2], 10);
    let li = null, text = [], sub = [];
    const flush = () => {
      if (!li) return;
      inline(li, text.join('\n'));
      if (sub.length) li.append(buildList(sub));
      list.append(li); li = null; text = []; sub = [];
    };
    for (const raw of lines) {
      if (!raw.trim()) continue;
      const m = LI.exec(raw);
      if (m && m[1].length < base + 2) { flush(); li = document.createElement('li'); text = [m[3]]; }
      else if (m || sub.length) sub.push(raw);
      else text.push(raw.trim());
    }
    flush();
    return list;
  }

  function render(root, source) {
    root.replaceChildren();
    const lines = String(source).replace(/\r\n?/g, '\n').split('\n');
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) { i++; continue; }
      let m = FENCE.exec(line);
      if (m) { // unterminated fences (while streaming) run to the end
        const mark = m[1][0], size = m[1].length, close = new RegExp('^ {0,3}' + (mark === '`' ? '`' : '~') + '{' + size + ',}\\s*$'), buf = [];
        i++; while (i < lines.length && !close.test(lines[i])) buf.push(lines[i++]);
        i++; root.append(codeBlock(buf.join('\n'))); continue;
      }
      if ((m = HEADING.exec(line))) { const h = document.createElement('h' + Math.min(m[1].length + 1, 6)); inline(h, m[2].replace(/\s+#+\s*$/, '')); root.append(h); i++; continue; }
      if (HR.test(line)) { root.append(document.createElement('hr')); i++; continue; }
      if (QUOTE.test(line)) {
        const buf = []; while (i < lines.length && QUOTE.test(lines[i])) buf.push(lines[i++].replace(/^ {0,3}> ?/, ''));
        const q = document.createElement('blockquote'); render(q, buf.join('\n')); root.append(q); continue;
      }
      if (LI.test(line)) {
        const firstM = LI.exec(line), baseIndent = firstM[1].length, baseOrd = /\d/.test(firstM[2]);
        const sameList = l => {
          const lm = LI.exec(l);
          return lm && (lm[1].length >= baseIndent + 2 || /\d/.test(lm[2]) === baseOrd);
        };
        const buf = [];
        while (i < lines.length) {
          const l = lines[i];
          if (sameList(l)) buf.push(l);
          else if (!l.trim()) { let k = i + 1; while (k < lines.length && !lines[k].trim()) k++; if (k < lines.length && sameList(lines[k])) buf.push(l); else break; }
          else if (/^ {2,}\S/.test(l) && !FENCE.test(l)) buf.push(l);
          else break;
          i++;
        }
        root.append(buildList(buf)); continue;
      }
      const buf = [];
      while (i < lines.length && lines[i].trim() && (buf.length === 0 || !startsBlock(lines[i]))) buf.push(lines[i++].replace(/^\s+/, ''));
      const p = document.createElement('p'); inline(p, buf.join('\n')); root.append(p);
    }
  }
  window.Markdown = { render };
})();

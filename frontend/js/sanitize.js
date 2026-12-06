/**
 * Safe DOM helpers and whitelist Markdown-lite renderer (no innerHTML).
 */

export function clearEl(node) {
  while (node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, val] of Object.entries(attrs || {})) {
    if (val === null || val === undefined || val === false) continue;
    if (key === "className") {
      node.className = String(val);
    } else if (key === "dataset" && typeof val === "object") {
      for (const [dk, dv] of Object.entries(val)) {
        node.dataset[dk] = String(dv);
      }
    } else if (key.startsWith("on") && typeof val === "function") {
      node.addEventListener(key.slice(2).toLowerCase(), val);
    } else if (key === "textContent") {
      node.textContent = String(val);
    } else if (val === true) {
      node.setAttribute(key, "");
    } else {
      node.setAttribute(key, String(val));
    }
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    if (typeof child === "string" || typeof child === "number") {
      node.appendChild(document.createTextNode(String(child)));
    } else {
      node.appendChild(child);
    }
  }
  return node;
}

function appendInlineNodes(parent, text, doc) {
  const tokenRe = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|\[S\d+\])/g;
  let lastIdx = 0;
  let match;
  while ((match = tokenRe.exec(text)) !== null) {
    if (match.index > lastIdx) {
      parent.appendChild(doc.createTextNode(text.slice(lastIdx, match.index)));
    }
    const tok = match[0];
    if (tok.startsWith("**") && tok.endsWith("**")) {
      const strong = doc.createElement("strong");
      strong.textContent = tok.slice(2, -2);
      parent.appendChild(strong);
    } else if (tok.startsWith("*") && tok.endsWith("*")) {
      const em = doc.createElement("em");
      em.textContent = tok.slice(1, -1);
      parent.appendChild(em);
    } else if (tok.startsWith("`") && tok.endsWith("`")) {
      const code = doc.createElement("code");
      code.textContent = tok.slice(1, -1);
      parent.appendChild(code);
    } else if (/^\[S\d+\]$/.test(tok)) {
      const cite = doc.createElement("span");
      cite.className = "sp-cite";
      cite.textContent = tok;
      parent.appendChild(cite);
    } else if (tok.startsWith("[")) {
      const sep = tok.indexOf("](");
      const label = tok.slice(1, sep);
      const url = tok.slice(sep + 2, -1).trim();
      if (/^https?:\/\//i.test(url)) {
        const a = doc.createElement("a");
        a.textContent = label;
        a.href = url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        parent.appendChild(a);
      } else {
        parent.appendChild(doc.createTextNode(label));
      }
    }
    lastIdx = tokenRe.lastIndex;
  }
  if (lastIdx < text.length) {
    parent.appendChild(doc.createTextNode(text.slice(lastIdx)));
  }
}

function parseTableRow(line) {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

function isTableSeparator(line) {
  const cells = parseTableRow(line);
  return cells.length > 0 && cells.every((c) => /^:?-{3,}:?$/.test(c));
}

function isTableRowLine(line) {
  const trimmed = line.trim();
  return trimmed.startsWith("|") && trimmed.includes("|", 1);
}

export function renderMarkdownLite(rawText, doc = document) {
  const frag = doc.createDocumentFragment();
  const lines = String(rawText ?? "").replace(/\r\n/g, "\n").split("\n");
  let inCode = false;
  let codeLines = [];
  let listEl = null;
  let listTag = null;
  let quoteEl = null;

  const flushList = () => {
    if (listEl) {
      frag.appendChild(listEl);
      listEl = null;
      listTag = null;
    }
  };

  const flushQuote = () => {
    if (quoteEl) {
      frag.appendChild(quoteEl);
      quoteEl = null;
    }
  };

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];

    if (line.trim().startsWith("```")) {
      flushList();
      flushQuote();
      if (!inCode) {
        inCode = true;
        codeLines = [];
      } else {
        const pre = doc.createElement("pre");
        const code = doc.createElement("code");
        code.textContent = codeLines.join("\n");
        pre.appendChild(code);
        frag.appendChild(pre);
        inCode = false;
        codeLines = [];
      }
      continue;
    }

    if (inCode) {
      codeLines.push(line);
      continue;
    }

    // Markdown table: header row + separator row
    if (
      isTableRowLine(line) &&
      i + 1 < lines.length &&
      isTableRowLine(lines[i + 1]) &&
      isTableSeparator(lines[i + 1])
    ) {
      flushList();
      flushQuote();
      const headers = parseTableRow(line);
      const wrap = doc.createElement("div");
      wrap.className = "md-table-wrap";
      const table = doc.createElement("table");
      const thead = doc.createElement("thead");
      const headTr = doc.createElement("tr");
      for (const h of headers) {
        const th = doc.createElement("th");
        appendInlineNodes(th, h, doc);
        headTr.appendChild(th);
      }
      thead.appendChild(headTr);
      table.appendChild(thead);

      const tbody = doc.createElement("tbody");
      i += 2;
      while (i < lines.length && isTableRowLine(lines[i])) {
        const cells = parseTableRow(lines[i]);
        const tr = doc.createElement("tr");
        for (let cIdx = 0; cIdx < headers.length; cIdx += 1) {
          const td = doc.createElement("td");
          appendInlineNodes(td, cells[cIdx] ?? "", doc);
          tr.appendChild(td);
        }
        tbody.appendChild(tr);
        i += 1;
      }
      i -= 1;
      table.appendChild(tbody);
      wrap.appendChild(table);
      frag.appendChild(wrap);
      continue;
    }

    const headingMatch = /^(#{1,4})\s+(.+)$/.exec(line.trim());
    if (headingMatch) {
      flushList();
      flushQuote();
      const level = Math.min(4, Math.max(2, headingMatch[1].length + 1));
      const h = doc.createElement(`h${level}`);
      appendInlineNodes(h, headingMatch[2], doc);
      frag.appendChild(h);
      continue;
    }

    const quoteMatch = /^\s*>\s?(.*)$/.exec(line);
    if (quoteMatch) {
      flushList();
      if (!quoteEl) {
        quoteEl = doc.createElement("blockquote");
      }
      if (quoteMatch[1].trim()) {
        const qp = doc.createElement("p");
        appendInlineNodes(qp, quoteMatch[1], doc);
        quoteEl.appendChild(qp);
      }
      continue;
    }
    flushQuote();

    const ulMatch = /^\s*[-*]\s+(.+)$/.exec(line);
    if (ulMatch) {
      if (!listEl || listTag !== "ul") {
        flushList();
        listEl = doc.createElement("ul");
        listTag = "ul";
      }
      const li = doc.createElement("li");
      appendInlineNodes(li, ulMatch[1], doc);
      listEl.appendChild(li);
      continue;
    }

    const olMatch = /^\s*\d+\.\s+(.+)$/.exec(line);
    if (olMatch) {
      if (!listEl || listTag !== "ol") {
        flushList();
        listEl = doc.createElement("ol");
        listTag = "ol";
      }
      const li = doc.createElement("li");
      appendInlineNodes(li, olMatch[1], doc);
      listEl.appendChild(li);
      continue;
    }

    flushList();
    if (!line.trim()) continue;
    const p = doc.createElement("p");
    appendInlineNodes(p, line, doc);
    frag.appendChild(p);
  }

  flushList();
  flushQuote();
  if (inCode && codeLines.length > 0) {
    const pre = doc.createElement("pre");
    const code = doc.createElement("code");
    code.textContent = codeLines.join("\n");
    pre.appendChild(code);
    frag.appendChild(pre);
  }
  return frag;
}

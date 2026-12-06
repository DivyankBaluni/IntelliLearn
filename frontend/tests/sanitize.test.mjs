import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { renderMarkdownLite } from "../js/sanitize.js";

function createFakeDoc() {
  const mkNode = (tag) => {
    const node = {
      tagName: tag.toUpperCase(),
      children: [],
      _text: "",
      attrs: {},
      set textContent(v) {
        this._text = String(v);
      },
      get textContent() {
        return this._text + this.children.map((c) => c.textContent).join("");
      },
      appendChild(child) {
        this.children.push(child);
        return child;
      },
    };
    return node;
  };
  return {
    createDocumentFragment: () => mkNode("#fragment"),
    createElement: (tag) => mkNode(tag),
    createTextNode: (text) => ({
      tagName: "#text",
      children: [],
      textContent: String(text),
    }),
  };
}

test("SEC-8: XSS payloads render as inert text nodes", () => {
  const doc = createFakeDoc();
  const xss = '<script>alert(1)</script> <img src=x onerror=alert(2)> [bad](javascript:alert(3))';
  const frag = renderMarkdownLite(xss, doc);

  const collectTags = (n, out = []) => {
    out.push(n.tagName);
    for (const c of n.children) collectTags(c, out);
    return out;
  };

  const tags = collectTags(frag);
  assert.ok(!tags.includes("SCRIPT"));
  assert.ok(!tags.includes("IMG"));
  assert.ok(!tags.includes("A"));
  assert.ok(frag.textContent.includes("<script>alert(1)</script>"));
});

test("renderMarkdownLite renders safe formatting and https links", () => {
  const doc = createFakeDoc();
  const frag = renderMarkdownLite("Hello **world** `code` [Docs](https://example.com)", doc);
  const p = frag.children[0];
  assert.equal(p.tagName, "P");
  const link = p.children.find((c) => c.tagName === "A");
  assert.ok(link);
  assert.equal(link.href, "https://example.com");
  assert.equal(link.rel, "noopener noreferrer");
  assert.equal(link.target, "_blank");
});

test("study-partner.js calls renderMarkdownLite with text as first argument", () => {
  const src = readFileSync(new URL("../js/pages/study-partner.js", import.meta.url), "utf8");
  assert.ok(src.includes("bodyEl.appendChild(renderMarkdownLite(msg.content))"));
  assert.ok(!src.includes("renderMarkdownLite(bodyEl"));
});

test("renderMarkdownLite renders headings, ordered lists, blockquotes, tables, and [S#] citations safely", () => {
  const doc = createFakeDoc();
  const md = [
    "## Comparison",
    "> **Note:** Grounded summary [S1]",
    "",
    "| Aspect | Process | Thread |",
    "| --- | --- | --- |",
    "| Memory | Isolated | Shared <script>alert(1)</script> |",
    "",
    "1. First step [S2]",
    "2. Second step",
  ].join("\n");

  const frag = renderMarkdownLite(md, doc);
  const tags = frag.children.map((c) => c.tagName);
  assert.ok(tags.includes("H3"));
  assert.ok(tags.includes("BLOCKQUOTE"));
  assert.ok(tags.includes("DIV"));
  assert.ok(tags.includes("OL"));
  assert.ok(!frag.textContent.includes("<script>alert(1)</script>") || !JSON.stringify(frag).includes('"SCRIPT"'));

  const collectTags = (n, out = []) => {
    out.push(n.tagName);
    for (const c of n.children || []) collectTags(c, out);
    return out;
  };
  const allTags = collectTags(frag);
  assert.ok(allTags.includes("TABLE"));
  assert.ok(allTags.includes("THEAD"));
  assert.ok(allTags.includes("TBODY"));
  assert.ok(!allTags.includes("SCRIPT"));
});

import test from "node:test";
import assert from "node:assert/strict";

function createStubElement(tag) {
  const listeners = new Map();
  const classes = new Set();
  const node = {
    tagName: tag.toUpperCase(),
    children: [],
    dataset: {},
    style: {},
    attrs: {},
    disabled: false,
    isConnected: true,
    _text: "",
    classList: {
      add: (...cls) => cls.forEach((c) => classes.add(c)),
      remove: (...cls) => cls.forEach((c) => classes.delete(c)),
      contains: (c) => classes.has(c),
    },
    set className(v) {
      classes.clear();
      String(v || "").split(/\s+/).filter(Boolean).forEach((c) => classes.add(c));
    },
    get className() {
      return [...classes].join(" ");
    },
    set textContent(v) {
      this._text = String(v);
      this.children = [];
    },
    get textContent() {
      return this._text + this.children.map((c) => c.textContent).join("");
    },
    setAttribute(k, v) {
      this.attrs[k] = String(v);
    },
    appendChild(child) {
      this.children.push(child);
      return child;
    },
    removeChild(child) {
      this.children = this.children.filter((c) => c !== child);
      return child;
    },
    get firstChild() {
      return this.children[0] || null;
    },
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(fn);
    },
    dispatch(type, evt = {}) {
      const e = { preventDefault() {}, stopPropagation() {}, ...evt };
      for (const fn of listeners.get(type) || []) fn(e);
    },
    querySelector(sel) {
      const cls = sel.startsWith(".") ? sel.slice(1) : sel;
      return this.children.find((c) => c.classList?.contains(cls)) || null;
    },
  };
  return node;
}

globalThis.document = {
  createElement: (tag) => createStubElement(tag),
  createTextNode: (text) => ({ tagName: "#text", children: [], textContent: String(text) }),
};
globalThis.requestAnimationFrame = (cb) => setTimeout(() => cb(performance.now()), 16);
globalThis.cancelAnimationFrame = (id) => clearTimeout(id);

const { attachHoldToConfirm } = await import("../js/ui/hold-confirm.js");

test("ordinary click and early release never invoke onConfirm", async () => {
  let count = 0;
  const btn = createStubElement("button");
  attachHoldToConfirm(btn, {
    label: "Delete",
    durationMs: 120,
    onConfirm: () => {
      count += 1;
    },
  });

  btn.dispatch("click");
  assert.equal(count, 0);

  btn.dispatch("pointerdown", { button: 0, pointerId: 1, pointerType: "mouse", clientX: 10, clientY: 10 });
  await new Promise((r) => setTimeout(r, 40));
  btn.dispatch("pointerup", { pointerId: 1 });
  await new Promise((r) => setTimeout(r, 120));
  assert.equal(count, 0);
});

test("full hold invokes onConfirm exactly once", async () => {
  let count = 0;
  const btn = createStubElement("button");
  attachHoldToConfirm(btn, {
    label: "Sign out",
    durationMs: 80,
    onConfirm: () => {
      count += 1;
    },
  });

  btn.dispatch("pointerdown", { button: 0, pointerId: 2, pointerType: "mouse", clientX: 10, clientY: 10 });
  await new Promise((r) => setTimeout(r, 150));
  assert.equal(count, 1);
});

test("keyboard Enter twice confirms once and Escape disarms", () => {
  let count = 0;
  const btn = createStubElement("button");
  attachHoldToConfirm(btn, {
    label: "Delete",
    durationMs: 2500,
    armedLabel: "Press Enter again to delete",
    onConfirm: () => {
      count += 1;
    },
  });

  btn.dispatch("keydown", { key: "Enter" });
  assert.equal(count, 0);
  assert.equal(btn.querySelector(".hold-confirm-btn__label").textContent, "Press Enter again to delete");

  btn.dispatch("keydown", { key: "Escape" });
  assert.equal(btn.querySelector(".hold-confirm-btn__label").textContent, "Delete");

  btn.dispatch("keydown", { key: "Enter" });
  btn.dispatch("keydown", { key: "Enter" });
  assert.equal(count, 1);
});

import assert from "node:assert/strict";
import test from "node:test";

import { computeTopicBarPct, summarizeAndSelectWeakestTopics } from "../js/pages/analytics.js";
import { getUnsupportedOriginReason } from "../js/config.js";
import { clearToasts, showToast } from "../js/ui/toast.js";

test("summarizeAndSelectWeakestTopics surfaces 5 weakest assessed topics before unassessed", () => {
  const topics = [
    { topic_id: "1", title: "Paging", mastery_score: 0.85, attempts_count: 5, status: "strong" },
    { topic_id: "2", title: "Deadlocks", mastery_score: 0.25, attempts_count: 3, status: "weak" },
    { topic_id: "3", title: "Scheduling", mastery_score: 0.42, attempts_count: 4, status: "weak" },
    { topic_id: "4", title: "Threads", mastery_score: 0.65, attempts_count: 4, status: "developing" },
    { topic_id: "5", title: "Mutexes", mastery_score: 0.55, attempts_count: 2, status: "weak" },
    { topic_id: "6", title: "Virtual Memory", mastery_score: 0.72, attempts_count: 3, status: "developing" },
    { topic_id: "7", title: "File Systems", mastery_score: 0.5, attempts_count: 0, status: "unassessed" },
  ];
  const res = summarizeAndSelectWeakestTopics(topics, 5);
  assert.equal(res.totalCount, 7);
  assert.equal(res.assessedCount, 6);
  assert.equal(res.unassessedCount, 1);
  assert.equal(res.weakCount, 3);
  assert.equal(res.weakestTopics.length, 5);
  assert.deepEqual(
    res.weakestTopics.map((t) => t.title),
    ["Deadlocks", "Scheduling", "Mutexes", "Threads", "Virtual Memory"],
  );
  assert.equal(res.allSorted.length, 7);
  assert.equal(res.allSorted[6].title, "File Systems");
});

test("summarizeAndSelectWeakestTopics handles all-unassessed state honestly", () => {
  const res = summarizeAndSelectWeakestTopics([
    { topic_id: "a", title: "Intro", mastery_score: 0.5, attempts_count: 0, status: "unassessed" },
  ]);
  assert.equal(res.avgMastery, null);
  assert.equal(res.assessedCount, 0);
  assert.equal(res.weakestTopics[0].title, "Intro");
});


test("getUnsupportedOriginReason rejects static port 5500 and file:// while allowing FastAPI origin", () => {
  const prevWindow = globalThis.window;
  try {
    globalThis.window = { location: { protocol: "http:", port: "5500" } };
    assert.match(getUnsupportedOriginReason(), /port 5500/i);
    globalThis.window = { location: { protocol: "file:", port: "" } };
    assert.match(getUnsupportedOriginReason(), /file:\/\//i);
    globalThis.window = { location: { protocol: "http:", port: "8010" } };
    assert.equal(getUnsupportedOriginReason(), null);
  } finally {
    globalThis.window = prevWindow;
  }
});

test("computeTopicBarPct returns 0 for unassessed topics even when prior mastery_score is 0.5", () => {
  assert.equal(computeTopicBarPct({ attempts_count: 0, mastery_score: 0.5 }), 0);
  assert.equal(computeTopicBarPct({ attempts_count: 2, mastery_score: 0.5 }), 50);
  assert.equal(computeTopicBarPct({ attempts_count: 3, mastery_score: 0.84 }), 84);
});

test("showToast enforces max 3 stack and clearToasts removes lingering toasts", () => {
  const prevDocument = globalThis.document;
  const children = [];
  const makeNode = (tag) => {
    const node = {
      tagName: tag.toUpperCase(),
      children,
      attributes: {},
      textContent: "",
      className: "",
      addEventListener() {},
      setAttribute(k, v) {
        this.attributes[k] = String(v);
      },
      appendChild(child) {
        children.push(child);
      },
      remove() {
        const idx = children.indexOf(this);
        if (idx >= 0) children.splice(idx, 1);
      },
      get firstChild() {
        return children[0] || null;
      },
      get firstElementChild() {
        return children[0] || null;
      },
    };
    return node;
  };
  const region = makeNode("div");
  try {
    globalThis.document = {
      getElementById(id) {
        return id === "toast-region" ? region : null;
      },
      createElement(tag) {
        return {
          tagName: tag.toUpperCase(),
          attributes: {},
          className: "",
          textContent: "",
          _kids: [],
          addEventListener() {},
          setAttribute(k, v) {
            this.attributes[k] = String(v);
          },
          appendChild(c) {
            this._kids.push(c);
          },
          remove() {
            const idx = children.indexOf(this);
            if (idx >= 0) children.splice(idx, 1);
          },
        };
      },
      createTextNode(txt) {
        return { textContent: String(txt) };
      },
    };
    for (let i = 0; i < 5; i += 1) {
      showToast(`Error ${i}`, "error");
    }
    assert.equal(children.length, 3);
    clearToasts();
    assert.equal(children.length, 0);
  } finally {
    globalThis.document = prevDocument;
  }
});

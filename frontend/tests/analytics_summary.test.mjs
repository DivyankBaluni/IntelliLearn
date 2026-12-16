import assert from "node:assert/strict";
import test from "node:test";

import { summarizeAndSelectWeakestTopics } from "../js/pages/analytics.js";
import { getUnsupportedOriginReason } from "../js/config.js";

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

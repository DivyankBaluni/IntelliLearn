import assert from "node:assert/strict";
import test from "node:test";

import {
  countDisplayTopics,
  filterDisplayTopics,
  formatTopicCountLabel,
} from "../js/shell.js";

test("countDisplayTopics excludes empty default General topic on new courses", () => {
  const topics = [
    { id: "gen-1", title: "General", is_default: true, has_ready_content: false, children: [] },
  ];
  assert.deepEqual(filterDisplayTopics(topics), []);
  assert.equal(countDisplayTopics(topics), 0);
  assert.equal(formatTopicCountLabel(0), "0 topics");
});

test("countDisplayTopics counts manual and nested topics accurately while hiding empty General", () => {
  const topics = [
    { id: "gen-1", title: "General", is_default: true, has_ready_content: false, children: [] },
    {
      id: "t-1",
      title: "Processes",
      is_default: false,
      children: [{ id: "t-2", title: "Threads", is_default: false, children: [] }],
    },
  ];
  assert.equal(countDisplayTopics(topics), 2);
  assert.equal(formatTopicCountLabel(1), "1 topic");
  assert.equal(formatTopicCountLabel(2), "2 topics");
});

test("countDisplayTopics includes General when it has ready content", () => {
  const topics = [
    { id: "gen-1", title: "General", is_default: true, has_ready_content: true, children: [] },
  ];
  assert.equal(countDisplayTopics(topics), 1);
});

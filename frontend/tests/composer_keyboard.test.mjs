import assert from "node:assert/strict";
import test from "node:test";

import { handleComposerKeydown, isTouchPrimaryDevice } from "../js/pages/study-partner.js";

function makeKeyEvent(overrides = {}) {
  let defaultPrevented = false;
  return {
    key: "Enter",
    shiftKey: false,
    isComposing: false,
    keyCode: 13,
    preventDefault() {
      defaultPrevented = true;
    },
    get defaultPrevented() {
      return defaultPrevented;
    },
    ...overrides,
  };
}

test("isTouchPrimaryDevice detects coarse pointer capability", () => {
  assert.equal(isTouchPrimaryDevice({ matchMedia: () => ({ matches: true }) }), true);
  assert.equal(isTouchPrimaryDevice({ matchMedia: () => ({ matches: false }) }), false);
  assert.equal(isTouchPrimaryDevice(null), false);
});

test("1. Desktop Enter submits non-empty question and prevents newline", () => {
  let submitted = 0;
  const evt = makeKeyEvent({ key: "Enter", shiftKey: false });
  const ok = handleComposerKeydown(evt, {
    textarea: { value: "Explain deadlock" },
    form: { requestSubmit: () => { submitted += 1; } },
    isTouchDevice: () => false,
    isSubmitting: () => false,
  });
  assert.equal(ok, true);
  assert.equal(evt.defaultPrevented, true);
  assert.equal(submitted, 1);
});

test("2. Desktop Shift+Enter inserts newline without submitting", () => {
  let submitted = 0;
  const evt = makeKeyEvent({ key: "Enter", shiftKey: true });
  const ok = handleComposerKeydown(evt, {
    textarea: { value: "Line 1" },
    form: { requestSubmit: () => { submitted += 1; } },
    isTouchDevice: () => false,
    isSubmitting: () => false,
  });
  assert.equal(ok, false);
  assert.equal(evt.defaultPrevented, false);
  assert.equal(submitted, 0);
});

test("3. Mobile/coarse-pointer Enter does not submit", () => {
  let submitted = 0;
  const evt = makeKeyEvent({ key: "Enter", shiftKey: false });
  const ok = handleComposerKeydown(evt, {
    textarea: { value: "Explain deadlock" },
    form: { requestSubmit: () => { submitted += 1; } },
    isTouchDevice: () => true,
    isSubmitting: () => false,
  });
  assert.equal(ok, false);
  assert.equal(evt.defaultPrevented, false);
  assert.equal(submitted, 0);
});

test("4 & 5. Empty or whitespace-only input does not submit; Ask button remains usable", () => {
  let submitted = 0;
  const evt = makeKeyEvent({ key: "Enter" });
  const ok = handleComposerKeydown(evt, {
    textarea: { value: "   \n  " },
    form: { requestSubmit: () => { submitted += 1; } },
    isTouchDevice: () => false,
    isSubmitting: () => false,
  });
  assert.equal(ok, false);
  assert.equal(evt.defaultPrevented, true);
  assert.equal(submitted, 0);
});

test("6. IME composition does not trigger submission", () => {
  let submitted = 0;
  const evt1 = makeKeyEvent({ key: "Enter", isComposing: true });
  const evt2 = makeKeyEvent({ key: "Enter", keyCode: 229 });
  const form = { requestSubmit: () => { submitted += 1; } };
  assert.equal(
    handleComposerKeydown(evt1, {
      textarea: { value: "hello" },
      form,
      isTouchDevice: () => false,
      isSubmitting: () => false,
    }),
    false,
  );
  assert.equal(
    handleComposerKeydown(evt2, {
      textarea: { value: "hello" },
      form,
      isTouchDevice: () => false,
      isSubmitting: () => false,
    }),
    false,
  );
  assert.equal(submitted, 0);
});

test("7. Repeated Enter presses while submitting do not duplicate requests", () => {
  let submitted = 0;
  const evt = makeKeyEvent({ key: "Enter" });
  const ok = handleComposerKeydown(evt, {
    textarea: { value: "Explain deadlock" },
    form: { requestSubmit: () => { submitted += 1; } },
    isTouchDevice: () => false,
    isSubmitting: () => true,
  });
  assert.equal(ok, false);
  assert.equal(evt.defaultPrevented, true);
  assert.equal(submitted, 0);
});

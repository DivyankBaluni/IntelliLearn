import { clearEl, el } from "../sanitize.js";

const DEFAULT_DURATION_MS = 2500;
const KEYBOARD_ARM_TIMEOUT_MS = 4000;
const MOVE_CANCEL_PX = 12;

/**
 * Attach a press-and-hold confirmation interaction (~2.5s) to a destructive or
 * high-impact button, with an explicit keyboard double-Enter/Space alternative.
 *
 * Ordinary clicks never trigger `onConfirm`. Touch scrolling cancels the hold cleanly.
 */
export function attachHoldToConfirm(
  button,
  {
    label,
    durationMs = DEFAULT_DURATION_MS,
    holdingPrefix = "Hold",
    armedLabel = "Press Enter again to confirm",
    busyLabel = "Working…",
    onConfirm,
  } = {},
) {
  const idleLabel = label || button.textContent || "Confirm";
  clearEl(button);
  button.classList.add("hold-confirm-btn");
  button.dataset.holdConfirm = "true";
  button.setAttribute("aria-description", `Hold for ${(durationMs / 1000).toFixed(1)} seconds, or press Enter twice to confirm.`);

  const fillEl = el("span", { className: "hold-confirm-btn__fill", "aria-hidden": "true" });
  const labelEl = el("span", { className: "hold-confirm-btn__label" }, idleLabel);
  button.appendChild(fillEl);
  button.appendChild(labelEl);

  let holdActive = false;
  let rafId = null;
  let startTime = 0;
  let startX = 0;
  let startY = 0;
  let activePointerId = null;
  let keyboardArmed = false;
  let armTimer = null;
  let hintTimer = null;
  let inFlight = false;

  const resetVisual = (nextText = idleLabel) => {
    button.classList.remove("is-holding", "is-armed");
    fillEl.style.transform = "scaleX(0)";
    labelEl.textContent = nextText;
  };

  const cancelHold = ({ showTapHint = false } = {}) => {
    if (rafId !== null) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    holdActive = false;
    activePointerId = null;
    if (!inFlight && !keyboardArmed) {
      if (showTapHint) {
        resetVisual(`Hold ${(durationMs / 1000).toFixed(1)}s`);
        clearTimeout(hintTimer);
        hintTimer = setTimeout(() => {
          if (!holdActive && !keyboardArmed && !inFlight) {
            labelEl.textContent = idleLabel;
          }
        }, 1200);
      } else {
        resetVisual(idleLabel);
      }
    }
  };

  const disarmKeyboard = () => {
    if (armTimer !== null) {
      clearTimeout(armTimer);
      armTimer = null;
    }
    keyboardArmed = false;
    if (!holdActive && !inFlight) {
      resetVisual(idleLabel);
    }
  };

  const executeConfirm = async () => {
    if (inFlight) return;
    inFlight = true;
    cancelHold();
    disarmKeyboard();
    clearTimeout(hintTimer);
    button.disabled = true;
    labelEl.textContent = busyLabel;
    fillEl.style.transform = "scaleX(1)";
    try {
      if (typeof onConfirm === "function") {
        await onConfirm();
      }
    } finally {
      inFlight = false;
      if (button.isConnected) {
        button.disabled = false;
        resetVisual(idleLabel);
      }
    }
  };

  const stepHold = (now) => {
    if (!holdActive || inFlight) return;
    const elapsed = now - startTime;
    const ratio = Math.min(1, Math.max(0, elapsed / durationMs));
    fillEl.style.transform = `scaleX(${ratio.toFixed(4)})`;
    const remainingSec = Math.max(0, (durationMs - elapsed) / 1000);
    labelEl.textContent = `${holdingPrefix}… ${remainingSec.toFixed(1)}s`;
    if (ratio >= 1) {
      holdActive = false;
      rafId = null;
      executeConfirm();
      return;
    }
    rafId = requestAnimationFrame(stepHold);
  };

  button.addEventListener("pointerdown", (evt) => {
    if (button.disabled || inFlight) return;
    if (evt.pointerType === "mouse" && evt.button !== 0) return;
    disarmKeyboard();
    clearTimeout(hintTimer);
    holdActive = true;
    activePointerId = evt.pointerId;
    startX = evt.clientX;
    startY = evt.clientY;
    startTime = performance.now();
    button.classList.add("is-holding");
    rafId = requestAnimationFrame(stepHold);
  });

  button.addEventListener("pointermove", (evt) => {
    if (!holdActive || evt.pointerId !== activePointerId) return;
    if (Math.hypot(evt.clientX - startX, evt.clientY - startY) > MOVE_CANCEL_PX) {
      cancelHold();
    }
  });

  const onPointerEnd = (evt) => {
    if (!holdActive) return;
    if (activePointerId !== null && evt.pointerId !== undefined && evt.pointerId !== activePointerId) {
      return;
    }
    const elapsed = performance.now() - startTime;
    cancelHold({ showTapHint: elapsed < 350 });
  };

  button.addEventListener("pointerup", onPointerEnd);
  button.addEventListener("pointercancel", () => cancelHold());
  button.addEventListener("pointerleave", () => {
    if (holdActive) cancelHold();
  });

  // Prevent accidental ordinary click activation
  button.addEventListener("click", (evt) => {
    evt.preventDefault();
    evt.stopPropagation();
  });

  // Explicit keyboard confirmation: press Enter/Space to arm, press again to confirm; Escape cancels
  button.addEventListener("keydown", (evt) => {
    if (button.disabled || inFlight) return;
    if (evt.key === "Escape" && keyboardArmed) {
      evt.preventDefault();
      evt.stopPropagation();
      disarmKeyboard();
      return;
    }
    if (evt.key === "Enter" || evt.key === " ") {
      evt.preventDefault();
      evt.stopPropagation();
      if (!keyboardArmed) {
        keyboardArmed = true;
        button.classList.add("is-armed");
        fillEl.style.transform = "scaleX(0.35)";
        labelEl.textContent = armedLabel;
        armTimer = setTimeout(disarmKeyboard, KEYBOARD_ARM_TIMEOUT_MS);
      } else {
        executeConfirm();
      }
    }
  });

  button.addEventListener("blur", () => {
    cancelHold();
    disarmKeyboard();
  });

  return button;
}

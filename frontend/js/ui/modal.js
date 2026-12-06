import { clearEl, el } from "../sanitize.js";

let activeKeyHandler = null;
let lastFocusedEl = null;

export function closeModal() {
  const root = document.getElementById("modal-root");
  if (!root) return;
  clearEl(root);
  root.hidden = true;
  if (activeKeyHandler) {
    document.removeEventListener("keydown", activeKeyHandler);
    activeKeyHandler = null;
  }
  if (lastFocusedEl && typeof lastFocusedEl.focus === "function") {
    lastFocusedEl.focus();
    lastFocusedEl = null;
  }
}

export function openModal({ title, content, wide = false }) {
  const root = document.getElementById("modal-root");
  if (!root) return;
  lastFocusedEl = document.activeElement;
  clearEl(root);

  const closeBtn = el(
    "button",
    {
      type: "button",
      className: "btn btn--sm",
      "aria-label": "Close modal",
      onClick: closeModal,
    },
    "Close",
  );

  const dialog = el(
    "div",
    {
      className: `modal${wide ? " modal--wide" : ""}`,
      role: "dialog",
      "aria-modal": "true",
      "aria-label": title,
    },
    el("div", { className: "modal__header" }, el("h2", { className: "modal__title" }, title), closeBtn),
    content,
  );

  root.onclick = (evt) => {
    if (evt.target === root) closeModal();
  };

  root.appendChild(dialog);
  root.hidden = false;

  activeKeyHandler = (evt) => {
    if (evt.key === "Escape") closeModal();
  };
  document.addEventListener("keydown", activeKeyHandler);
}

import { el } from "../sanitize.js";

export function clearToasts() {
  const region = document.getElementById("toast-region");
  if (!region) return;
  while (region.firstChild) {
    region.firstChild.remove();
  }
}

export function showToast(message, type = "info", requestId = null) {
  const region = document.getElementById("toast-region");
  if (!region) return;

  // DESIGN.md §8: cap toast stack at max 3 visible notifications
  while (region.children.length >= 3) {
    region.firstElementChild?.remove();
  }

  const text = requestId ? `${message} (ref: ${requestId.slice(0, 8)})` : message;
  const dismissBtn = el(
    "button",
    {
      type: "button",
      className: "btn btn--sm",
      "aria-label": "Dismiss notification",
      onClick: () => toast.remove(),
    },
    "×",
  );

  const toast = el(
    "div",
    { className: `toast toast--${type}`, role: type === "error" ? "alert" : "status" },
    el("span", {}, text),
    dismissBtn,
  );
  region.appendChild(toast);

  // DESIGN_v2.0 §10: error toasts persist until dismissed; success/info auto-dismiss after 5s
  if (type !== "error") {
    setTimeout(() => toast.remove(), 5000);
  }
}

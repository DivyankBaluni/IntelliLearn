import { el } from "../sanitize.js";

export function createField({ id, label, control }) {
  return el(
    "div",
    { className: "form-field" },
    el("label", { for: id }, label),
    control,
  );
}

export function setSubmitting(button, busy, busyLabel = "Saving…") {
  if (!button.dataset.idleLabel) {
    button.dataset.idleLabel = button.textContent || "Submit";
  }
  button.disabled = busy;
  button.textContent = busy ? busyLabel : button.dataset.idleLabel;
}

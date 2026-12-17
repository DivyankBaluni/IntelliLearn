import { api } from "../api.js";
import { clearEl, el } from "../sanitize.js";
import { setSubmitting } from "./form.js";
import { attachHoldToConfirm } from "./hold-confirm.js";
import { closeModal, openModal } from "./modal.js";
import { showToast } from "./toast.js";

/**
 * Open the per-user Groq API key (BYOK) Setup modal.
 * Never persists key material in browser storage, URLs, or form defaults.
 */
export async function openSetupModal() {
  const statusBox = el("div", { className: "card card--info setup-status-box" }, "Checking Groq key status…");
  const feedbackBox = el("div", { className: "setup-feedback", role: "status", hidden: true });

  const keyInput = el("input", {
    id: "setup-groq-key",
    name: "groq_api_key",
    type: "password",
    className: "input",
    autocomplete: "off",
    spellcheck: "false",
    placeholder: "gsk_...",
    maxLength: 512,
  });

  let revealed = false;
  const toggleBtn = el(
    "button",
    {
      type: "button",
      className: "btn btn--sm",
      "aria-pressed": "false",
      onClick: () => {
        revealed = !revealed;
        keyInput.type = revealed ? "text" : "password";
        toggleBtn.textContent = revealed ? "Hide" : "Show";
        toggleBtn.setAttribute("aria-pressed", revealed ? "true" : "false");
      },
    },
    "Show",
  );

  const testBtn = el("button", { type: "button", className: "btn btn--sm" }, "Test connection");
  const saveBtn = el("button", { type: "submit", className: "btn btn--primary btn--sm" }, "Save key");
  const removeBtn = el(
    "button",
    { type: "button", className: "btn btn--danger btn--sm", hidden: true },
    "Remove key",
  );

  const setFeedback = (message, ok) => {
    feedbackBox.textContent = message;
    feedbackBox.className = ok ? "auth-success setup-feedback" : "auth-error setup-feedback";
    feedbackBox.setAttribute("role", ok ? "status" : "alert");
    feedbackBox.hidden = false;
  };

  const renderStatus = (status) => {
    clearEl(statusBox);
    if (status?.configured) {
      statusBox.className = "card card--info setup-status-box";
      statusBox.appendChild(
        el(
          "div",
          { className: "setup-status-box__row" },
          el("span", { className: "badge badge--success" }, "Configured"),
          el("strong", {}, `Groq (${status.key_hint || "••••"})`),
        ),
      );
      statusBox.appendChild(
        el(
          "p",
          { className: "sp-source-item__meta" },
          "Your encrypted Groq API key is active for Study Partner, quiz generation, and topic classification. Enter a new key below to replace it.",
        ),
      );
      saveBtn.textContent = "Replace key";
      saveBtn.dataset.idleLabel = "Replace key";
      removeBtn.hidden = false;
    } else {
      statusBox.className = "card card--warn setup-status-box";
      statusBox.appendChild(
        el(
          "div",
          { className: "setup-status-box__row" },
          el("span", { className: "badge badge--warn" }, "Not configured"),
          el("strong", {}, "Groq API key required for AI features"),
        ),
      );
      statusBox.appendChild(
        el(
          "p",
          { className: "sp-source-item__meta" },
          "Add your personal Groq API key below. Your key is encrypted on the server and never shared with other accounts.",
        ),
      );
      saveBtn.textContent = "Save key";
      saveBtn.dataset.idleLabel = "Save key";
      removeBtn.hidden = true;
    }
  };

  const loadStatus = async () => {
    try {
      const status = await api.getLlmKeyStatus();
      renderStatus(status);
    } catch (err) {
      clearEl(statusBox);
      statusBox.appendChild(el("p", { className: "sp-source-item__meta" }, err.message || "Unable to load key status."));
    }
  };

  testBtn.addEventListener("click", async () => {
    feedbackBox.hidden = true;
    setSubmitting(testBtn, true, "Testing…");
    try {
      const raw = keyInput.value.trim();
      const res = await api.testLlmKey(raw || null);
      setFeedback(res.message, Boolean(res.valid));
    } catch (err) {
      setFeedback(err.message || "Connection test failed.", false);
    } finally {
      setSubmitting(testBtn, false);
    }
  });

  attachHoldToConfirm(removeBtn, {
    label: "Remove key",
    durationMs: 2500,
    holdingPrefix: "Removing",
    armedLabel: "Press Enter again to remove",
    busyLabel: "Removing…",
    onConfirm: async () => {
      feedbackBox.hidden = true;
      try {
        await api.deleteLlmKey();
        keyInput.value = "";
        setFeedback("Groq API key removed. AI features will require a new key.", true);
        showToast("Groq API key removed.", "success");
        await loadStatus();
      } catch (err) {
        setFeedback(err.message || "Failed to remove key.", false);
      }
    },
  });

  const form = el(
    "form",
    {
      className: "stack-md",
      onSubmit: async (evt) => {
        evt.preventDefault();
        feedbackBox.hidden = true;
        const raw = keyInput.value.trim();
        if (!raw) {
          setFeedback("Enter a Groq API key before saving.", false);
          return;
        }
        setSubmitting(saveBtn, true, "Saving…");
        try {
          const status = await api.saveLlmKey(raw);
          keyInput.value = "";
          if (revealed) {
            revealed = false;
            keyInput.type = "password";
            toggleBtn.textContent = "Show";
            toggleBtn.setAttribute("aria-pressed", "false");
          }
          renderStatus(status);
          setFeedback("Groq API key encrypted and saved to your account.", true);
          showToast("Groq API key saved.", "success");
        } catch (err) {
          setFeedback(err.message || "Unable to save Groq API key.", false);
        } finally {
          setSubmitting(saveBtn, false);
        }
      },
    },
    statusBox,
    feedbackBox,
    el(
      "div",
      { className: "form-field" },
      el("label", { className: "field-label", for: "setup-groq-key" }, "Groq API key"),
      el("div", { className: "setup-key-row" }, keyInput, toggleBtn),
    ),
    el(
      "div",
      { className: "modal__actions" },
      removeBtn,
      testBtn,
      el("button", { type: "button", className: "btn btn--sm", onClick: closeModal }, "Close"),
      saveBtn,
    ),
  );

  openModal({ title: "AI Setup (Groq BYOK)", content: form });
  await loadStatus();
  keyInput.focus();
}

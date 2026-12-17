import { api } from "../api.js";
import { icon } from "../icons.js";
import { clearEl, el, renderMarkdownLite } from "../sanitize.js";
import { announcePage, filterDisplayTopics, renderShell } from "../shell.js";
import { createField, setSubmitting } from "../ui/form.js";
import { attachHoldToConfirm } from "../ui/hold-confirm.js";
import { closeModal, openModal } from "../ui/modal.js";
import { showToast } from "../ui/toast.js";

const COMPOSER_MIN_PX = 44;
const COMPOSER_MAX_PX = 180;
const SP_HANDOFF_KEY = "intellilearn.sp_handoff";

function consumeStudyPartnerHandoff(courseId) {
  try {
    const raw = sessionStorage.getItem(SP_HANDOFF_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed && parsed.courseId === courseId) {
      sessionStorage.removeItem(SP_HANDOFF_KEY);
      return parsed;
    }
  } catch {
    /* ignore */
  }
  return null;
}

export function syncComposerHeight(textarea) {
  if (!textarea) return;
  textarea.style.height = `${COMPOSER_MIN_PX}px`;
  const next = Math.min(COMPOSER_MAX_PX, Math.max(COMPOSER_MIN_PX, textarea.scrollHeight));
  textarea.style.height = `${next}px`;
  textarea.style.overflowY = textarea.scrollHeight > COMPOSER_MAX_PX ? "auto" : "hidden";
}

export function isTouchPrimaryDevice(win = typeof window !== "undefined" ? window : null) {
  return Boolean(win?.matchMedia?.("(pointer: coarse)")?.matches);
}

export function handleComposerKeydown(
  evt,
  { textarea, form, isTouchDevice = isTouchPrimaryDevice, isSubmitting = () => false },
) {
  if (isTouchDevice()) return false;
  if (evt.isComposing || evt.keyCode === 229) return false;
  if (evt.key !== "Enter" || evt.shiftKey) return false;

  evt.preventDefault();
  if (isSubmitting() || !String(textarea.value || "").trim()) {
    return false;
  }
  if (typeof form.requestSubmit === "function") {
    form.requestSubmit();
  } else if (typeof form.submit === "function") {
    form.submit();
  }
  return true;
}

function openRenameModal(conv, onRenamed) {
  const titleInput = el("input", {
    id: "conv-rename",
    className: "input",
    required: true,
    maxLength: 200,
    value: conv.title || "",
  });
  const saveBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Save");

  const form = el(
    "form",
    {
      onSubmit: async (evt) => {
        evt.preventDefault();
        setSubmitting(saveBtn, true, "Saving…");
        try {
          await api.updateConversation(conv.id, { title: titleInput.value });
          closeModal();
          showToast("Conversation renamed.", "success");
          await onRenamed();
        } catch (err) {
          showToast(err.message, "error", err.requestId);
        } finally {
          setSubmitting(saveBtn, false);
        }
      },
    },
    createField({ id: "conv-rename", label: "Conversation title", control: titleInput }),
    el(
      "div",
      { className: "modal__actions" },
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      saveBtn,
    ),
  );

  openModal({ title: "Rename conversation", content: form });
  titleInput.focus();
}

function openDeleteConversationModal(conv, onDeleted) {
  const delBtn = el("button", { type: "button", className: "btn btn--danger" }, "Delete");
  attachHoldToConfirm(delBtn, {
    label: "Delete",
    durationMs: 2500,
    holdingPrefix: "Deleting",
    armedLabel: "Press Enter again to delete",
    busyLabel: "Deleting…",
    onConfirm: async () => {
      try {
        await api.deleteConversation(conv.id);
        closeModal();
        showToast("Conversation deleted.", "success");
        await onDeleted();
      } catch (err) {
        showToast(err.message, "error", err.requestId);
      }
    },
  });

  openModal({
    title: "Delete conversation",
    content: el(
      "div",
      {},
      el("p", {}, `Delete "${conv.title || "Untitled conversation"}" and all its messages?`),
      el(
        "div",
        { className: "modal__actions" },
        el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
        delBtn,
      ),
    ),
  });
}

function renderSourceItem(src) {
  const pages =
    src.page_start === src.page_end
      ? `p. ${src.page_start}`
      : `pp. ${src.page_start}–${src.page_end}`;
  const scorePct = `${Math.round(src.score * 100)}%`;

  return el(
    "details",
    { className: `sp-source-item${src.cited ? " is-cited" : ""}` },
    el(
      "summary",
      { className: "sp-source-item__summary" },
      el("span", { className: "badge" }, src.label),
      el("strong", { className: "sp-source-item__title" }, src.material_title),
      el("span", { className: "sp-source-item__meta" }, `${pages} · ${scorePct}`),
      el(
        "span",
        { className: src.cited ? "badge badge--success" : "badge" },
        src.cited ? "Cited" : "Retrieved",
      ),
    ),
    el("p", { className: "sp-source-item__snippet" }, src.snippet),
  );
}

function renderSourceCards(sources) {
  if (!sources || sources.length === 0) return null;
  const cited = sources.filter((s) => s.cited);
  const uncited = sources.filter((s) => !s.cited);

  const panel = el("div", { className: "sp-sources-panel" });

  if (cited.length > 0) {
    const citedGroup = el(
      "div",
      { className: "sp-sources-group" },
      el("div", { className: "sp-sources-group__label" }, `Cited sources (${cited.length})`),
      ...cited.map(renderSourceItem),
    );
    panel.appendChild(citedGroup);
  }

  if (uncited.length > 0) {
    const uncitedList = el("div", { className: "sp-sources-group" }, ...uncited.map(renderSourceItem));
    if (cited.length > 0) {
      panel.appendChild(
        el(
          "details",
          { className: "sp-sources-other" },
          el(
            "summary",
            { className: "sp-sources-group__label sp-sources-other__toggle" },
            `Other retrieved passages (${uncited.length}, not cited)`,
          ),
          uncitedList,
        ),
      );
    } else {
      panel.appendChild(
        el(
          "div",
          { className: "sp-sources-group" },
          el(
            "div",
            { className: "sp-sources-group__label" },
            `Retrieved passages (${uncited.length}, not cited)`,
          ),
          ...uncited.map(renderSourceItem),
        ),
      );
    }
  }

  return panel;
}

function renderMessageBubble(msg) {
  const isUser = msg.role === "user";
  const headerBadges = [el("span", { className: "badge" }, isUser ? "You" : "Study Partner")];

  if (isUser && msg.status === "failed") {
    headerBadges.push(el("span", { className: "badge badge--danger" }, "Failed"));
  }
  if (!isUser) {
    if (msg.grounded === true) {
      headerBadges.push(el("span", { className: "badge badge--success" }, "Grounded"));
    } else if (msg.sources && msg.sources.length === 0) {
      headerBadges.push(el("span", { className: "badge badge--warn" }, "Not covered / Ungrounded"));
    } else {
      headerBadges.push(el("span", { className: "badge badge--warn" }, "Ungrounded"));
    }
  }

  const bodyEl = el("div", { className: "sp-msg__body" });
  if (isUser) {
    bodyEl.appendChild(el("p", {}, msg.content));
  } else {
    bodyEl.appendChild(renderMarkdownLite(msg.content));
  }

  return el(
    "article",
    { className: `sp-msg ${isUser ? "sp-msg--user" : "sp-msg--assistant"}` },
    el("div", { className: "sp-msg__meta" }, ...headerBadges),
    bodyEl,
    !isUser ? renderSourceCards(msg.sources) : null,
  );
}

export async function renderStudyPartnerPage(root, courseId, initialConvId = null) {
  clearEl(root);
  root.appendChild(el("div", { className: "loading-state" }, "Loading Study Partner…"));

  let activeConvId = initialConvId;

  const loadAndRender = async () => {
    try {
      const [course, topicsRes, matsPage, convsPage] = await Promise.all([
        api.getCourse(courseId),
        api.listTopics(courseId, false),
        api.listMaterials(courseId),
        api.listConversations(courseId),
      ]);

      renderShell({
        courseId,
        courseTitle: course.title,
        section: "study-partner",
        sectionLabel: "Study Partner",
      });
      announcePage("Study Partner", course.title);

      const readyMaterials = matsPage.items.filter((m) => m.status === "ready");
      if (
        (!activeConvId || !convsPage.items.some((c) => c.id === activeConvId)) &&
        convsPage.items.length > 0
      ) {
        activeConvId = convsPage.items[0].id;
      }

      const activeDetail = activeConvId ? await api.getConversation(activeConvId) : null;

      clearEl(root);

      root.appendChild(
        el(
          "div",
          { className: "page-header" },
          el(
            "div",
            {},
            el("h1", { className: "page-title" }, "Study Partner"),
            el(
              "p",
              { className: "page-subtitle" },
              `Ask questions grounded in ${course.title} materials.`,
            ),
          ),
          el(
            "div",
            { className: "page-actions" },
            el(
              "button",
              {
                type: "button",
                className: "btn btn--sm sp-mobile-convs-btn",
                onClick: () =>
                  openModal({
                    title: "Conversations",
                    content: buildConvList(),
                  }),
              },
              `Conversations (${convsPage.items.length})`,
            ),
            el(
              "button",
              {
                type: "button",
                className: "btn btn--primary btn--sm",
                onClick: async () => {
                  try {
                    const created = await api.createConversation(courseId, {});
                    activeConvId = created.id;
                    await loadAndRender();
                  } catch (err) {
                    showToast(err.message, "error", err.requestId);
                  }
                },
              },
              "New conversation",
            ),
          ),
        ),
      );

      if (readyMaterials.length === 0) {
        root.appendChild(
          el(
            "div",
            { className: "empty-state" },
            el(
              "p",
              {},
              "No ready materials in this subject yet. Upload a PDF and wait for processing to finish.",
            ),
            el(
              "a",
              { href: `#/courses/${courseId}/materials`, className: "btn btn--primary btn--sm" },
              "Go to Materials",
            ),
          ),
        );
        return;
      }

      const buildConvList = () => {
        const list = el("div", { className: "sp-conv-list" });
        if (convsPage.items.length === 0) {
          list.appendChild(
            el("div", { className: "empty-state" }, "No conversations yet. Start one above."),
          );
          return list;
        }
        for (const conv of convsPage.items) {
          const isCurrent = conv.id === activeConvId;
          const title = conv.title || "Untitled conversation";
          list.appendChild(
            el(
              "div",
              { className: `sp-conv-item${isCurrent ? " is-active" : ""}` },
              el(
                "button",
                {
                  type: "button",
                  className: "sp-conv-item__select",
                  title,
                  "aria-current": isCurrent ? "true" : null,
                  onClick: async () => {
                    activeConvId = conv.id;
                    closeModal();
                    await loadAndRender();
                  },
                },
                title,
              ),
              el(
                "div",
                { className: "sp-conv-item__actions" },
                el(
                  "button",
                  {
                    type: "button",
                    className: "icon-btn sp-conv-action-btn",
                    title: "Rename conversation",
                    "aria-label": `Rename ${title}`,
                    onClick: () => openRenameModal(conv, loadAndRender),
                  },
                  icon("edit", 14),
                ),
                el(
                  "button",
                  {
                    type: "button",
                    className: "icon-btn sp-conv-action-btn",
                    title: "Delete conversation",
                    "aria-label": `Delete ${title}`,
                    onClick: () =>
                      openDeleteConversationModal(conv, async () => {
                        if (activeConvId === conv.id) activeConvId = null;
                        closeModal();
                        await loadAndRender();
                      }),
                  },
                  icon("trash", 14),
                ),
              ),
            ),
          );
        }
        return list;
      };

      const convList = buildConvList();

      const messagesBox = el("div", { className: "sp-messages" });
      if (!activeDetail) {
        messagesBox.appendChild(
          el(
            "div",
            { className: "empty-state" },
            "Create or select a conversation to ask a question.",
          ),
        );
      } else if (activeDetail.messages.items.length === 0) {
        messagesBox.appendChild(
          el(
            "div",
            { className: "empty-state" },
            "Ask a question about your uploaded materials to get a page-cited answer.",
          ),
        );
      } else {
        for (const msg of activeDetail.messages.items) {
          messagesBox.appendChild(renderMessageBubble(msg));
        }
      }

      const handoff = consumeStudyPartnerHandoff(courseId);

      const modeSelect = el(
        "select",
        { id: "sp-mode", name: "mode", className: "select sp-composer__select", "aria-label": "Mode" },
        el("option", { value: "qa", selected: !handoff }, "Grounded Q&A"),
        el("option", { value: "explain", selected: Boolean(handoff) }, "Explain simply"),
      );
      const visibleTopics = filterDisplayTopics(
        topicsRes.items,
        handoff?.topicId ? new Set([handoff.topicId]) : new Set(),
      );
      const topicSelect = el(
        "select",
        { id: "sp-topic", name: "topic_id", className: "select sp-composer__select", "aria-label": "Topic scope" },
        el("option", { value: "" }, "All topics"),
        ...visibleTopics.map((t) =>
          el("option", { value: t.id, selected: handoff?.topicId === t.id }, t.title),
        ),
      );
      const materialSelect = el(
        "select",
        { id: "sp-material", name: "material_id", className: "select sp-composer__select", "aria-label": "Material scope" },
        el("option", { value: "" }, "All ready materials"),
        ...readyMaterials.map((m) => el("option", { value: m.id }, m.title)),
      );
      const generalCheck = el("input", {
        id: "sp-general",
        type: "checkbox",
      });
      const questionInput = el("textarea", {
        id: "sp-question",
        className: "textarea sp-composer__textarea",
        rows: 1,
        maxLength: 4000,
        required: true,
        "aria-label": "Question",
        placeholder: "Ask a question from your course materials…",
      });
      if (handoff?.questionText) {
        questionInput.value = handoff.questionText;
      }
      const askBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Ask");
      let isSubmitting = false;

      questionInput.addEventListener("input", () => syncComposerHeight(questionInput));

      const composer = el(
        "form",
        {
          className: "sp-composer",
          onSubmit: async (evt) => {
            evt.preventDefault();
            if (isSubmitting) return;
            const text = questionInput.value.trim();
            if (!text) return;

            isSubmitting = true;
            setSubmitting(askBtn, true, "Thinking…");
            try {
              if (!activeConvId) {
                const created = await api.createConversation(courseId, {});
                activeConvId = created.id;
              }
              await api.postMessage(activeConvId, {
                content: text,
                mode: modeSelect.value,
                topic_id: topicSelect.value || null,
                material_ids: materialSelect.value ? [materialSelect.value] : [],
                allow_general_knowledge: generalCheck.checked,
              });
              questionInput.value = "";
              syncComposerHeight(questionInput);
              await loadAndRender();
            } catch (err) {
              showToast(err.message, "error", err.requestId);
              await loadAndRender();
            } finally {
              isSubmitting = false;
              setSubmitting(askBtn, false);
            }
          },
        },
        el(
          "div",
          { className: "sp-composer__controls" },
          modeSelect,
          topicSelect,
          materialSelect,
        ),
        el(
          "div",
          { className: "sp-composer__input-row" },
          questionInput,
          askBtn,
        ),
        el(
          "div",
          { className: "sp-composer__footer" },
          el(
            "label",
            { className: "sp-checkbox" },
            generalCheck,
            " Allow general knowledge if not covered (marked ungrounded)",
          ),
          el(
            "span",
            { className: "sp-source-item__meta" },
            isTouchPrimaryDevice()
              ? "Tap Ask to send."
              : "Enter to send · Shift+Enter for new line",
          ),
        ),
      );

      questionInput.addEventListener("keydown", (evt) =>
        handleComposerKeydown(evt, {
          textarea: questionInput,
          form: composer,
          isTouchDevice: () => isTouchPrimaryDevice(),
          isSubmitting: () => isSubmitting,
        }),
      );

      root.appendChild(
        el(
          "div",
          { className: "sp-layout" },
          el("aside", { className: "sp-sidebar" }, el("h2", { className: "sp-sidebar__title" }, "Conversations"), convList),
          el("section", { className: "sp-chat" }, messagesBox, composer),
        ),
      );
      messagesBox.scrollTop = messagesBox.scrollHeight;
      syncComposerHeight(questionInput);
      if (handoff) {
        questionInput.focus();
      }
    } catch (err) {
      clearEl(root);
      root.appendChild(
        el(
          "div",
          { className: "error-state" },
          el("p", {}, err.message),
          el("a", { href: "#/courses", className: "btn btn--sm" }, "Back to courses"),
        ),
      );
    }
  };

  await loadAndRender();
}

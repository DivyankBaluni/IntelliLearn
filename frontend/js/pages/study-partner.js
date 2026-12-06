import { api } from "../api.js";
import { clearEl, el, renderMarkdownLite } from "../sanitize.js";
import { announcePage, renderShell } from "../shell.js";
import { createField, setSubmitting } from "../ui/form.js";
import { closeModal, openModal } from "../ui/modal.js";
import { showToast } from "../ui/toast.js";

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
  delBtn.addEventListener("click", async () => {
    setSubmitting(delBtn, true, "Deleting…");
    try {
      await api.deleteConversation(conv.id);
      closeModal();
      showToast("Conversation deleted.", "success");
      await onDeleted();
    } catch (err) {
      showToast(err.message, "error", err.requestId);
      setSubmitting(delBtn, false);
    }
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
          list.appendChild(
            el(
              "div",
              { className: `sp-conv-item${isCurrent ? " is-active" : ""}` },
              el(
                "button",
                {
                  type: "button",
                  className: "sp-conv-item__select",
                  onClick: async () => {
                    activeConvId = conv.id;
                    closeModal();
                    await loadAndRender();
                  },
                },
                conv.title || "Untitled conversation",
              ),
              el(
                "div",
                { className: "sp-conv-item__actions" },
                el(
                  "button",
                  {
                    type: "button",
                    className: "btn btn--sm",
                    onClick: () => openRenameModal(conv, loadAndRender),
                  },
                  "Rename",
                ),
                el(
                  "button",
                  {
                    type: "button",
                    className: "btn btn--danger btn--sm",
                    onClick: () =>
                      openDeleteConversationModal(conv, async () => {
                        if (activeConvId === conv.id) activeConvId = null;
                        closeModal();
                        await loadAndRender();
                      }),
                  },
                  "Delete",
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

      const modeSelect = el(
        "select",
        { id: "sp-mode", className: "select" },
        el("option", { value: "qa", selected: true }, "Grounded Q&A"),
        el("option", { value: "explain" }, "Explain simply"),
      );
      const topicSelect = el(
        "select",
        { id: "sp-topic", className: "select" },
        el("option", { value: "" }, "All topics"),
        ...topicsRes.items.map((t) => el("option", { value: t.id }, t.title)),
      );
      const materialSelect = el(
        "select",
        { id: "sp-material", className: "select" },
        el("option", { value: "" }, "All ready materials"),
        ...readyMaterials.map((m) => el("option", { value: m.id }, m.title)),
      );
      const generalCheck = el("input", {
        id: "sp-general",
        type: "checkbox",
      });
      const questionInput = el("textarea", {
        id: "sp-question",
        className: "textarea",
        rows: 3,
        maxLength: 4000,
        required: true,
        placeholder: "Ask a question from your course materials…",
      });
      const askBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Ask");
      let isSubmitting = false;

      const composer = el(
        "form",
        {
          className: "card sp-composer",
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
          { className: "sp-controls" },
          createField({ id: "sp-mode", label: "Mode", control: modeSelect }),
          createField({ id: "sp-topic", label: "Topic scope", control: topicSelect }),
          createField({ id: "sp-material", label: "Material scope", control: materialSelect }),
        ),
        el(
          "label",
          { className: "sp-checkbox" },
          generalCheck,
          " Allow general knowledge if not covered in materials (marked ungrounded)",
        ),
        createField({ id: "sp-question", label: "Question", control: questionInput }),
        el(
          "div",
          { className: "page-actions" },
          askBtn,
          el(
            "span",
            { className: "sp-source-item__meta" },
            isTouchPrimaryDevice()
              ? "Tap Ask to send."
              : "Press Enter to send, Shift+Enter for a new line.",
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
          el("aside", { className: "card sp-sidebar" }, el("h2", {}, "Conversations"), convList),
          el("section", { className: "sp-chat" }, messagesBox, composer),
        ),
      );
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

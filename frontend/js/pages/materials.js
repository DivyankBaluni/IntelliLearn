import { api } from "../api.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, filterDisplayTopics, refreshSidebarData, renderShell } from "../shell.js";
import { createField, setSubmitting } from "../ui/form.js";
import { attachHoldToConfirm } from "../ui/hold-confirm.js";
import { closeModal, openModal } from "../ui/modal.js";
import { showToast } from "../ui/toast.js";

function statusBadgeClass(status) {
  if (status === "ready") return "badge badge--success";
  if (status === "failed") return "badge badge--danger";
  if (status === "processing" || status === "uploaded") return "badge badge--warn";
  return "badge";
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function openDeleteMaterialModal(mat, onDeleted) {
  const confirmBtn = el("button", { type: "button", className: "btn btn--danger" }, "Delete PDF");
  attachHoldToConfirm(confirmBtn, {
    label: "Delete PDF",
    durationMs: 2500,
    holdingPrefix: "Deleting",
    armedLabel: "Press Enter again to delete",
    busyLabel: "Deleting…",
    onConfirm: async () => {
      try {
        await api.deleteMaterial(mat.id);
        closeModal();
        showToast("Material deleted.", "success");
        await refreshSidebarData();
        await onDeleted();
      } catch (err) {
        showToast(err.message, "error", err.requestId);
      }
    },
  });

  openModal({
    title: "Delete material",
    content: el(
      "div",
      {},
      el(
        "p",
        {},
        `Delete "${mat.title}"? This removes the PDF file, extracted chunks, and search vectors.`,
      ),
      el(
        "div",
        { className: "modal__actions" },
        el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
        confirmBtn,
      ),
    ),
  });
}

async function openTopicReviewModal(courseId, mat, topics, onAssigned) {
  const selectable = filterDisplayTopics(topics);
  const existingSelect = el(
    "select",
    { id: "review-topic-select", className: "select" },
    el("option", { value: "" }, selectable.length > 0 ? "— Select an existing topic —" : "— No existing topics yet —"),
    ...selectable.map((t) =>
      el("option", { value: t.id, selected: t.id === mat.topic_id }, t.title),
    ),
  );
  const newTopicInput = el("input", {
    id: "review-topic-new",
    type: "text",
    className: "input",
    maxLength: 200,
    placeholder: "Or type a new topic name (e.g. Memory Management)",
  });
  const excerptBox = el("div", { className: "stack-sm" }, el("p", { className: "page-subtitle" }, "Loading extracted content…"));
  const saveBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Assign topic");

  const summary = mat.classification_summary || {};
  const reasonText =
    summary.reason ||
    summary.note ||
    "Please review the extracted PDF excerpts and confirm or assign the right topic.";

  const form = el(
    "form",
    {
      className: "form",
      onSubmit: async (evt) => {
        evt.preventDefault();
        const customTitle = newTopicInput.value.trim();
        let targetTopicId = existingSelect.value;
        if (!customTitle && !targetTopicId) {
          showToast("Select an existing topic or enter a new topic name.", "error");
          return;
        }
        setSubmitting(saveBtn, true, "Saving…");
        try {
          if (customTitle) {
            const created = await api.createTopic(courseId, { title: customTitle });
            targetTopicId = created.id;
          }
          await api.updateMaterial(mat.id, { topic_id: targetTopicId });
          closeModal();
          showToast("Topic assigned and confirmed.", "success");
          await onAssigned();
        } catch (err) {
          showToast(err.message, "error", err.requestId);
          setSubmitting(saveBtn, false);
        }
      },
    },
    el("p", { className: "page-subtitle" }, reasonText),
    el("div", { className: "form-field" }, el("label", {}, "Extracted content preview"), excerptBox),
    createField({ id: "review-topic-select", label: "Choose existing topic", control: existingSelect }),
    createField({ id: "review-topic-new", label: "Or create new topic", control: newTopicInput }),
    el(
      "div",
      { className: "modal__actions" },
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      saveBtn,
    ),
  );

  openModal({ title: `Review topic: ${mat.title}`, content: form });
  try {
    const chunksPage = await api.listMaterialChunks(mat.id, 5, 0);
    clearEl(excerptBox);
    if (!chunksPage.items || chunksPage.items.length === 0) {
      excerptBox.appendChild(el("p", { className: "page-subtitle" }, "No extracted text chunks available."));
    } else {
      for (const ch of chunksPage.items) {
        excerptBox.appendChild(
          el(
            "div",
            { className: "sp-source-item" },
            el("div", { className: "sp-source-item__meta" }, `Pages ${ch.page_start}–${ch.page_end}`),
            el("p", { className: "sp-source-item__snippet" }, String(ch.content || "").slice(0, 320)),
          ),
        );
      }
    }
  } catch {
    clearEl(excerptBox);
    excerptBox.appendChild(el("p", { className: "page-subtitle" }, "Unable to load extracted chunks."));
  }
}

export async function renderMaterialsPage(root, courseId) {
  clearEl(root);
  root.appendChild(el("div", { className: "loading-state" }, "Loading materials…"));

  let pollTimer = null;
  let disposed = false;

  const stopPolling = () => {
    if (pollTimer !== null) {
      window.clearTimeout(pollTimer);
      pollTimer = null;
    }
  };

  const onRouteChange = () => {
    disposed = true;
    stopPolling();
    window.removeEventListener("hashchange", onRouteChange);
  };
  window.addEventListener("hashchange", onRouteChange);

  const loadAndRender = async () => {
    if (disposed) return;
    stopPolling();
    try {
      const [course, topicsRes, matsPage] = await Promise.all([
        api.getCourse(courseId),
        api.listTopics(courseId, false),
        api.listMaterials(courseId),
      ]);
      if (disposed) return;

      const topicTitleById = new Map(topicsRes.items.map((t) => [t.id, t.title]));
      renderShell({
        courseId,
        courseTitle: course.title,
        section: "materials",
        sectionLabel: "Materials",
      });
      announcePage("Materials", course.title);
      clearEl(root);

      const countLabel =
        matsPage.total > 100 ? "100+ materials" : `${matsPage.total} material${matsPage.total === 1 ? "" : "s"}`;

      root.appendChild(
        el(
          "div",
          { className: "page-header" },
          el(
            "div",
            {},
            el("h1", { className: "page-title" }, "Materials"),
            el(
              "p",
              { className: "page-subtitle" },
              `Upload PDF study materials into ${course.title} topics (${countLabel}).`,
            ),
          ),
        ),
      );

      const fileInput = el("input", {
        id: "mat-file",
        type: "file",
        accept: ".pdf,application/pdf",
        className: "input",
        required: true,
      });
      const selectableTopics = filterDisplayTopics(topicsRes.items);
      const topicSelect = el(
        "select",
        { id: "mat-topic", className: "select" },
        el("option", { value: "", selected: true }, "Auto-detect topics from PDF"),
        ...selectableTopics.map((t) => el("option", { value: t.id }, t.title)),
      );
      const titleInput = el("input", {
        id: "mat-title",
        className: "input",
        maxLength: 255,
        placeholder: "Optional display title",
      });
      const uploadBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Upload PDF");

      const uploadForm = el(
        "form",
        {
          className: "card upload-panel",
          onSubmit: async (evt) => {
            evt.preventDefault();
            const file = fileInput.files?.[0];
            if (!file) {
              showToast("Please choose a PDF file.", "error");
              return;
            }
            const formData = new FormData();
            formData.append("file", file);
            if (topicSelect.value) formData.append("topic_id", topicSelect.value);
            if (titleInput.value.trim()) formData.append("title", titleInput.value.trim());

            setSubmitting(uploadBtn, true, "Uploading…");
            try {
              await api.uploadMaterial(courseId, formData);
              showToast("PDF uploaded. Processing started.", "success");
              await refreshSidebarData();
              await loadAndRender();
            } catch (err) {
              showToast(err.message, "error", err.requestId);
            } finally {
              setSubmitting(uploadBtn, false);
            }
          },
        },
        el(
          "div",
          { className: "upload-form-row" },
          createField({ id: "mat-file", label: "PDF file", control: fileInput }),
          createField({ id: "mat-topic", label: "Topic", control: topicSelect }),
          createField({ id: "mat-title", label: "Title (optional)", control: titleInput }),
          el("div", { className: "form-field" }, uploadBtn),
        ),
      );
      root.appendChild(uploadForm);

      if (matsPage.items.length === 0) {
        root.appendChild(
          el("div", { className: "empty-state" }, "No materials uploaded to this course yet."),
        );
        return;
      }

      const list = el("div", { className: "material-list" });
      let hasInFlight = false;

      const topicById = new Map(topicsRes.items.map((t) => [t.id, t]));
      for (const mat of matsPage.items) {
        if (mat.status === "uploaded" || mat.status === "processing") {
          hasInFlight = true;
        }
        const matTopic = topicById.get(mat.topic_id);
        const summary = mat.classification_summary || {};
        const identifiedTitles = Array.isArray(summary.topic_titles) && summary.topic_titles.length > 0
          ? summary.topic_titles
          : matTopic && !(matTopic.is_default && matTopic.title.toLowerCase() === "general")
            ? [matTopic.title]
            : [];
        const needsReview =
          mat.status === "ready" &&
          (summary.status === "needs_review" ||
            summary.requires_manual_assignment === true ||
            (matTopic && matTopic.is_default && matTopic.title.toLowerCase() === "general"));
        const statusText =
          mat.status === "processing" && mat.processing_stage
            ? `${mat.status} (${mat.processing_stage})`
            : mat.status;

        const downloadBtn = el(
          "button",
          {
            type: "button",
            className: "btn btn--sm",
            onClick: async () => {
              setSubmitting(downloadBtn, true, "Downloading…");
              try {
                await api.downloadMaterialFile(
                  mat.id,
                  mat.original_filename || `${mat.title || "material"}.pdf`,
                );
              } catch (err) {
                showToast(err.message, "error", err.requestId);
              } finally {
                setSubmitting(downloadBtn, false);
              }
            },
          },
          "Download",
        );

        const actions = el(
          "div",
          { className: "page-actions" },
          downloadBtn,
        );

        if (mat.status === "ready") {
          actions.appendChild(
            el(
              "button",
              {
                type: "button",
                className: needsReview ? "btn btn--primary btn--sm" : "btn btn--sm",
                onClick: () => openTopicReviewModal(courseId, mat, topicsRes.items, loadAndRender),
              },
              needsReview ? "Review & assign topic" : "Assign topic",
            ),
          );
        }

        if (mat.status === "failed" || mat.status === "ready") {
          const reprocessBtn = el(
            "button",
            {
              type: "button",
              className: "btn btn--sm",
              onClick: async () => {
                setSubmitting(reprocessBtn, true, "Queuing…");
                try {
                  await api.reprocessMaterial(mat.id);
                  showToast("Reprocessing queued.", "success");
                  await loadAndRender();
                } catch (err) {
                  showToast(err.message, "error", err.requestId);
                  setSubmitting(reprocessBtn, false);
                }
              },
            },
            "Reprocess",
          );
          actions.appendChild(reprocessBtn);
        }

        const delBtn = el(
          "button",
          {
            type: "button",
            className: "btn btn--danger btn--sm",
            onClick: () => openDeleteMaterialModal(mat, loadAndRender),
          },
          "Delete",
        );
        actions.appendChild(delBtn);

        const topicBadges =
          identifiedTitles.length > 0
            ? identifiedTitles.slice(0, 4).map((tt) => el("span", { className: "badge" }, tt))
            : [];
        if (identifiedTitles.length > 4) {
          topicBadges.push(el("span", { className: "badge" }, `+${identifiedTitles.length - 4} more`));
        }

        list.appendChild(
          el(
            "div",
            { className: "material-row" },
            el(
              "div",
              {},
              el("strong", {}, mat.title),
              el(
                "div",
                { className: "course-card__meta" },
                el("span", { className: statusBadgeClass(mat.status) }, statusText),
                ...topicBadges,
                needsReview
                  ? el("span", { className: "badge badge--warn" }, "Topic review needed")
                  : null,
                el("span", {}, formatBytes(mat.file_size_bytes)),
                mat.page_count ? el("span", {}, `${mat.page_count} pages`) : null,
                mat.status === "ready" ? el("span", {}, `${mat.chunk_count} chunks`) : null,
                mat.error_message
                  ? el("span", { className: "badge badge--danger" }, mat.error_message)
                  : null,
              ),
              needsReview && (summary.reason || summary.note)
                ? el("p", { className: "sp-source-item__meta" }, summary.reason || summary.note)
                : null,
            ),
            actions,
          ),
        );
      }
      root.appendChild(list);

      if (hasInFlight && !disposed) {
        pollTimer = window.setTimeout(loadAndRender, 2000);
      }
    } catch (err) {
      if (disposed) return;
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

import { api } from "../api.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, refreshSidebarData, renderShell } from "../shell.js";
import { createField, setSubmitting } from "../ui/form.js";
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
  confirmBtn.addEventListener("click", async () => {
    setSubmitting(confirmBtn, true, "Deleting…");
    try {
      await api.deleteMaterial(mat.id);
      closeModal();
      showToast("Material deleted.", "success");
      await refreshSidebarData();
      await onDeleted();
    } catch (err) {
      showToast(err.message, "error", err.requestId);
      setSubmitting(confirmBtn, false);
    }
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
      const topicSelect = el(
        "select",
        { id: "mat-topic", className: "select" },
        ...topicsRes.items.map((t) =>
          el("option", { value: t.id, selected: t.is_default }, t.title),
        ),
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

      for (const mat of matsPage.items) {
        if (mat.status === "uploaded" || mat.status === "processing") {
          hasInFlight = true;
        }
        const topicName = topicTitleById.get(mat.topic_id) || "Topic";
        const statusText =
          mat.status === "processing" && mat.processing_stage
            ? `${mat.status} (${mat.processing_stage})`
            : mat.status;

        const actions = el(
          "div",
          { className: "page-actions" },
          el("a", { href: api.materialFileUrl(mat.id), className: "btn btn--sm" }, "Download"),
        );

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
                el("span", { className: "badge" }, topicName),
                el("span", {}, formatBytes(mat.file_size_bytes)),
                mat.page_count ? el("span", {}, `${mat.page_count} pages`) : null,
                mat.status === "ready" ? el("span", {}, `${mat.chunk_count} chunks`) : null,
                mat.error_message
                  ? el("span", { className: "badge badge--danger" }, mat.error_message)
                  : null,
              ),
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

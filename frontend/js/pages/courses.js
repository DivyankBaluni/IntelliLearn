import { api } from "../api.js";
import { setState } from "../state.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, refreshSidebarData, renderShell } from "../shell.js";
import { createField, setSubmitting } from "../ui/form.js";
import { closeModal, openModal } from "../ui/modal.js";
import { showToast } from "../ui/toast.js";

function openCreateCourseModal(onCreated) {
  const titleInput = el("input", {
    id: "course-title",
    className: "input",
    required: true,
    maxLength: 200,
    placeholder: "e.g. Operating Systems",
  });
  const codeInput = el("input", {
    id: "course-code",
    className: "input",
    maxLength: 50,
    placeholder: "e.g. CSC301",
  });
  const descInput = el("textarea", {
    id: "course-desc",
    className: "textarea",
    rows: 3,
    maxLength: 4000,
  });
  const submitBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Add subject");

  const form = el(
    "form",
    {
      onSubmit: async (evt) => {
        evt.preventDefault();
        setSubmitting(submitBtn, true, "Adding…");
        try {
          await api.createCourse({
            title: titleInput.value,
            code: codeInput.value || null,
            description: descInput.value || null,
          });
          closeModal();
          showToast("Subject added.", "success");
          await onCreated();
        } catch (err) {
          showToast(err.message, "error", err.requestId);
        } finally {
          setSubmitting(submitBtn, false);
        }
      },
    },
    createField({ id: "course-title", label: "Subject title", control: titleInput }),
    createField({ id: "course-code", label: "Subject code (optional)", control: codeInput }),
    createField({ id: "course-desc", label: "Description (optional)", control: descInput }),
    el(
      "div",
      { className: "modal__actions" },
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      submitBtn,
    ),
  );

  openModal({ title: "New subject", content: form });
  titleInput.focus();
}

function openDeleteCourseModal(course, onDeleted) {
  const confirmBtn = el("button", { type: "button", className: "btn btn--danger" }, "Delete subject");
  confirmBtn.addEventListener("click", async () => {
    setSubmitting(confirmBtn, true, "Deleting…");
    try {
      await api.deleteCourse(course.id);
      closeModal();
      showToast("Subject deleted.", "success");
      await refreshSidebarData();
      await onDeleted();
    } catch (err) {
      showToast(err.message, "error", err.requestId);
      setSubmitting(confirmBtn, false);
    }
  });

  openModal({
    title: "Delete subject",
    content: el(
      "div",
      {},
      el(
        "p",
        {},
        `Delete "${course.title}" and all of its topics, materials, and conversations? This cannot be undone.`,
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

function openEditCourseModal(course, onUpdated) {
  const titleInput = el("input", {
    id: "edit-course-title",
    className: "input",
    required: true,
    maxLength: 200,
    value: course.title,
  });
  const codeInput = el("input", {
    id: "edit-course-code",
    className: "input",
    maxLength: 50,
    value: course.code || "",
  });
  const descInput = el("textarea", {
    id: "edit-course-desc",
    className: "textarea",
    rows: 3,
    maxLength: 4000,
    value: course.description || "",
  });
  const submitBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Save changes");

  const form = el(
    "form",
    {
      onSubmit: async (evt) => {
        evt.preventDefault();
        setSubmitting(submitBtn, true, "Saving…");
        try {
          await api.updateCourse(course.id, {
            title: titleInput.value,
            code: codeInput.value || null,
            description: descInput.value || null,
          });
          closeModal();
          showToast("Subject updated.", "success");
          await refreshSidebarData();
          await onUpdated();
        } catch (err) {
          showToast(err.message, "error", err.requestId);
        } finally {
          setSubmitting(submitBtn, false);
        }
      },
    },
    createField({ id: "edit-course-title", label: "Subject title", control: titleInput }),
    createField({ id: "edit-course-code", label: "Subject code (optional)", control: codeInput }),
    createField({ id: "edit-course-desc", label: "Description (optional)", control: descInput }),
    el(
      "div",
      { className: "modal__actions" },
      el(
        "button",
        {
          type: "button",
          className: "btn btn--danger",
          onClick: () => openDeleteCourseModal(course, onUpdated),
        },
        "Delete",
      ),
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      submitBtn,
    ),
  );

  openModal({ title: "Edit subject", content: form });
  titleInput.focus();
}

export async function renderCoursesPage(root) {
  renderShell({ courseId: null, section: "courses", sectionLabel: "My subjects" });
  announcePage("My subjects");
  clearEl(root);
  root.appendChild(el("div", { className: "loading-state" }, "Loading subjects…"));

  let searchQuery = "";

  const loadAndRender = async () => {
    try {
      const page = await api.listCourses();
      const sortedCourses = [...page.items].sort((a, b) => a.title.localeCompare(b.title));
      setState({ courses: sortedCourses, currentCourse: null });
      renderShell({ courseId: null, section: "courses", sectionLabel: "My subjects" });
      clearEl(root);

      const newBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--primary",
          onClick: async () => openCreateCourseModal(async () => {
            await refreshSidebarData();
            await loadAndRender();
          }),
        },
        "Add subject",
      );

      root.appendChild(
        el(
          "div",
          { className: "page-header" },
          el(
            "div",
            {},
            el("h1", { className: "page-title" }, "My subjects"),
            el("p", { className: "page-subtitle" }, "Organise your study subjects, topics, and learning materials."),
          ),
          el("div", { className: "page-actions" }, newBtn),
        ),
      );

      if (sortedCourses.length === 0) {
        root.appendChild(
          el(
            "div",
            { className: "empty-state" },
            el("p", {}, "No subjects yet. Add your first subject to start uploading materials."),
          ),
        );
        return;
      }

      const grid = el("div", { className: "course-grid" });

      const renderFilteredGrid = () => {
        clearEl(grid);
        const q = searchQuery.trim().toLowerCase();
        const filtered = q
          ? sortedCourses.filter(
              (c) =>
                c.title.toLowerCase().includes(q) ||
                (c.code && c.code.toLowerCase().includes(q)) ||
                (c.description && c.description.toLowerCase().includes(q)),
            )
          : sortedCourses;

        if (filtered.length === 0) {
          grid.appendChild(
            el("div", { className: "empty-state" }, "No subjects match your filter."),
          );
          return;
        }

        for (const course of filtered) {
          const readyLabel = `${course.counts.ready_materials}/${course.counts.materials} ready`;
          const card = el(
            "article",
            { className: "card course-card" },
            el(
              "div",
              { className: "course-card__head" },
              el(
                "div",
                { className: "course-card__title-row" },
                el("h2", { className: "course-card__title" }, course.title),
                course.code ? el("span", { className: "badge" }, course.code) : null,
              ),
              course.description ? el("p", { className: "page-subtitle" }, course.description) : null,
            ),
            el(
              "div",
              { className: "course-card__meta" },
              el("span", {}, `${course.counts.topics} topics`),
              el("span", {}, `${course.counts.materials} materials`),
              el("span", {}, readyLabel),
            ),
            el(
              "div",
              { className: "page-actions" },
              el("a", { href: `#/courses/${course.id}`, className: "btn btn--primary btn--sm" }, "Overview"),
              el("a", { href: `#/courses/${course.id}/study-partner`, className: "btn btn--sm" }, "Study Partner"),
              el(
                "button",
                {
                  type: "button",
                  className: "btn btn--sm",
                  onClick: () => openEditCourseModal(course, loadAndRender),
                },
                "Edit",
              ),
            ),
          );
          grid.appendChild(card);
        }
      };

      const filterInput = el("input", {
        type: "search",
        id: "subjects-filter",
        className: "input subjects-filter__input",
        placeholder: "Filter subjects by name or code…",
        value: searchQuery,
        "aria-label": "Filter subjects",
        onInput: (evt) => {
          searchQuery = evt.target.value;
          renderFilteredGrid();
        },
      });

      root.appendChild(
        el(
          "div",
          { className: "subjects-toolbar" },
          filterInput,
          el("span", { className: "page-subtitle" }, `${sortedCourses.length} total (A–Z)`),
        ),
      );

      renderFilteredGrid();
      root.appendChild(grid);
    } catch (err) {
      clearEl(root);
      root.appendChild(
        el(
          "div",
          { className: "error-state" },
          el("p", {}, err.message),
          err.requestId ? el("p", { className: "page-subtitle" }, `Request ID: ${err.requestId}`) : null,
        ),
      );
    }
  };

  await loadAndRender();
}

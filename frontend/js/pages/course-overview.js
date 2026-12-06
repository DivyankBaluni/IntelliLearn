import { api } from "../api.js";
import { setState } from "../state.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, refreshSidebarData, renderShell } from "../shell.js";
import { createField, setSubmitting } from "../ui/form.js";
import { closeModal, openModal } from "../ui/modal.js";
import { showToast } from "../ui/toast.js";

function flattenTopics(nodes, depth = 0, out = []) {
  for (const n of nodes) {
    out.push({ ...n, depth });
    if (n.children && n.children.length > 0) {
      flattenTopics(n.children, depth + 1, out);
    }
  }
  return out;
}

function openCreateTopicModal(courseId, flatTopics, onCreated) {
  const titleInput = el("input", {
    id: "topic-title",
    className: "input",
    required: true,
    maxLength: 200,
    placeholder: "e.g. Deadlocks",
  });
  const parentSelect = el(
    "select",
    { id: "topic-parent", className: "select" },
    el("option", { value: "" }, "— Top-level topic —"),
    ...flatTopics.map((t) =>
      el("option", { value: t.id }, `${"— ".repeat(t.depth)}${t.title}`),
    ),
  );
  const submitBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Add topic");

  const form = el(
    "form",
    {
      onSubmit: async (evt) => {
        evt.preventDefault();
        setSubmitting(submitBtn, true, "Adding…");
        try {
          await api.createTopic(courseId, {
            title: titleInput.value,
            parent_topic_id: parentSelect.value || null,
          });
          closeModal();
          showToast("Topic created.", "success");
          await onCreated();
        } catch (err) {
          showToast(err.message, "error", err.requestId);
        } finally {
          setSubmitting(submitBtn, false);
        }
      },
    },
    createField({ id: "topic-title", label: "Topic title", control: titleInput }),
    createField({ id: "topic-parent", label: "Parent topic (optional)", control: parentSelect }),
    el(
      "div",
      { className: "modal__actions" },
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      submitBtn,
    ),
  );

  openModal({ title: "New topic", content: form });
  titleInput.focus();
}

function renderTopicNode(node, onReload) {
  const badges = [];
  if (node.is_default) badges.push(el("span", { className: "badge" }, "Default"));
  if (node.prerequisite_topic_ids.length > 0) {
    badges.push(
      el("span", { className: "badge" }, `${node.prerequisite_topic_ids.length} prereq(s)`),
    );
  }

  const actions = el("div", { className: "page-actions" });
  if (!node.is_default) {
    actions.appendChild(
      el(
        "button",
        {
          type: "button",
          className: "btn btn--danger btn--sm",
          onClick: async () => {
            try {
              await api.deleteTopic(node.id, false);
              showToast("Topic deleted.", "success");
              await onReload();
            } catch (err) {
              if (err.code === "topic_not_empty" && window.confirm("Topic is not empty. Cascade delete children and materials?")) {
                try {
                  await api.deleteTopic(node.id, true);
                  showToast("Topic and descendants deleted.", "success");
                  await onReload();
                } catch (err2) {
                  showToast(err2.message, "error", err2.requestId);
                }
              } else {
                showToast(err.message, "error", err.requestId);
              }
            }
          },
        },
        "Delete",
      ),
    );
  }

  const row = el(
    "div",
    { className: "topic-row" },
    el("div", { className: "page-actions" }, el("strong", {}, node.title), ...badges),
    actions,
  );

  const wrapper = el("div", {}, row);
  if (node.children && node.children.length > 0) {
    const childBox = el("div", { className: "topic-row__children" });
    for (const child of node.children) {
      childBox.appendChild(renderTopicNode(child, onReload));
    }
    wrapper.appendChild(childBox);
  }
  return wrapper;
}

export async function renderCourseOverviewPage(root, courseId) {
  clearEl(root);
  root.appendChild(el("div", { className: "loading-state" }, "Loading course…"));

  const loadAndRender = async () => {
    try {
      const [course, progress, topicsRes] = await Promise.all([
        api.getCourse(courseId),
        api.getCourseProgress(courseId),
        api.listTopics(courseId, true),
      ]);
      setState({ currentCourse: course });
      renderShell({
        courseId,
        courseTitle: course.title,
        section: "overview",
        sectionLabel: "Overview",
      });
      announcePage("Overview", course.title);
      const flatTopics = flattenTopics(topicsRes.items);
      clearEl(root);

      root.appendChild(
        el(
          "div",
          { className: "page-header" },
          el(
            "div",
            {},
            el("h1", { className: "page-title" }, course.title),
            course.description ? el("p", { className: "page-subtitle" }, course.description) : null,
          ),
          el(
            "div",
            { className: "page-actions" },
            el(
              "button",
              {
                type: "button",
                className: "btn btn--primary btn--sm",
                onClick: () =>
                  openCreateTopicModal(courseId, flatTopics, async () => {
                    await refreshSidebarData();
                    await loadAndRender();
                  }),
              },
              "Add topic",
            ),
          ),
        ),
      );

      root.appendChild(
        el(
          "div",
          { className: "stats-row" },
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Topics"), el("div", { className: "stat-card__value" }, String(progress.topics_total))),
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Materials Ready"), el("div", { className: "stat-card__value" }, `${progress.materials_ready}/${progress.materials_total}`)),
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Mastered Topics"), el("div", { className: "stat-card__value" }, String(progress.topics_mastered))),
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Coverage"), el("div", { className: "stat-card__value" }, `${progress.overall_percent}%`)),
        ),
      );

      const list = el("div", { className: "topic-list" });
      for (const node of topicsRes.items) {
        list.appendChild(renderTopicNode(node, loadAndRender));
      }
      root.appendChild(el("section", {}, el("h2", {}, "Topics"), list));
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

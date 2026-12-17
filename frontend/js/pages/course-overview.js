import { api } from "../api.js";
import { setState } from "../state.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, filterDisplayTopics, refreshSidebarData, renderShell } from "../shell.js";
import { createField, setSubmitting } from "../ui/form.js";
import { attachHoldToConfirm } from "../ui/hold-confirm.js";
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

function openEditTopicModal(node, onSaved) {
  const titleInput = el("input", {
    id: "edit-topic-title",
    className: "input",
    required: true,
    maxLength: 200,
    value: node.title,
  });
  const saveBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Save");

  const form = el(
    "form",
    {
      onSubmit: async (evt) => {
        evt.preventDefault();
        setSubmitting(saveBtn, true, "Saving…");
        try {
          await api.updateTopic(node.id, { title: titleInput.value.trim() });
          closeModal();
          showToast("Topic updated.", "success");
          await onSaved();
        } catch (err) {
          showToast(err.message, "error", err.requestId);
          setSubmitting(saveBtn, false);
        }
      },
    },
    createField({ id: "edit-topic-title", label: "Topic title", control: titleInput }),
    el(
      "div",
      { className: "modal__actions" },
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      saveBtn,
    ),
  );

  openModal({ title: "Edit topic", content: form });
  titleInput.focus();
}

function openPrerequisitesModal(node, flatTopics, onSaved) {
  const candidates = flatTopics.filter((t) => t.id !== node.id);
  const currentSet = new Set(node.prerequisite_topic_ids || []);
  const checks = candidates.map((t) => {
    const cb = el("input", {
      type: "checkbox",
      value: t.id,
      checked: currentSet.has(t.id),
    });
    return { cb, label: el("label", { className: "sp-checkbox" }, cb, `${"— ".repeat(t.depth)}${t.title}`) };
  });
  const saveBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Save prerequisites");

  const form = el(
    "form",
    {
      onSubmit: async (evt) => {
        evt.preventDefault();
        setSubmitting(saveBtn, true, "Saving…");
        try {
          const ids = checks.filter((c) => c.cb.checked).map((c) => c.cb.value);
          await api.setTopicPrerequisites(node.id, ids);
          closeModal();
          showToast("Prerequisites updated.", "success");
          await onSaved();
        } catch (err) {
          showToast(err.message, "error", err.requestId);
          setSubmitting(saveBtn, false);
        }
      },
    },
    candidates.length > 0
      ? el("div", { className: "stack-sm" }, ...checks.map((c) => c.label))
      : el("p", { className: "page-subtitle" }, "Add more topics to set prerequisites."),
    el(
      "div",
      { className: "modal__actions" },
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      candidates.length > 0 ? saveBtn : null,
    ),
  );

  openModal({ title: `Prerequisites for ${node.title}`, content: form });
}

function openMergeTopicModal(targetNode, flatTopics, onReload) {
  const candidates = flatTopics.filter((t) => !t.is_default && t.id !== targetNode.id);
  const selectEl = el(
    "select",
    { className: "select", id: "merge-source-topic" },
    ...candidates.map((t) => el("option", { value: t.id }, t.title)),
  );
  const form = el(
    "form",
    {
      className: "form",
      onSubmit: async (evt) => {
        evt.preventDefault();
        if (!selectEl.value) return;
        try {
          await api.mergeTopics(targetNode.id, selectEl.value);
          closeModal();
          showToast("Topics merged.", "success");
          await onReload();
        } catch (err) {
          showToast(err.message, "error", err.requestId);
        }
      },
    },
    el(
      "p",
      { className: "sp-source-item__meta" },
      `Merge a duplicate topic into "${targetNode.title}". Materials, chunks, quizzes, and study history will be combined.`,
    ),
    candidates.length > 0
      ? createField({ id: "merge-source-topic", label: "Topic to merge into this one", control: selectEl })
      : el("p", {}, "No other topics available to merge."),
    el(
      "div",
      { className: "modal__actions" },
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      candidates.length > 0
        ? el("button", { type: "submit", className: "btn btn--primary" }, "Merge topics")
        : null,
    ),
  );
  openModal({ title: `Merge into ${targetNode.title}`, content: form });
}

function renderTopicNode(node, flatTopics, onReload) {
  const badges = [];
  if (node.is_default) {
    badges.push(el("span", { className: "badge" }, "Default"));
  } else {
    if (node.complexity) {
      badges.push(el("span", { className: "badge" }, `Complexity: ${node.complexity}`));
    }
    if (node.estimated_minutes) {
      badges.push(el("span", { className: "badge" }, `~${node.estimated_minutes} min`));
    }
    if (node.classification_status === "needs_review") {
      badges.push(el("span", { className: "badge badge--warning" }, "Needs review"));
    }
  }
  if (node.prerequisite_topic_ids.length > 0) {
    badges.push(
      el("span", { className: "badge" }, `${node.prerequisite_topic_ids.length} prereq(s)`),
    );
  }

  const actions = el("div", { className: "page-actions" });
  if (!node.is_default) {
    if (node.classification_status === "needs_review") {
      actions.appendChild(
        el(
          "button",
          {
            type: "button",
            className: "btn btn--primary btn--sm",
            onClick: async () => {
              try {
                await api.updateTopic(node.id, { classification_status: "user_confirmed" });
                showToast("Topic classification confirmed.", "success");
                await onReload();
              } catch (err) {
                showToast(err.message, "error", err.requestId);
              }
            },
          },
          "Confirm",
        ),
      );
    }
    actions.appendChild(
      el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          onClick: () => openEditTopicModal(node, onReload),
        },
        "Edit",
      ),
    );
    actions.appendChild(
      el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          onClick: () => openMergeTopicModal(node, flatTopics, onReload),
        },
        "Merge",
      ),
    );
    actions.appendChild(
      el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          onClick: () => openPrerequisitesModal(node, flatTopics, onReload),
        },
        "Prerequisites",
      ),
    );
    const topicDelBtn = el("button", { type: "button", className: "btn btn--danger btn--sm" }, "Delete");
    attachHoldToConfirm(topicDelBtn, {
      label: "Delete",
      durationMs: 2500,
      holdingPrefix: "Deleting",
      armedLabel: "Enter again to delete",
      busyLabel: "Deleting…",
      onConfirm: async () => {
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
    });
    actions.appendChild(topicDelBtn);
  }

  const metaParts = [];
  if (Array.isArray(node.key_concepts) && node.key_concepts.length > 0) {
    metaParts.push(`Concepts: ${node.key_concepts.slice(0, 5).join(", ")}`);
  }
  if (Array.isArray(node.source_pages) && node.source_pages.length > 0) {
    const refs = node.source_pages
      .map((s) => `${s.material_title || "Material"} (pp. ${(s.pages || []).join(", ")})`)
      .join("; ");
    metaParts.push(`Sources: ${refs}`);
  }
  const matEv = node.material_exam_evidence || {};
  if (Array.isArray(matEv.signals) && matEv.signals.length > 0) {
    metaParts.push(`Notes evidence: ${matEv.signals.slice(0, 2).join(" • ")}`);
  }
  const extEv = node.external_exam_evidence || {};
  if (extEv.status === "available" && Array.isArray(extEv.sources) && extEv.sources.length > 0) {
    metaParts.push(`External exam refs: ${extEv.sources.length} found (${extEv.sources[0].title})`);
  } else if (extEv.status === "unavailable") {
    metaParts.push(`External exam refs: ${extEv.note || "Unavailable"}`);
  }

  const row = el(
    "div",
    { className: "topic-row" },
    el(
      "div",
      {},
      el("div", { className: "page-actions" }, el("strong", {}, node.title), ...badges),
      metaParts.length > 0
        ? el("div", { className: "sp-source-item__meta" }, metaParts.join(" · "))
        : null,
    ),
    actions,
  );

  const wrapper = el("div", {}, row);
  if (node.children && node.children.length > 0) {
    const childBox = el("div", { className: "topic-row__children" });
    for (const child of node.children) {
      childBox.appendChild(renderTopicNode(child, flatTopics, onReload));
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
      const [course, progress, topicsRes, analyticsOverview, quizzesPage, sessionsPage, recsPage] = await Promise.all([
        api.getCourse(courseId),
        api.getCourseProgress(courseId),
        api.listTopics(courseId, true),
        api.getAnalyticsOverview(courseId).catch(() => null),
        api.listQuizzes(courseId, 5, 0).catch(() => ({ items: [] })),
        api.listGlobalSessions({ course_id: courseId }).catch(() => ({ items: [] })),
        api.listRecommendations(courseId, "active").catch(() => ({ items: [] })),
      ]);

      const courseSessions = sessionsPage.items || [];

      setState({ currentCourse: course });
      renderShell({
        courseId,
        courseTitle: course.title,
        section: "overview",
        sectionLabel: "Overview",
      });
      announcePage("Overview", course.title);
      const displayTopics = filterDisplayTopics(topicsRes.items);
      const flatTopics = flattenTopics(displayTopics);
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
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Topics"), el("div", { className: "stat-card__value tabular-nums" }, String(flatTopics.length))),
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Materials Ready"), el("div", { className: "stat-card__value tabular-nums" }, `${progress.materials_ready}/${progress.materials_total}`)),
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Mastered Topics"), el("div", { className: "stat-card__value tabular-nums" }, String(progress.topics_mastered))),
          el(
            "div",
            { className: "card" },
            el("div", { className: "stat-card__label" }, "Coverage"),
            el("div", { className: "stat-card__value tabular-nums" }, `${progress.overall_percent}%`),
            analyticsOverview?.overall_accuracy !== null && analyticsOverview?.overall_accuracy !== undefined
              ? el("div", { className: "sp-source-item__meta" }, `Quiz accuracy ${Math.round(analyticsOverview.overall_accuracy * 100)}%`)
              : null,
          ),
        ),
      );

      // Quick section shortcuts
      root.appendChild(
        el(
          "div",
          { className: "page-actions mb-5" },
          el("a", { href: `#/courses/${courseId}/materials`, className: "btn btn--sm" }, "Materials"),
          el("a", { href: `#/courses/${courseId}/study-partner`, className: "btn btn--sm" }, "Study Partner"),
          el("a", { href: `#/courses/${courseId}/quizzes`, className: "btn btn--sm" }, "Quizzes"),
          el("a", { href: `#/courses/${courseId}/analytics`, className: "btn btn--sm" }, "Analytics"),
          el("a", { href: `#/courses/${courseId}/recommendations`, className: "btn btn--sm" }, "Recommendations"),
          el("a", { href: `#/courses/${courseId}/plan`, className: "btn btn--sm" }, "Study Plan"),
        ),
      );

      // Next recommended action + weak topics + pending tasks + recent quizzes (only when real data exists)
      const topRec = (recsPage.items || [])[0] || null;
      if (topRec) {
        root.appendChild(
          el(
            "section",
            { className: "card upload-panel" },
            el("div", { className: "stat-card__label" }, "Recommended Next Step"),
            el("strong", {}, topRec.topic_title),
            el("p", { className: "page-subtitle" }, topRec.explanation),
            el(
              "div",
              { className: "page-actions mt-2" },
              el("a", { href: `#/courses/${courseId}/recommendations`, className: "btn btn--primary btn--sm" }, "Open Recommendations"),
            ),
          ),
        );
      }

      if (analyticsOverview && analyticsOverview.weak_topics && analyticsOverview.weak_topics.length > 0) {
        root.appendChild(
          el(
            "section",
            { className: "card upload-panel" },
            el("div", { className: "stat-card__label" }, "Topics Needing Attention"),
            el(
              "div",
              { className: "course-card__meta mt-2" },
              ...analyticsOverview.weak_topics.map((wt) =>
                el("span", { className: "badge badge--warn" }, `${wt.title} (${Math.round(wt.mastery * 100)}%)`),
              ),
            ),
          ),
        );
      }

      const pendingSessions = courseSessions.filter((s) => s.status === "pending").slice(0, 3);
      if (pendingSessions.length > 0) {
        root.appendChild(
          el(
            "section",
            { className: "analytics-section" },
            el("h2", {}, "Upcoming Study Sessions"),
            el(
              "div",
              { className: "material-list" },
              ...pendingSessions.map((s) =>
                el(
                  "div",
                  { className: "material-row" },
                  el(
                    "div",
                    {},
                    el("strong", {}, s.title),
                    el(
                      "div",
                      { className: "course-card__meta" },
                      el("span", {}, `${s.session_date} ${String(s.start_time).slice(0, 5)}–${String(s.end_time).slice(0, 5)}`),
                      el("span", {}, `${s.duration_minutes} min`),
                      el("span", { className: "badge" }, s.session_type),
                    ),
                  ),
                  el("a", { href: `#/courses/${courseId}/plan`, className: "btn btn--sm" }, "Open calendar"),
                ),
              ),
            ),
          ),
        );
      }

      if (quizzesPage.items && quizzesPage.items.length > 0) {
        root.appendChild(
          el(
            "section",
            { className: "analytics-section" },
            el("h2", {}, "Recent Quizzes"),
            el(
              "div",
              { className: "material-list" },
              ...quizzesPage.items.slice(0, 3).map((qz) =>
                el(
                  "div",
                  { className: "material-row" },
                  el(
                    "div",
                    {},
                    el("strong", {}, qz.title),
                    el("div", { className: "course-card__meta" }, el("span", { className: "badge" }, qz.status), el("span", {}, `${qz.requested_count} questions`)),
                  ),
                  el("a", { href: `#/courses/${courseId}/quizzes`, className: "btn btn--sm" }, "Open"),
                ),
              ),
            ),
          ),
        );
      }

      const list = el("div", { className: "topic-list" });
      if (displayTopics.length === 0) {
        list.appendChild(
          el(
            "div",
            { className: "empty-state" },
            "No topics yet. Upload a PDF in Materials to extract topics automatically, or click Add topic.",
          ),
        );
      } else {
        for (const node of displayTopics) {
          list.appendChild(renderTopicNode(node, flatTopics, loadAndRender));
        }
      }
      root.appendChild(el("section", { className: "analytics-section" }, el("h2", {}, "Topics"), list));
    } catch (err) {
      clearEl(root);
      root.appendChild(
        el(
          "div",
          { className: "error-state" },
          el("p", {}, err.message),
          el("a", { href: `#/courses/${courseId}`, className: "btn btn--sm" }, "Back to overview"),
        ),
      );
    }
  };

  await loadAndRender();
}

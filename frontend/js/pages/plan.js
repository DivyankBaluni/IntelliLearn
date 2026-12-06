import { api } from "../api.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, renderShell } from "../shell.js";
import { createField, setSubmitting } from "../ui/form.js";
import { closeModal, openModal } from "../ui/modal.js";
import { showToast } from "../ui/toast.js";

function isoToday() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function addDaysIso(iso, days) {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() + days);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function openAddTaskModal(plan, topics, onAdded) {
  const topicSelect = el(
    "select",
    { id: "task-topic", className: "select" },
    ...topics.map((t) => el("option", { value: t.id }, t.title)),
  );
  const titleInput = el("input", {
    id: "task-title",
    className: "input",
    required: true,
    maxLength: 255,
    placeholder: "e.g. Review Deadlock Avoidance",
  });
  const typeSelect = el(
    "select",
    { id: "task-type", className: "select" },
    el("option", { value: "review" }, "Review"),
    el("option", { value: "read" }, "Read"),
    el("option", { value: "quiz" }, "Quiz"),
  );
  const dueInput = el("input", {
    id: "task-due",
    type: "date",
    className: "input",
    required: true,
    min: plan.start_date,
    max: plan.end_date,
    value: plan.start_date,
  });
  const minsInput = el("input", {
    id: "task-mins",
    type: "number",
    className: "input",
    min: 5,
    max: 240,
    value: 30,
  });
  const submitBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Add task");

  const form = el(
    "form",
    {
      onSubmit: async (evt) => {
        evt.preventDefault();
        setSubmitting(submitBtn, true, "Adding…");
        try {
          await api.addStudyTask(plan.id, {
            topic_id: topicSelect.value,
            title: titleInput.value.trim(),
            task_type: typeSelect.value,
            due_date: dueInput.value,
            estimated_minutes: Number(minsInput.value) || 30,
          });
          closeModal();
          showToast("Task added.", "success");
          await onAdded();
        } catch (err) {
          showToast(err.message, "error", err.requestId);
          setSubmitting(submitBtn, false);
        }
      },
    },
    createField({ id: "task-topic", label: "Topic", control: topicSelect }),
    createField({ id: "task-title", label: "Title", control: titleInput }),
    createField({ id: "task-type", label: "Type", control: typeSelect }),
    createField({ id: "task-due", label: "Due date", control: dueInput }),
    createField({ id: "task-mins", label: "Estimated minutes", control: minsInput }),
    el(
      "div",
      { className: "modal__actions" },
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      submitBtn,
    ),
  );

  openModal({ title: "Add manual task", content: form });
  titleInput.focus();
}

export async function renderPlanPage(root, courseId) {
  clearEl(root);
  root.appendChild(el("div", { className: "loading-state" }, "Loading study plan…"));

  const loadAndRender = async () => {
    try {
      const [course, topicsRes, plansPage] = await Promise.all([
        api.getCourse(courseId),
        api.listTopics(courseId, false),
        api.listStudyPlans(courseId),
      ]);

      renderShell({
        courseId,
        courseTitle: course.title,
        section: "plan",
        sectionLabel: "Study Plan",
      });
      announcePage("Study Plan", course.title);
      clearEl(root);

      const topicTitleById = new Map(topicsRes.items.map((t) => [t.id, t.title]));
      const activeSummary = plansPage.items.find((p) => p.status === "active");

      root.appendChild(
        el(
          "div",
          { className: "page-header" },
          el(
            "div",
            {},
            el("h1", { className: "page-title" }, "Study Plan"),
            el("p", { className: "page-subtitle" }, `Scheduled study tasks for ${course.title}.`),
          ),
        ),
      );

      if (!activeSummary) {
        const today = isoToday();
        const titleInput = el("input", {
          id: "pln-title",
          className: "input",
          maxLength: 200,
          placeholder: `${course.title} Study Plan`,
        });
        const startInput = el("input", { id: "pln-start", type: "date", className: "input", value: today, required: true });
        const endInput = el("input", { id: "pln-end", type: "date", className: "input", value: addDaysIso(today, 14), required: true });
        const minsInput = el("input", { id: "pln-mins", type: "number", className: "input", min: 15, max: 480, value: 60 });
        const createBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Generate study plan");

        root.appendChild(
          el(
            "form",
            {
              className: "card upload-panel",
              onSubmit: async (evt) => {
                evt.preventDefault();
                setSubmitting(createBtn, true, "Generating…");
                try {
                  await api.createStudyPlan(courseId, {
                    title: titleInput.value.trim() || null,
                    start_date: startInput.value,
                    end_date: endInput.value,
                    daily_minutes: Number(minsInput.value) || 60,
                    study_weekdays: [0, 1, 2, 3, 4, 5, 6],
                    today: isoToday(),
                  });
                  showToast("Study plan generated.", "success");
                  await loadAndRender();
                } catch (err) {
                  showToast(err.message, "error", err.requestId);
                  setSubmitting(createBtn, false);
                }
              },
            },
            el(
              "div",
              { className: "upload-form-row" },
              createField({ id: "pln-title", label: "Plan title (optional)", control: titleInput }),
              createField({ id: "pln-start", label: "Start date", control: startInput }),
              createField({ id: "pln-end", label: "End date", control: endInput }),
              createField({ id: "pln-mins", label: "Daily minutes", control: minsInput }),
              el("div", { className: "form-field" }, createBtn),
            ),
          ),
        );
        return;
      }

      const plan = await api.getStudyPlan(activeSummary.id);
      const pct = plan.progress.total > 0 ? Math.round((plan.progress.completed / plan.progress.total) * 100) : 0;
      const barFill = el("div", { className: "mastery-bar__fill" });
      barFill.style.width = `${pct}%`;

      const adjustBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          onClick: async () => {
            setSubmitting(adjustBtn, true, "Adjusting…");
            try {
              await api.adjustStudyPlan(plan.id, isoToday());
              showToast("Pending tasks re-planned.", "success");
              await loadAndRender();
            } catch (err) {
              showToast(err.message, "error", err.requestId);
              setSubmitting(adjustBtn, false);
            }
          },
        },
        "Adjust from today",
      );

      const addTaskBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--primary btn--sm",
          onClick: () => openAddTaskModal(plan, topicsRes.items, loadAndRender),
        },
        "Add task",
      );

      const delPlanBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--danger btn--sm",
          onClick: async () => {
            try {
              await api.deleteStudyPlan(plan.id);
              showToast("Study plan deleted.", "success");
              await loadAndRender();
            } catch (err) {
              showToast(err.message, "error", err.requestId);
            }
          },
        },
        "Delete plan",
      );

      root.appendChild(
        el(
          "div",
          { className: "card upload-panel" },
          el(
            "div",
            { className: "page-header" },
            el(
              "div",
              {},
              el("strong", {}, plan.title),
              el(
                "div",
                { className: "course-card__meta" },
                el("span", {}, `${plan.start_date} → ${plan.end_date}`),
                el("span", {}, `${plan.progress.completed}/${plan.progress.total} completed (${pct}%)`),
              ),
            ),
            el("div", { className: "page-actions" }, addTaskBtn, adjustBtn, delPlanBtn),
          ),
          el("div", { className: "mastery-bar", role: "progressbar", "aria-valuenow": pct, "aria-valuemin": 0, "aria-valuemax": 100 }, barFill),
        ),
      );

      const list = el("div", { className: "material-list" });
      for (const task of plan.tasks) {
        const isDone = task.status === "completed";
        const toggleBtn = el(
          "button",
          {
            type: "button",
            className: isDone ? "btn btn--sm" : "btn btn--primary btn--sm",
            onClick: async () => {
              try {
                await api.updateStudyTask(task.id, { status: isDone ? "pending" : "completed" });
                await loadAndRender();
              } catch (err) {
                showToast(err.message, "error", err.requestId);
              }
            },
          },
          isDone ? "Reopen" : "Complete",
        );

        const delTaskBtn = el(
          "button",
          {
            type: "button",
            className: "btn btn--danger btn--sm",
            onClick: async () => {
              try {
                await api.deleteStudyTask(task.id);
                await loadAndRender();
              } catch (err) {
                showToast(err.message, "error", err.requestId);
              }
            },
          },
          "Delete",
        );

        list.appendChild(
          el(
            "div",
            { className: `material-row${isDone ? " is-completed-task" : ""}` },
            el(
              "div",
              {},
              el("strong", {}, task.title),
              el(
                "div",
                { className: "course-card__meta" },
                el("span", { className: isDone ? "badge badge--success" : "badge" }, task.status),
                el("span", { className: "badge" }, task.task_type),
                el("span", {}, task.due_date),
                el("span", {}, `${task.estimated_minutes} min`),
                el("span", { className: "badge" }, topicTitleById.get(task.topic_id) || "Topic"),
              ),
            ),
            el("div", { className: "page-actions" }, toggleBtn, delTaskBtn),
          ),
        );
      }
      root.appendChild(list);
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

import { api } from "../api.js";
import { setState } from "../state.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, countDisplayTopics, formatTopicCountLabel, refreshSidebarData, renderShell } from "../shell.js";
import { createField, setSubmitting } from "../ui/form.js";
import { attachHoldToConfirm } from "../ui/hold-confirm.js";
import { closeModal, openModal } from "../ui/modal.js";
import { formatLocalIsoDate, getWeekDates, isSessionOverdue, parseIsoDate } from "../ui/planner-calendar.js";
import { showToast } from "../ui/toast.js";

function isoToday() {
  return formatLocalIsoDate();
}

function daysUntilIso(targetIso, todayIso) {
  const diffMs = parseIsoDate(targetIso).getTime() - parseIsoDate(todayIso).getTime();
  return Math.round(diffMs / 86400000);
}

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
  const examDateInput = el("input", {
    id: "course-exam-date",
    className: "input",
    type: "date",
  });
  const timetablePreviewBox = el(
    "div",
    { className: "card card--info" },
    el("strong", {}, "Global Timetable Fit"),
    el("p", { className: "sp-source-item__meta" }, "Checking existing schedule and weekly study capacity…"),
  );
  const submitBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Add subject");

  Promise.all([
    api.getAvailability().catch(() => null),
    api.listGlobalSessions({ start_date: isoToday() }).catch(() => ({ items: [] })),
  ]).then(([avail, sessRes]) => {
    clearEl(timetablePreviewBox);
    timetablePreviewBox.appendChild(el("strong", {}, "Global Timetable Fit"));
    const existing = sessRes?.items || [];
    const dailyMax = avail?.preferences?.daily_max_minutes ?? 180;
    if (existing.length > 0) {
      const nextDays = [...new Set(existing.map((s) => s.session_date))].slice(0, 4).join(", ");
      timetablePreviewBox.appendChild(
        el(
          "p",
          { className: "sp-source-item__meta" },
          `You currently have ${existing.length} upcoming global session(s) (busy days: ${nextDays}; daily max ${dailyMax} min/day). After adding topics or PDFs, future sessions for this subject will interleave into open slots without overlapping existing sessions.`,
        ),
      );
    } else if (avail?.has_configured_availability) {
      timetablePreviewBox.appendChild(
        el(
          "p",
          { className: "sp-source-item__meta" },
          `Weekly availability is active (${avail.weekly_rules.length} weekly window(s), max ${dailyMax} min/day). After adding topics or PDFs, open Study Plan or Global Timetable to preview how sessions distribute.`,
        ),
      );
    } else {
      timetablePreviewBox.appendChild(
        el(
          "p",
          { className: "sp-source-item__meta" },
          "Configure your study availability in Global Timetable anytime to distribute future sessions across subjects.",
        ),
      );
    }
  });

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
            target_date: examDateInput.value || null,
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
    createField({ id: "course-exam-date", label: "Target exam date (optional)", control: examDateInput }),
    createField({ id: "course-desc", label: "Description (optional)", control: descInput }),
    timetablePreviewBox,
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
  attachHoldToConfirm(confirmBtn, {
    label: "Delete subject",
    durationMs: 2500,
    holdingPrefix: "Deleting",
    armedLabel: "Press Enter again to delete",
    busyLabel: "Deleting…",
    onConfirm: async () => {
      try {
        await api.deleteCourse(course.id);
        closeModal();
        showToast("Subject deleted.", "success");
        await refreshSidebarData();
        await onDeleted();
      } catch (err) {
        showToast(err.message, "error", err.requestId);
      }
    },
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
          el(
            "div",
            { className: "page-actions" },
            el("a", { href: "#/timetable", className: "btn btn--sm" }, "Global Timetable"),
            newBtn,
          ),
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

      // Aggregate real per-subject analytics, recommendations, availability, and unified global sessions
      const today = isoToday();
      const [perCourseSummaries, globalAllRes, avail] = await Promise.all([
        Promise.all(
          sortedCourses.map(async (c) => {
            const [overview, recs, topicsRes] = await Promise.all([
              api.getAnalyticsOverview(c.id).catch(() => null),
              api.listRecommendations(c.id, "active").catch(() => ({ items: [] })),
              api.listTopics(c.id, true).catch(() => null),
            ]);
            const displayTopicCount = topicsRes
              ? countDisplayTopics(topicsRes.items)
              : c.counts.topics;
            return {
              course: c,
              overview,
              topRec: (recs.items || [])[0] || null,
              displayTopicCount,
            };
          }),
        ),
        api.listGlobalSessions().catch(() => ({ items: [] })),
        api.getAvailability().catch(() => null),
      ]);
      const allGlobalSessions = globalAllRes.items || [];
      const todaySessions = allGlobalSessions
        .filter((s) => s.session_date === today)
        .sort((a, b) => String(a.start_time).localeCompare(String(b.start_time)));
      const todayDoneCount = todaySessions.filter((s) => s.status === "completed").length;
      const todayDoneMins = todaySessions
        .filter((s) => s.status === "completed")
        .reduce((sum, s) => sum + (s.duration_minutes || 0), 0);
      const todayPlannedMins = todaySessions.reduce((sum, s) => sum + (s.duration_minutes || 0), 0);
      const todayPct = todaySessions.length > 0 ? Math.round((todayDoneCount / todaySessions.length) * 100) : 0;

      const weekDates = getWeekDates(today);
      const weekStart = weekDates[0];
      const weekEnd = weekDates[6];
      const weekSessions = allGlobalSessions.filter((s) => s.session_date >= weekStart && s.session_date <= weekEnd);
      const weekDoneCount = weekSessions.filter((s) => s.status === "completed").length;
      const weekDoneMins = weekSessions
        .filter((s) => s.status === "completed")
        .reduce((sum, s) => sum + (s.duration_minutes || 0), 0);
      const weekPlannedMins = weekSessions.reduce((sum, s) => sum + (s.duration_minutes || 0), 0);

      const overdueSessions = allGlobalSessions
        .filter((s) => isSessionOverdue(s, today))
        .sort((a, b) => a.session_date.localeCompare(b.session_date));
      const pendingSessions = allGlobalSessions
        .filter((s) => s.status === "pending")
        .sort((a, b) =>
          a.session_date !== b.session_date
            ? a.session_date.localeCompare(b.session_date)
            : String(a.start_time).localeCompare(String(b.start_time)),
        );
      const nextSession =
        todaySessions.find((s) => s.status === "pending") ||
        pendingSessions.find((s) => s.session_date >= today) ||
        null;

      const upcomingExams = sortedCourses
        .filter((c) => c.target_date && c.target_date >= today)
        .sort((a, b) => String(a.target_date).localeCompare(String(b.target_date)));

      const seenRecKeys = new Set();
      const topRecs = perCourseSummaries
        .filter((s) => {
          if (!s.topRec) return false;
          const key = `${s.course.id}:${s.topRec.topic_id}:${s.topRec.rec_type}`;
          if (seenRecKeys.has(key)) return false;
          seenRecKeys.add(key);
          return true;
        })
        .slice(0, 3);
      const primaryRec = topRecs[0] || null;

      const weakTopics = [];
      for (const s of perCourseSummaries) {
        for (const wt of s.overview?.weak_topics || []) {
          weakTopics.push({ ...wt, course: s.course });
        }
      }
      weakTopics.sort((a, b) => (a.mastery ?? 1) - (b.mastery ?? 1));

      // Primary "What should I do today?" dashboard focal section
      const todayFill = el("div", { className: "mastery-bar__fill" });
      todayFill.style.width = `${todayPct}%`;

      const nextSessCardContent = nextSession
        ? [
            el("strong", {}, `${nextSession.title}`),
            el(
              "p",
              { className: "page-subtitle" },
              `${nextSession.session_date === today ? "Today" : nextSession.session_date} · ${String(nextSession.start_time).slice(0, 5)}–${String(nextSession.end_time).slice(0, 5)} (${nextSession.duration_minutes} min · ${nextSession.session_type})`,
            ),
            el(
              "div",
              { className: "page-actions mt-2" },
              el(
                "button",
                {
                  type: "button",
                  className: "btn btn--primary btn--sm",
                  onClick: async () => {
                    try {
                      await api.updateGlobalSession(nextSession.id, { status: "completed" });
                      showToast("Session completed.", "success");
                      await loadAndRender();
                    } catch (err) {
                      showToast(err.message, "error", err.requestId);
                    }
                  },
                },
                "Complete session",
              ),
              el("a", { href: `#/courses/${nextSession.course_id}/plan`, className: "btn btn--sm" }, "Open calendar"),
            ),
          ]
        : [
            el("p", { className: "page-subtitle" }, "No pending study session scheduled yet."),
            el("div", { className: "page-actions mt-2" }, el("a", { href: "#/timetable", className: "btn btn--sm" }, "Open Global Timetable")),
          ];

      const primaryRecCardContent = primaryRec
        ? [
            el("strong", {}, `${primaryRec.course.title}: ${primaryRec.topRec.topic_title}`),
            el("p", { className: "page-subtitle" }, primaryRec.topRec.explanation),
            el(
              "div",
              { className: "page-actions mt-2" },
              el("a", { href: `#/courses/${primaryRec.course.id}/recommendations`, className: "btn btn--primary btn--sm" }, primaryRec.topRec.action_label || "Start action"),
            ),
          ]
        : [
            el("p", { className: "page-subtitle" }, "Upload course materials or take a diagnostic quiz to get guided next actions."),
            sortedCourses[0]
              ? el("div", { className: "page-actions mt-2" }, el("a", { href: `#/courses/${sortedCourses[0].id}/materials`, className: "btn btn--sm" }, "Upload materials"))
              : null,
          ];

      const dailyBudget = avail?.preferences?.daily_max_minutes ?? 180;
      root.appendChild(
        el(
          "section",
          { className: "card today-focus-section", "aria-labelledby": "today-focus-heading" },
          el(
            "div",
            { className: "plan-day-group__header" },
            el("h2", { id: "today-focus-heading", className: "section-heading" }, "What should I do today?"),
            el(
              "div",
              { className: "course-card__meta" },
              el("span", { className: "badge badge--accent" }, `Week (${weekStart}–${weekEnd}): ${weekDoneCount}/${weekSessions.length} sessions · ${weekDoneMins}/${weekPlannedMins} min`),
              el("span", { className: "badge" }, `Daily budget: ${dailyBudget} min`),
            ),
          ),
          el(
            "div",
            { className: "today-progress-row" },
            el("span", { className: "stat-card__label" }, `Today's progress: ${todayDoneCount}/${todaySessions.length} sessions (${todayDoneMins}/${todayPlannedMins} min)`),
            el("div", { className: "mastery-bar", role: "progressbar", "aria-label": "Today's study progress", "aria-valuenow": todayPct, "aria-valuemin": 0, "aria-valuemax": 100 }, todayFill),
          ),
          el(
            "div",
            { className: "today-focus-grid" },
            el(
              "div",
              { className: "today-focus-card" },
              el("div", { className: "stat-card__label" }, "Next scheduled session"),
              ...nextSessCardContent,
            ),
            el(
              "div",
              { className: "today-focus-card" },
              el("div", { className: "stat-card__label" }, "Recommended next action"),
              ...primaryRecCardContent,
            ),
          ),
        ),
      );

      if (overdueSessions.length > 0 || upcomingExams.length > 0 || weakTopics.length > 0) {
        const attentionCards = [];
        if (overdueSessions.length > 0) {
          attentionCards.push(
            el(
              "div",
              { className: "card card--warn" },
              el("div", { className: "stat-card__label" }, `Overdue Sessions (${overdueSessions.length})`),
              ...overdueSessions.slice(0, 3).map((s) =>
                el(
                  "div",
                  { className: "course-card__meta mt-2" },
                  el("strong", {}, s.title),
                  el("span", { className: "badge badge--danger" }, s.session_date),
                  el("a", { href: `#/courses/${s.course_id}/plan`, className: "btn btn--sm" }, "Reschedule"),
                ),
              ),
            ),
          );
        }
        if (upcomingExams.length > 0) {
          attentionCards.push(
            el(
              "div",
              { className: "card" },
              el("div", { className: "stat-card__label" }, "Upcoming Exams"),
              ...upcomingExams.slice(0, 3).map((c) => {
                const daysLeft = daysUntilIso(c.target_date, today);
                return el(
                  "div",
                  { className: "course-card__meta mt-2" },
                  el("strong", {}, c.title),
                  el("span", { className: daysLeft <= 7 ? "badge badge--danger" : "badge badge--accent" }, `${daysLeft}d left · ${c.target_date}`),
                );
              }),
            ),
          );
        }
        if (weakTopics.length > 0) {
          attentionCards.push(
            el(
              "div",
              { className: "card" },
              el("div", { className: "stat-card__label" }, "Weak Topics Needing Revision"),
              ...weakTopics.slice(0, 3).map((wt) =>
                el(
                  "div",
                  { className: "course-card__meta mt-2" },
                  el("strong", {}, wt.title),
                  el("span", { className: "badge badge--warn" }, `${Math.round((wt.mastery || 0) * 100)}% mastery`),
                  el("a", { href: `#/courses/${wt.course.id}/recommendations`, className: "btn btn--sm" }, "Revise"),
                ),
              ),
            ),
          );
        }
        root.appendChild(el("section", { className: "attention-grid" }, ...attentionCards));
      }

      if (pendingSessions.length > 0) {
        const upcomingRows = pendingSessions.slice(0, 4).map((s) =>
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
                el("span", { className: "badge" }, s.course_title),
                el("span", { className: s.session_date < today ? "badge badge--danger" : "badge--warn badge" }, s.session_date < today ? `Overdue (${s.session_date})` : `${s.session_date} ${String(s.start_time).slice(0, 5)}–${String(s.end_time).slice(0, 5)}`),
                el("span", {}, `${s.duration_minutes} min`),
              ),
            ),
            el("a", { href: `#/courses/${s.course_id}/plan`, className: "btn btn--sm" }, "Open schedule"),
          ),
        );
        root.appendChild(
          el("section", { className: "analytics-section" }, el("h2", {}, "Upcoming Study Sessions"), el("div", { className: "material-list" }, ...upcomingRows)),
        );
      }

      if (topRecs.length > 0) {
        const recRows = topRecs.map(({ course, topRec }) =>
          el(
            "div",
            { className: "material-row" },
            el(
              "div",
              {},
              el("strong", {}, `${topRec.topic_title} · ${course.title}`),
              el("p", { className: "page-subtitle" }, topRec.explanation),
            ),
            el("a", { href: `#/courses/${course.id}/recommendations`, className: "btn btn--primary btn--sm" }, "View action"),
          ),
        );
        root.appendChild(
          el("section", { className: "analytics-section" }, el("h2", {}, "Recommended Next Actions"), el("div", { className: "material-list" }, ...recRows)),
        );
      }

      const totalAttempts = perCourseSummaries.reduce(
        (sum, s) => sum + (s.overview?.attempts_total || 0),
        0,
      );
      const totalAnswered = perCourseSummaries.reduce(
        (sum, s) => sum + (s.overview?.questions_answered || 0),
        0,
      );
      const totalReadyMats = sortedCourses.reduce((sum, c) => sum + (c.counts?.ready_materials || 0), 0);
      const overdueCount = overdueSessions.length;
      const dueTodayCount = pendingSessions.filter((s) => s.session_date === today).length;
      const lastActivityIso = perCourseSummaries
        .map((s) => s.overview?.last_activity_at)
        .filter(Boolean)
        .sort()
        .pop();

      root.appendChild(
        el(
          "div",
          { className: "stats-row stats-row--compact" },
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Active Subjects"), el("div", { className: "stat-card__value tabular-nums" }, String(sortedCourses.length))),
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Ready Materials"), el("div", { className: "stat-card__value tabular-nums" }, String(totalReadyMats))),
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Pending Study Sessions"), el("div", { className: "stat-card__value tabular-nums" }, String(pendingSessions.length)), overdueCount > 0 || dueTodayCount > 0 ? el("div", { className: "sp-source-item__meta" }, `${overdueCount} overdue · ${dueTodayCount} due today`) : null),
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Quiz Attempts"), el("div", { className: "stat-card__value tabular-nums" }, String(totalAttempts)), totalAnswered > 0 ? el("div", { className: "sp-source-item__meta" }, `${totalAnswered} answered${lastActivityIso ? ` · Last ${String(lastActivityIso).slice(0, 10)}` : ""}`) : null),
        ),
      );

      const topicCountByCourseId = new Map(
        perCourseSummaries.map((s) => [s.course.id, s.displayTopicCount]),
      );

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
              el("span", {}, formatTopicCountLabel(topicCountByCourseId.get(course.id) ?? course.counts.topics)),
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

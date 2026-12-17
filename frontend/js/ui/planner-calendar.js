import { api } from "../api.js";
import { filterDisplayTopics, flattenTopics } from "../shell.js";
import { clearEl, el } from "../sanitize.js";
import { setSubmitting } from "./form.js";
import { attachHoldToConfirm } from "./hold-confirm.js";
import { closeModal, openModal } from "./modal.js";
import { showToast } from "./toast.js";

const WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const WEEKDAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const MONTH_NAMES = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

/** Return local calendar date formatted as YYYY-MM-DD (timezone-aware, never UTC-shifted). */
export function formatLocalIsoDate(dateObj = new Date()) {
  const y = dateObj.getFullYear();
  const m = String(dateObj.getMonth() + 1).padStart(2, "0");
  const d = String(dateObj.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function getBrowserTimeZone() {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "Local";
  } catch {
    return "Local";
  }
}

export function parseIsoDate(iso) {
  const [y, m, d] = String(iso || "")
    .split("-")
    .map((n) => Number(n));
  return new Date(y, (m || 1) - 1, d || 1);
}

export function addDaysIso(iso, deltaDays) {
  const d = parseIsoDate(iso);
  d.setDate(d.getDate() + deltaDays);
  return formatLocalIsoDate(d);
}

export function addMonthsIso(iso, deltaMonths) {
  const src = parseIsoDate(iso);
  const day = src.getDate();
  const target = new Date(src.getFullYear(), src.getMonth() + deltaMonths, 1);
  const daysInTargetMonth = new Date(target.getFullYear(), target.getMonth() + 1, 0).getDate();
  target.setDate(Math.min(day, daysInTargetMonth));
  return formatLocalIsoDate(target);
}

export function isLeapYear(year) {
  return (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
}

export function daysInMonth(year, monthIndexZeroBased) {
  return new Date(year, monthIndexZeroBased + 1, 0).getDate();
}

/** Convert JS Date.getDay() (0=Sun..6=Sat) to ISO weekday (0=Mon..6=Sun). */
export function isoWeekdayIndex(dateObj) {
  return (dateObj.getDay() + 6) % 7;
}

export function getMondayIso(anchorIso) {
  const d = parseIsoDate(anchorIso);
  const offset = isoWeekdayIndex(d);
  d.setDate(d.getDate() - offset);
  return formatLocalIsoDate(d);
}

/** Return 7 consecutive ISO dates from Monday through Sunday for anchorIso's week. */
export function getWeekDates(anchorIso) {
  const mon = getMondayIso(anchorIso);
  const out = [];
  for (let i = 0; i < 7; i += 1) {
    out.push(addDaysIso(mon, i));
  }
  return out;
}

/**
 * Return Monday-to-Sunday padded cells for anchorIso's calendar month.
 * Respects exact month boundaries and leap years (28 vs 29 days in Feb).
 */
export function getMonthGridDates(anchorIso) {
  const d = parseIsoDate(anchorIso);
  const year = d.getFullYear();
  const month = d.getMonth();
  const firstOfMonth = new Date(year, month, 1);
  const totalDays = daysInMonth(year, month);
  const leading = isoWeekdayIndex(firstOfMonth);
  const totalCells = Math.ceil((leading + totalDays) / 7) * 7;
  const gridStart = new Date(year, month, 1 - leading);

  const cells = [];
  for (let i = 0; i < totalCells; i += 1) {
    const cur = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + i);
    cells.push({
      iso: formatLocalIsoDate(cur),
      dayNumber: cur.getDate(),
      inMonth: cur.getMonth() === month,
      weekdayIndex: isoWeekdayIndex(cur),
    });
  }
  return cells;
}

export function fmtTime(t) {
  return String(t || "").slice(0, 5);
}

export function timeToMinutes(t) {
  const parts = String(t || "00:00").split(":");
  return Number(parts[0] || 0) * 60 + Number(parts[1] || 0);
}

export function minutesToTimeInput(mins) {
  const clamped = Math.max(0, Math.min(23 * 60 + 59, mins));
  const h = String(Math.floor(clamped / 60)).padStart(2, "0");
  const m = String(clamped % 60).padStart(2, "0");
  return `${h}:${m}`;
}

export function isSessionOverdue(session, todayIso = formatLocalIsoDate(), nowMinutes = null) {
  if (!session || session.status !== "pending") return false;
  if (session.session_date < todayIso) return true;
  if (session.session_date > todayIso) return false;
  if (nowMinutes === null) {
    const now = new Date();
    nowMinutes = now.getHours() * 60 + now.getMinutes();
  }
  return timeToMinutes(session.end_time) <= nowMinutes;
}

/** Detect overlapping session pairs on identical dates; returns { conflictIds: Set, pairs: [] }. */
export function detectSessionConflicts(sessions) {
  const byDate = new Map();
  for (const s of sessions || []) {
    if (!byDate.has(s.session_date)) byDate.set(s.session_date, []);
    byDate.get(s.session_date).push(s);
  }
  const conflictIds = new Set();
  const pairs = [];
  for (const [dateStr, dayList] of byDate.entries()) {
    const ordered = [...dayList].sort((a, b) => timeToMinutes(a.start_time) - timeToMinutes(b.start_time));
    for (let i = 0; i < ordered.length; i += 1) {
      const a = ordered[i];
      const aEnd = timeToMinutes(a.end_time);
      for (let j = i + 1; j < ordered.length; j += 1) {
        const b = ordered[j];
        const bStart = timeToMinutes(b.start_time);
        if (bStart < aEnd) {
          conflictIds.add(a.id);
          conflictIds.add(b.id);
          pairs.push({ date: dateStr, a, b });
        } else {
          break;
        }
      }
    }
  }
  return { conflictIds, pairs };
}

/** True when Mon-Sat (0..5) all have rules and Sunday (6) has none. */
export function isMonSatConfiguredOnly(avail) {
  const rules = avail?.weekly_rules || [];
  if (rules.length === 0) return false;
  const days = new Set(rules.map((r) => Number(r.weekday)));
  return days.has(5) && !days.has(6) && [0, 1, 2, 3, 4].some((d) => days.has(d));
}

/** Find next non-overlapping free [date, startHHMM, endHHMM] slot in user availability for recommendations/manual tasks. */
export function findNextFreeGlobalSlot({
  avail,
  existingSessions = [],
  startIso = formatLocalIsoDate(),
  horizonDays = 21,
  durationMinutes = 30,
}) {
  const rulesByDay = new Map();
  for (const r of avail?.weekly_rules || []) {
    const wd = Number(r.weekday);
    if (!rulesByDay.has(wd)) rulesByDay.set(wd, []);
    rulesByDay.get(wd).push([timeToMinutes(r.start_time), timeToMinutes(r.end_time)]);
  }
  const excByDate = new Map();
  for (const ex of avail?.exceptions || []) {
    if (!excByDate.has(ex.exception_date)) excByDate.set(ex.exception_date, []);
    excByDate.get(ex.exception_date).push(ex);
  }
  const occByDate = new Map();
  for (const s of existingSessions) {
    if (!occByDate.has(s.session_date)) occByDate.set(s.session_date, []);
    occByDate.get(s.session_date).push([timeToMinutes(s.start_time), timeToMinutes(s.end_time)]);
  }
  const breakMins = avail?.preferences?.break_minutes ?? 10;

  for (let offset = 0; offset <= horizonDays; offset += 1) {
    const dIso = addDaysIso(startIso, offset);
    const excs = excByDate.get(dIso) || [];
    if (excs.some((e) => e.kind === "unavailable_day")) continue;

    const wd = isoWeekdayIndex(parseIsoDate(dIso));
    const base = [...(rulesByDay.get(wd) || [])];
    for (const ex of excs) {
      if (ex.kind === "free_block" && ex.start_time && ex.end_time) {
        base.push([timeToMinutes(ex.start_time), timeToMinutes(ex.end_time)]);
      }
    }
    base.sort((a, b) => a[0] - b[0]);
    const occupied = [...(occByDate.get(dIso) || [])];
    for (const ex of excs) {
      if (ex.kind === "busy_block" && ex.start_time && ex.end_time) {
        occupied.push([timeToMinutes(ex.start_time), timeToMinutes(ex.end_time)]);
      }
    }

    for (const [winStart, winEnd] of base) {
      let cursor = winStart;
      const dayOcc = occupied
        .filter(([os, oe]) => oe > winStart && os < winEnd)
        .sort((a, b) => a[0] - b[0]);
      for (const [os, oe] of dayOcc) {
        if (os - cursor >= durationMinutes) {
          return {
            session_date: dIso,
            start_time: minutesToTimeInput(cursor),
            end_time: minutesToTimeInput(cursor + durationMinutes),
          };
        }
        cursor = Math.max(cursor, oe + breakMins);
      }
      if (winEnd - cursor >= durationMinutes) {
        return {
          session_date: dIso,
          start_time: minutesToTimeInput(cursor),
          end_time: minutesToTimeInput(cursor + durationMinutes),
        };
      }
    }
  }

  // Fallback if availability is unconfigured or packed: pick next free evening hour outside occupied slots
  for (let offset = 0; offset <= horizonDays; offset += 1) {
    const dIso = addDaysIso(startIso, offset);
    const dayOcc = (occByDate.get(dIso) || []).sort((a, b) => a[0] - b[0]);
    let cursor = 18 * 60;
    const limit = 22 * 60;
    for (const [os, oe] of dayOcc) {
      if (os - cursor >= durationMinutes) break;
      if (oe > cursor) cursor = Math.max(cursor, oe + 10);
    }
    if (cursor + durationMinutes <= limit) {
      return {
        session_date: dIso,
        start_time: minutesToTimeInput(cursor),
        end_time: minutesToTimeInput(cursor + durationMinutes),
      };
    }
  }
  return {
    session_date: startIso,
    start_time: "18:00",
    end_time: minutesToTimeInput(18 * 60 + durationMinutes),
  };
}

function subjectColorIndex(courseId, courseIdsOrder) {
  const idx = courseIdsOrder.indexOf(courseId);
  if (idx >= 0) return idx % 6;
  let hash = 0;
  const s = String(courseId || "");
  for (let i = 0; i < s.length; i += 1) {
    hash = (hash * 31 + s.charCodeAt(i)) | 0;
  }
  return Math.abs(hash) % 6;
}

function formField(label, control, id = "") {
  return el(
    "div",
    { className: "form-field" },
    el("label", { for: id || undefined }, label),
    control,
  );
}

function sessionTypeBadgeClass(sType) {
  if (sType === "learning") return "badge badge--accent";
  if (sType === "revision") return "badge badge--warning";
  if (sType === "practice" || sType === "assessment") return "badge badge--success";
  return "badge";
}

function sessionStatusBadge(session, todayIso) {
  if (session.status === "completed") return { label: "completed", className: "badge badge--success" };
  if (session.status === "skipped") return { label: "skipped", className: "badge" };
  if (isSessionOverdue(session, todayIso)) return { label: "overdue", className: "badge badge--danger" };
  return { label: "pending", className: "badge" };
}

function formatCalendarPeriodLabel(viewMode, anchorIso) {
  const d = parseIsoDate(anchorIso);
  if (viewMode === "day") {
    return `${WEEKDAY_NAMES[isoWeekdayIndex(d)]}, ${MONTH_NAMES[d.getMonth()]} ${d.getDate()}, ${d.getFullYear()}`;
  }
  if (viewMode === "week") {
    const days = getWeekDates(anchorIso);
    const first = parseIsoDate(days[0]);
    const last = parseIsoDate(days[6]);
    return `${WEEKDAY_SHORT[0]} ${MONTH_NAMES[first.getMonth()].slice(0, 3)} ${first.getDate()} – ${WEEKDAY_SHORT[6]} ${MONTH_NAMES[last.getMonth()].slice(0, 3)} ${last.getDate()}, ${last.getFullYear()}`;
  }
  return `${MONTH_NAMES[d.getMonth()]} ${d.getFullYear()}`;
}

export function openAdjustPreviewModal({
  todayIso,
  endIso,
  courseIds = null,
  heading = "Preview Proposed Schedule Adjustment",
  reasonText = "",
  onApplied,
  onShowUnscheduled,
}) {
  const loadingBox = el("div", { className: "stack-md" }, el("p", {}, "Calculating updated timetable from today while preserving completed and historical records…"));
  openModal({
    title: heading,
    wide: true,
    content: loadingBox,
  });

  api
    .adjustGlobalTimetable({
      start_date: todayIso,
      end_date: endIso,
      course_ids: courseIds && courseIds.length > 0 ? courseIds : undefined,
      preview: true,
    })
    .then((preview) => {
      clearEl(loadingBox);
      if (reasonText) {
        loadingBox.appendChild(el("p", { className: "page-subtitle" }, reasonText));
      }
      loadingBox.appendChild(el("p", {}, preview.explanation));
      loadingBox.appendChild(
        el(
          "div",
          { className: "course-card__meta" },
          el("span", { className: "badge badge--success" }, `Preserved completed: ${preview.preserved_completed_count}`),
          el("span", { className: "badge" }, `Pending replaced: ${preview.removed_future_count}`),
          el("span", { className: "badge badge--accent" }, `Proposed new sessions: ${preview.added_sessions_count}`),
        ),
      );

      if (preview.unscheduled && preview.unscheduled.length > 0) {
        const warnBox = el(
          "div",
          { className: "card card--warn" },
          el("strong", {}, "Topics that cannot fit in the configured window:"),
          el(
            "ul",
            { className: "rec-list mt-2" },
            ...preview.unscheduled.map((u) =>
              el("li", {}, `${u.course_title} · ${u.topic_title} (${u.remaining_minutes}m): ${u.reason}`),
            ),
          ),
        );
        loadingBox.appendChild(warnBox);
      }

      if (preview.sessions && preview.sessions.length > 0) {
        const previewRows = preview.sessions.slice(0, 12).map((ps) =>
          el(
            "div",
            { className: "material-row" },
            el(
              "div",
              {},
              el("strong", {}, `${ps.session_date} ${fmtTime(ps.start_time)}–${fmtTime(ps.end_time)}`),
              el("div", { className: "sp-source-item__meta" }, `${ps.course_title} · ${ps.topic_title} (${ps.session_type}, ${ps.duration_minutes}m)`),
            ),
            el("span", { className: sessionTypeBadgeClass(ps.session_type) }, ps.session_type),
          ),
        );
        if (preview.sessions.length > 12) {
          previewRows.push(el("p", { className: "page-subtitle" }, `+ ${preview.sessions.length - 12} more proposed sessions`));
        }
        loadingBox.appendChild(el("div", { className: "material-list" }, ...previewRows));
      }

      const confirmBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--primary",
          onClick: async () => {
            setSubmitting(confirmBtn, true, "Applying…");
            try {
              const applied = await api.adjustGlobalTimetable({
                start_date: todayIso,
                end_date: endIso,
                course_ids: courseIds && courseIds.length > 0 ? courseIds : undefined,
                preview: false,
              });
              closeModal();
              if (onShowUnscheduled) onShowUnscheduled(applied.unscheduled || []);
              showToast(`Schedule updated: ${applied.added_sessions_count} session(s) scheduled.`, "success");
              if (onApplied) await onApplied();
            } catch (err) {
              showToast(err.message, "error", err.requestId);
              setSubmitting(confirmBtn, false);
            }
          },
        },
        "Confirm & apply changes",
      );
      loadingBox.appendChild(
        el(
          "div",
          { className: "modal__footer" },
          el("button", { type: "button", className: "btn", onClick: closeModal }, "Keep current schedule"),
          confirmBtn,
        ),
      );
    })
    .catch((err) => {
      clearEl(loadingBox);
      loadingBox.appendChild(
        el(
          "div",
          { className: "stack-md" },
          el("p", { className: "field-error" }, err.message || "Could not preview schedule adjustment."),
          el("div", { className: "modal__footer" }, el("button", { type: "button", className: "btn", onClick: closeModal }, "Close")),
        ),
      );
    });
}

export function openAvailabilityModal(avail, { hasSessions = false, todayIso = formatLocalIsoDate(), onSaved, onShowUnscheduled } = {}) {
  const prefs = avail?.preferences || {
    preferred_session_minutes: 45,
    min_session_minutes: 20,
    max_session_minutes: 90,
    break_minutes: 10,
    daily_max_minutes: 180,
  };
  const dailyBudgetInput = el("input", { id: "av-daily", type: "number", min: 30, max: 720, value: String(prefs.daily_max_minutes) });
  const prefSessInput = el("input", { id: "av-pref", type: "number", min: 15, max: 180, value: String(prefs.preferred_session_minutes) });
  const breakInput = el("input", { id: "av-break", type: "number", min: 0, max: 60, value: String(prefs.break_minutes) });

  const byDay = new Map();
  for (const r of avail?.weekly_rules || []) {
    if (!byDay.has(r.weekday)) byDay.set(r.weekday, r);
  }

  const dayRows = WEEKDAY_NAMES.map((dayName, wd) => {
    const existing = byDay.get(wd);
    const enabled = el("input", { type: "checkbox", id: `av-day-${wd}`, checked: Boolean(existing) });
    const startIn = el("input", { type: "time", id: `av-s-${wd}`, value: existing ? fmtTime(existing.start_time) : "18:00" });
    const endIn = el("input", { type: "time", id: `av-e-${wd}`, value: existing ? fmtTime(existing.end_time) : "20:00" });
    return {
      wd,
      enabled,
      startIn,
      endIn,
      node: el(
        "div",
        { className: "material-row" },
        el("label", { for: `av-day-${wd}`, className: "checkbox-inline" }, enabled, dayName),
        el("div", { className: "page-actions" }, startIn, el("span", {}, "to"), endIn),
      ),
    };
  });

  const excDate = el("input", { id: "exc-date", type: "date", value: todayIso });
  const excKind = el(
    "select",
    { id: "exc-kind", name: "exception_kind" },
    el("option", { value: "unavailable_day" }, "Unavailable whole day"),
    el("option", { value: "busy_block" }, "Busy time block"),
    el("option", { value: "free_block" }, "Extra free time block"),
  );
  const excStart = el("input", { id: "exc-start", type: "time", value: "18:00" });
  const excEnd = el("input", { id: "exc-end", type: "time", value: "20:00" });
  const excReason = el("input", { id: "exc-reason", type: "text", placeholder: "e.g., Lab or appointment" });

  const excList = el("div", { className: "material-list mt-2" });
  const renderExcs = (list) => {
    clearEl(excList);
    if (!list || list.length === 0) {
      excList.appendChild(el("p", { className: "page-subtitle" }, "No date-specific exceptions added."));
      return;
    }
    for (const ex of list) {
      excList.appendChild(
        el(
          "div",
          { className: "material-row" },
          el(
            "div",
            {},
            el("strong", {}, ex.exception_date),
            el(
              "span",
              { className: "sp-source-item__meta" },
              ` · ${ex.kind}${ex.start_time ? ` (${fmtTime(ex.start_time)}–${fmtTime(ex.end_time)})` : ""}${ex.reason ? ` — ${ex.reason}` : ""}`,
            ),
          ),
          el(
            "button",
            {
              type: "button",
              className: "btn btn--danger btn--sm",
              onClick: async () => {
                try {
                  await api.deleteAvailabilityException(ex.id);
                  const fresh = await api.getAvailability();
                  renderExcs(fresh.exceptions);
                  showToast("Exception removed.", "success");
                  if (onSaved) await onSaved();
                } catch (err) {
                  showToast(err.message, "error", err.requestId);
                }
              },
            },
            "Remove",
          ),
        ),
      );
    }
  };
  renderExcs(avail?.exceptions || []);

  const addExcBtn = el(
    "button",
    {
      type: "button",
      className: "btn btn--sm",
      onClick: async () => {
        setSubmitting(addExcBtn, true, "Adding…");
        try {
          await api.addAvailabilityException({
            exception_date: excDate.value,
            kind: excKind.value,
            start_time: excKind.value === "unavailable_day" ? null : `${excStart.value}:00`,
            end_time: excKind.value === "unavailable_day" ? null : `${excEnd.value}:00`,
            reason: excReason.value.trim() || null,
          });
          const fresh = await api.getAvailability();
          renderExcs(fresh.exceptions);
          showToast("Date exception added.", "success");
        } catch (err) {
          showToast(err.message, "error", err.requestId);
        } finally {
          setSubmitting(addExcBtn, false);
        }
      },
    },
    "Add exception",
  );

  const saveBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Save availability");
  const form = el(
    "form",
    { className: "stack-md" },
    el(
      "div",
      { className: "grid-2" },
      formField("Daily max study minutes", dailyBudgetInput, "av-daily"),
      formField("Preferred session (minutes)", prefSessInput, "av-pref"),
      formField("Break between sessions (min)", breakInput, "av-break"),
    ),
    el("strong", {}, "Recurring weekly study windows (Monday–Sunday)"),
    el("div", { className: "material-list" }, ...dayRows.map((d) => d.node)),
    el("strong", {}, "Date-specific exceptions"),
    el(
      "div",
      { className: "grid-2" },
      formField("Date", excDate, "exc-date"),
      formField("Kind", excKind, "exc-kind"),
      formField("From", excStart, "exc-start"),
      formField("To", excEnd, "exc-end"),
    ),
    formField("Reason (optional)", excReason, "exc-reason"),
    el("div", { className: "page-actions" }, addExcBtn),
    excList,
    el(
      "div",
      { className: "modal__footer" },
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      saveBtn,
    ),
  );

  form.addEventListener("submit", async (evt) => {
    evt.preventDefault();
    setSubmitting(saveBtn, true, "Saving…");
    try {
      const prefVal = Number(prefSessInput.value) || 45;
      await api.updatePlannerPreferences({
        daily_max_minutes: Number(dailyBudgetInput.value) || 180,
        preferred_session_minutes: prefVal,
        min_session_minutes: Math.min(20, prefVal),
        max_session_minutes: Math.max(90, prefVal),
        break_minutes: Number(breakInput.value) || 10,
      });
      const rules = dayRows
        .filter((d) => d.enabled.checked)
        .map((d) => ({
          weekday: d.wd,
          start_time: `${d.startIn.value}:00`,
          end_time: `${d.endIn.value}:00`,
        }));
      await api.replaceWeeklyRules(rules);
      closeModal();
      showToast("Study availability saved.", "success");
      if (onSaved) await onSaved();
      if (hasSessions) {
        openAdjustPreviewModal({
          todayIso,
          endIso: addDaysIso(todayIso, 21),
          heading: "Preview Rescheduling After Availability Update",
          reasonText: "Your study availability changed. Review how future pending sessions would adjust before confirming.",
          onApplied: onSaved,
          onShowUnscheduled,
        });
      }
    } catch (err) {
      showToast(err.message, "error", err.requestId);
      setSubmitting(saveBtn, false);
    }
  });

  openModal({ title: "Configure Study Availability", content: form, wide: true });
}

function openSessionEditModal(sess, topicsForCourse, onSaved) {
  const titleIn = el("input", { id: "edit-s-title", type: "text", required: true, value: sess.title });
  const dateIn = el("input", { id: "edit-s-date", type: "date", required: true, value: sess.session_date });
  const startIn = el("input", { id: "edit-s-start", type: "time", required: true, value: fmtTime(sess.start_time) });
  const endIn = el("input", { id: "edit-s-end", type: "time", required: true, value: fmtTime(sess.end_time) });
  const typeIn = el(
    "select",
    { id: "edit-s-type", name: "session_type" },
    ...["learning", "practice", "revision", "assessment"].map((st) =>
      el("option", { value: st, selected: sess.session_type === st }, st),
    ),
  );
  const purposeIn = el("textarea", { id: "edit-s-purpose", rows: 2 }, sess.purpose || "");
  const topicIn = el(
    "select",
    { id: "edit-s-topic", name: "topic_id" },
    ...(topicsForCourse || []).map((t) =>
      el("option", { value: t.id, selected: t.id === sess.topic_id }, t.title),
    ),
  );

  const saveBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Save session");
  const form = el(
    "form",
    { className: "stack-md" },
    formField("Title", titleIn, "edit-s-title"),
    (topicsForCourse || []).length > 0 ? formField("Topic", topicIn, "edit-s-topic") : null,
    el(
      "div",
      { className: "grid-2" },
      formField("Date", dateIn, "edit-s-date"),
      formField("Session type", typeIn, "edit-s-type"),
      formField("Start time", startIn, "edit-s-start"),
      formField("End time", endIn, "edit-s-end"),
    ),
    formField("Notes / purpose", purposeIn, "edit-s-purpose"),
    el(
      "div",
      { className: "modal__footer" },
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      saveBtn,
    ),
  );

  form.addEventListener("submit", async (evt) => {
    evt.preventDefault();
    setSubmitting(saveBtn, true, "Saving…");
    try {
      await api.updateGlobalSession(sess.id, {
        title: titleIn.value.trim(),
        topic_id: topicIn.value || undefined,
        session_date: dateIn.value,
        start_time: `${startIn.value}:00`,
        end_time: `${endIn.value}:00`,
        session_type: typeIn.value,
        purpose: purposeIn.value.trim() || null,
      });
      closeModal();
      showToast("Session updated.", "success");
      await onSaved();
    } catch (err) {
      showToast(err.message, "error", err.requestId);
      setSubmitting(saveBtn, false);
    }
  });
  openModal({ title: "Edit / Reschedule Study Session", content: form });
}

function openManualSessionModal(courses, fixedCourseId, defaultDate, onSaved) {
  if (!courses || courses.length === 0) {
    showToast("Create a subject first.", "info");
    return;
  }
  const initialCourseId = fixedCourseId || courses[0].id;
  const courseSel = el(
    "select",
    { id: "man-course", name: "course_id", disabled: Boolean(fixedCourseId) },
    ...courses.map((c) => el("option", { value: c.id, selected: c.id === initialCourseId }, c.title)),
  );
  const topicSel = el("select", { id: "man-topic", name: "topic_id" });
  const dateIn = el("input", { id: "man-date", type: "date", required: true, value: defaultDate || formatLocalIsoDate() });
  const startIn = el("input", { id: "man-start", type: "time", required: true, value: "18:00" });
  const endIn = el("input", { id: "man-end", type: "time", required: true, value: "18:45" });
  const typeSel = el(
    "select",
    { id: "man-type", name: "session_type" },
    el("option", { value: "learning" }, "learning"),
    el("option", { value: "practice" }, "practice"),
    el("option", { value: "revision" }, "revision"),
    el("option", { value: "assessment" }, "assessment"),
  );
  const titleIn = el("input", { id: "man-title", type: "text", required: true, placeholder: "Focused study block" });
  const purposeIn = el("input", { id: "man-purpose", type: "text", placeholder: "Optional goal for this session" });

  const loadTopics = async (cid) => {
    clearEl(topicSel);
    const res = await api.listTopics(cid, true).catch(() => ({ items: [] }));
    const topics = flattenTopics(filterDisplayTopics(res.items));
    for (const t of topics) {
      topicSel.appendChild(el("option", { value: t.id }, t.title));
    }
    if (topics.length === 0) {
      topicSel.appendChild(el("option", { value: "" }, "No topics in subject"));
    }
  };
  courseSel.addEventListener("change", () => loadTopics(courseSel.value));
  loadTopics(courseSel.value);

  const validationErrorEl = el("p", { className: "form-error", hidden: true });
  const saveBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Schedule session");
  const form = el(
    "form",
    { className: "stack-md" },
    el(
      "div",
      { className: "grid-2" },
      formField("Subject", courseSel, "man-course"),
      formField("Topic", topicSel, "man-topic"),
    ),
    formField("Title", titleIn, "man-title"),
    el(
      "div",
      { className: "grid-2" },
      formField("Date", dateIn, "man-date"),
      formField("Type", typeSel, "man-type"),
      formField("Start time", startIn, "man-start"),
      formField("End time", endIn, "man-end"),
    ),
    formField("Purpose (optional)", purposeIn, "man-purpose"),
    validationErrorEl,
    el(
      "div",
      { className: "modal__footer" },
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      saveBtn,
    ),
  );

  const clearValidation = () => {
    validationErrorEl.hidden = true;
    validationErrorEl.textContent = "";
    endIn.removeAttribute("aria-invalid");
    topicSel.removeAttribute("aria-invalid");
  };
  topicSel.addEventListener("change", clearValidation);
  startIn.addEventListener("change", clearValidation);
  endIn.addEventListener("change", clearValidation);

  form.addEventListener("submit", async (evt) => {
    evt.preventDefault();
    clearValidation();
    if (!topicSel.value) {
      topicSel.setAttribute("aria-invalid", "true");
      validationErrorEl.textContent = "Add a topic to this subject first.";
      validationErrorEl.hidden = false;
      showToast("Add a topic to this subject first.", "error");
      return;
    }
    if (timeToMinutes(endIn.value) <= timeToMinutes(startIn.value)) {
      endIn.setAttribute("aria-invalid", "true");
      validationErrorEl.textContent = "End time must be after start time.";
      validationErrorEl.hidden = false;
      return;
    }
    setSubmitting(saveBtn, true, "Saving…");
    try {
      await api.createGlobalSession({
        course_id: fixedCourseId || courseSel.value,
        topic_id: topicSel.value,
        session_date: dateIn.value,
        start_time: `${startIn.value}:00`,
        end_time: `${endIn.value}:00`,
        session_type: typeSel.value,
        title: titleIn.value.trim(),
        purpose: purposeIn.value.trim() || null,
      });
      closeModal();
      showToast("Study session scheduled.", "success");
      await onSaved();
    } catch (err) {
      validationErrorEl.textContent = err.message;
      validationErrorEl.hidden = false;
      showToast(err.message, "error", err.requestId);
      setSubmitting(saveBtn, false);
    }
  });
  openModal({ title: "Schedule Study Session", content: form });
}

function openGenerateScheduleModal({ fixedCourseId, courses, todayIso, onGenerated, onShowUnscheduled }) {
  const startIn = el("input", { id: "gen-start", type: "date", required: true, value: todayIso });
  const endIn = el("input", { id: "gen-end", type: "date", required: true, value: addDaysIso(todayIso, 20) });
  const scopeSelect = fixedCourseId
    ? el("input", { id: "gen-scope", type: "text", disabled: true, value: (courses.find((c) => c.id === fixedCourseId)?.title) || "Current subject" })
    : el(
        "select",
        { id: "gen-scope", name: "scope_course_id" },
        el("option", { value: "" }, "All active subjects"),
        ...courses.map((c) => el("option", { value: c.id }, c.title)),
      );
  const replaceChk = el("input", { id: "gen-replace", type: "checkbox", checked: true });

  const genBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Generate & apply");
  const form = el(
    "form",
    { className: "stack-md" },
    el(
      "p",
      { className: "page-subtitle" },
      "Generates non-overlapping sessions inside your weekly availability and date exceptions, prioritizing exam dates, topic prerequisites, mastery gaps, and complexity.",
    ),
    formField("Scope", scopeSelect, "gen-scope"),
    el(
      "div",
      { className: "grid-2" },
      formField("Start date", startIn, "gen-start"),
      formField("End date", endIn, "gen-end"),
    ),
    el("label", { for: "gen-replace", className: "checkbox-inline" }, replaceChk, "Replace eligible future pending generated sessions (completed & manual sessions are always kept)"),
    el(
      "div",
      { className: "modal__footer" },
      el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
      genBtn,
    ),
  );

  form.addEventListener("submit", async (evt) => {
    evt.preventDefault();
    setSubmitting(genBtn, true, "Scheduling…");
    try {
      const selectedCid = fixedCourseId || scopeSelect.value;
      const res = await api.generateGlobalTimetable({
        start_date: startIn.value,
        end_date: endIn.value,
        course_ids: selectedCid ? [selectedCid] : null,
        replace_future_generated: replaceChk.checked,
      });
      closeModal();
      if (onShowUnscheduled) onShowUnscheduled(res.unscheduled || []);
      showToast(res.explanation, "success");
      await onGenerated();
    } catch (err) {
      showToast(err.message, "error", err.requestId);
      setSubmitting(genBtn, false);
    }
  });

  openModal({
    title: fixedCourseId ? "Schedule Subject Into Global Timetable" : "Generate Global Timetable",
    content: form,
  });
}

function abbreviateSubject(course, fallbackTitle) {
  if (course?.code && String(course.code).trim()) {
    return String(course.code).trim().slice(0, 12);
  }
  const cleanTitle = String(course?.title || fallbackTitle || "Subject").replace(/\s*\([^)]*\)\s*/g, " ").trim();
  const words = cleanTitle.split(/\s+/).filter(Boolean);
  if (words.length >= 2) {
    return words.map((w) => w[0].toUpperCase()).join("").slice(0, 5);
  }
  return (words[0] || "Subj").slice(0, 10);
}

function renderSessionActions(session, courseTopicsCache, loadAndRender, { compact = false } = {}) {
  const onStatusChange = async (newStatus, msg, toastKind = "success") => {
    try {
      await api.updateGlobalSession(session.id, { status: newStatus });
      showToast(msg, toastKind);
      await loadAndRender();
    } catch (err) {
      showToast(err.message, "error", err.requestId);
    }
  };

  const onEdit = async () => {
    let topics = courseTopicsCache.get(session.course_id);
    if (!topics) {
      const tRes = await api.listTopics(session.course_id, true).catch(() => ({ items: [] }));
      topics = flattenTopics(filterDisplayTopics(tRes.items));
      courseTopicsCache.set(session.course_id, topics);
    }
    openSessionEditModal(session, topics, loadAndRender);
  };

  const onDelete = async () => {
    try {
      await api.deleteGlobalSession(session.id);
      showToast("Session deleted.", "success");
      await loadAndRender();
    } catch (err) {
      showToast(err.message, "error", err.requestId);
    }
  };

  const targetHref = session.session_type === "practice" || session.session_type === "assessment"
    ? `#/courses/${session.course_id}/quizzes`
    : `#/courses/${session.course_id}/materials`;
  const targetLabel = session.session_type === "practice" || session.session_type === "assessment" ? "Quiz" : "Material";

  if (compact) {
    const primaryBtn = session.status !== "completed"
      ? el(
          "button",
          {
            type: "button",
            className: "btn btn--primary btn--sm calendar-card__primary-btn",
            onClick: () => onStatusChange("completed", "Session marked completed."),
          },
          "Complete",
        )
      : el(
          "button",
          {
            type: "button",
            className: "btn btn--sm calendar-card__primary-btn",
            onClick: () => onStatusChange("pending", "Session reopened.", "info"),
          },
          "Reopen",
        );

    const menuBtn = el(
      "button",
      {
        type: "button",
        className: "btn btn--sm session-context-btn",
        "aria-haspopup": "menu",
        "aria-expanded": "false",
        "aria-label": `More actions for ${session.topic_title}`,
        title: "Edit, Skip, Material, Quiz, Delete",
        onClick: (evt) => {
          evt.stopPropagation();
          const deleteMenuBtn = el(
            "button",
            {
              type: "button",
              className: "session-context-item session-context-item--danger",
              role: "menuitem",
            },
            "Delete",
          );
          attachHoldToConfirm(deleteMenuBtn, {
            label: "Delete",
            durationMs: 2500,
            holdingPrefix: "Hold",
            armedLabel: "Enter again to delete",
            busyLabel: "Deleting…",
            onConfirm: async () => {
              closeSessionContextMenu({ restoreFocus: false });
              await onDelete();
            },
          });

          const menuItems = [
            el(
              "button",
              {
                type: "button",
                className: "session-context-item",
                role: "menuitem",
                onClick: () => {
                  closeSessionContextMenu({ restoreFocus: false });
                  closeWeekSessionPopover({ restoreFocus: false });
                  onEdit();
                },
              },
              "Edit / reschedule",
            ),
            session.status !== "completed" && session.status !== "skipped"
              ? el(
                  "button",
                  {
                    type: "button",
                    className: "session-context-item",
                    role: "menuitem",
                    onClick: () => {
                      closeSessionContextMenu({ restoreFocus: false });
                      onStatusChange("skipped", "Session marked skipped.", "info");
                    },
                  },
                  "Skip session",
                )
              : null,
            el(
              "a",
              {
                href: `#/courses/${session.course_id}/materials`,
                className: "session-context-item",
                role: "menuitem",
                onClick: () => {
                  closeSessionContextMenu({ restoreFocus: false });
                  closeWeekSessionPopover({ restoreFocus: false });
                },
              },
              "Open Material",
            ),
            el(
              "a",
              {
                href: `#/courses/${session.course_id}/quizzes`,
                className: "session-context-item",
                role: "menuitem",
                onClick: () => {
                  closeSessionContextMenu({ restoreFocus: false });
                  closeWeekSessionPopover({ restoreFocus: false });
                },
              },
              "Open Quiz",
            ),
            deleteMenuBtn,
          ].filter(Boolean);

          openSessionContextMenu({ anchorBtn: menuBtn, menuItems });
        },
      },
      "•••",
    );

    return el("div", { className: "calendar-session-tile__actions" }, primaryBtn, menuBtn);
  }

  const wrap = el("div", { className: "page-actions planner-session-actions" });

  if (session.status !== "completed") {
    wrap.appendChild(
      el(
        "button",
        {
          type: "button",
          className: "btn btn--primary btn--sm",
          onClick: () => onStatusChange("completed", "Session marked completed."),
        },
        "Complete",
      ),
    );
    if (session.status !== "skipped") {
      wrap.appendChild(
        el(
          "button",
          {
            type: "button",
            className: "btn btn--sm",
            onClick: () => onStatusChange("skipped", "Session marked skipped.", "info"),
          },
          "Skip",
        ),
      );
    }
  } else {
    wrap.appendChild(
      el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          onClick: () => onStatusChange("pending", "Session reopened.", "info"),
        },
        "Reopen",
      ),
    );
  }

  wrap.appendChild(el("button", { type: "button", className: "btn btn--sm", onClick: onEdit }, "Edit"));
  wrap.appendChild(el("a", { href: targetHref, className: "btn btn--sm" }, targetLabel));
  const dayDeleteBtn = el("button", { type: "button", className: "btn btn--danger btn--sm" }, "Delete");
  attachHoldToConfirm(dayDeleteBtn, {
    label: "Delete",
    durationMs: 2500,
    holdingPrefix: "Hold",
    armedLabel: "Enter again to delete",
    busyLabel: "Deleting…",
    onConfirm: onDelete,
  });
  wrap.appendChild(dayDeleteBtn);

  return wrap;
}

let activeContextMenuState = null;

function closeSessionContextMenu({ restoreFocus = false } = {}) {
  if (!activeContextMenuState) return;
  const { layer, anchorBtn, onDocPointerDown, onKeyDown, onWindowChange } = activeContextMenuState;
  document.removeEventListener("pointerdown", onDocPointerDown, true);
  document.removeEventListener("keydown", onKeyDown, true);
  window.removeEventListener("resize", onWindowChange);
  window.removeEventListener("hashchange", onWindowChange);
  if (anchorBtn) {
    anchorBtn.setAttribute("aria-expanded", "false");
  }
  if (layer && layer.parentNode) {
    layer.parentNode.removeChild(layer);
  }
  activeContextMenuState = null;
  if (restoreFocus && anchorBtn && typeof anchorBtn.focus === "function" && anchorBtn.isConnected) {
    anchorBtn.focus();
  }
}

function openSessionContextMenu({ anchorBtn, menuItems }) {
  const sameAnchor = activeContextMenuState && activeContextMenuState.anchorBtn === anchorBtn;
  closeSessionContextMenu({ restoreFocus: false });
  if (sameAnchor) return;

  const layer = el("div", {
    id: "session-context-menu-layer",
    className: "session-context-menu-layer",
  });
  const dropdown = el(
    "div",
    { className: "session-context-dropdown session-context-dropdown--portal", role: "menu" },
    ...menuItems,
  );
  layer.appendChild(dropdown);
  document.body.appendChild(layer);

  anchorBtn.setAttribute("aria-expanded", "true");

  const margin = 12;
  const rect = anchorBtn.getBoundingClientRect();
  const menuW = dropdown.offsetWidth || 176;
  const menuH = dropdown.offsetHeight || 180;

  let left = rect.right - menuW;
  left = Math.max(margin, Math.min(left, window.innerWidth - menuW - margin));

  let top = rect.bottom + 6;
  if (top + menuH > window.innerHeight - margin) {
    top = Math.max(margin, rect.top - menuH - 6);
  }

  dropdown.style.left = `${Math.round(left)}px`;
  dropdown.style.top = `${Math.round(top)}px`;

  const onDocPointerDown = (evt) => {
    const target = evt.target;
    if (!(target instanceof Node)) return;
    if (dropdown.contains(target) || anchorBtn.contains(target)) return;
    closeSessionContextMenu({ restoreFocus: false });
  };
  const onKeyDown = (evt) => {
    if (evt.key === "Escape") {
      evt.preventDefault();
      evt.stopPropagation();
      closeSessionContextMenu({ restoreFocus: true });
    }
  };
  const onWindowChange = () => closeSessionContextMenu({ restoreFocus: false });

  document.addEventListener("pointerdown", onDocPointerDown, true);
  document.addEventListener("keydown", onKeyDown, true);
  window.addEventListener("resize", onWindowChange);
  window.addEventListener("hashchange", onWindowChange);

  activeContextMenuState = {
    anchorBtn,
    layer,
    onDocPointerDown,
    onKeyDown,
    onWindowChange,
  };
}

let activeWeekPopoverState = null;

function closeWeekSessionPopover({ restoreFocus = false } = {}) {
  closeSessionContextMenu({ restoreFocus: false });
  if (!activeWeekPopoverState) return;
  const { layer, anchorEl, onDocPointerDown, onKeyDown, onWindowChange } = activeWeekPopoverState;
  document.removeEventListener("pointerdown", onDocPointerDown, true);
  document.removeEventListener("keydown", onKeyDown);
  window.removeEventListener("resize", onWindowChange);
  window.removeEventListener("hashchange", onWindowChange);
  if (anchorEl) {
    anchorEl.classList.remove("is-expanded");
    anchorEl.setAttribute("aria-expanded", "false");
  }
  if (layer && layer.parentNode) {
    layer.parentNode.removeChild(layer);
  }
  activeWeekPopoverState = null;
  if (restoreFocus && anchorEl && typeof anchorEl.focus === "function" && anchorEl.isConnected) {
    anchorEl.focus();
  }
}

function positionWeekPopover(card, anchorEl) {
  if (window.innerWidth < 640) {
    card.style.left = "";
    card.style.top = "";
    return;
  }
  const margin = 12;
  const gap = 10;
  const rect = anchorEl.getBoundingClientRect();
  const popW = card.offsetWidth || 336;
  const popH = card.offsetHeight || 240;

  let left = rect.right + gap;
  if (left + popW > window.innerWidth - margin) {
    left = rect.left - popW - gap;
  }
  left = Math.max(margin, Math.min(left, window.innerWidth - popW - margin));

  let top = rect.top;
  if (top + popH > window.innerHeight - margin) {
    top = window.innerHeight - popH - margin;
  }
  top = Math.max(margin, top);

  card.style.left = `${Math.round(left)}px`;
  card.style.top = `${Math.round(top)}px`;
}

function openWeekSessionPopover({
  session,
  anchorEl,
  colorIdx,
  subjAbbr,
  stBadge,
  hasConflict,
  stateCls,
  courseTopicsCache,
  onRefresh,
  onOpenDay,
}) {
  const sameAnchor = activeWeekPopoverState && activeWeekPopoverState.sessionId === session.id;
  closeWeekSessionPopover({ restoreFocus: false });
  if (sameAnchor) {
    return;
  }

  const isMobile = window.innerWidth < 640;
  const layer = el("div", {
    id: "week-session-popover-layer",
    className: isMobile ? "week-popover-layer is-mobile" : "week-popover-layer",
  });

  const scrim = isMobile
    ? el("div", {
        className: "week-popover-scrim",
        onClick: () => closeWeekSessionPopover({ restoreFocus: true }),
      })
    : null;

  const closeDetailBtn = el(
    "button",
    {
      type: "button",
      className: "btn btn--sm calendar-week-detail__close",
      "aria-label": "Close session details",
      onClick: () => closeWeekSessionPopover({ restoreFocus: true }),
    },
    "Close",
  );

  const openDayBtn = el(
    "button",
    {
      type: "button",
      className: "btn btn--sm",
      onClick: () => {
        closeWeekSessionPopover({ restoreFocus: false });
        onOpenDay(session.session_date);
      },
    },
    "Open day",
  );

  const primaryTitle = session.title || session.topic_title;
  const showTopicSub = Boolean(session.title && session.topic_title && session.title !== session.topic_title);

  const actionsNode = renderSessionActions(
    session,
    courseTopicsCache,
    async () => {
      closeWeekSessionPopover({ restoreFocus: false });
      await onRefresh();
    },
    { compact: true },
  );

  const card = el(
    "div",
    {
      id: `week-detail-${session.id}`,
      className: `calendar-week-detail planner-subject--${colorIdx}${stateCls} ${isMobile ? "calendar-week-detail--sheet" : "calendar-week-detail--floating"}`,
      role: "dialog",
      "aria-modal": isMobile ? "true" : "false",
      "aria-label": `Session details: ${primaryTitle}`,
      tabIndex: -1,
    },
    el(
      "div",
      { className: "calendar-week-detail__head" },
      el(
        "div",
        { className: "calendar-week-detail__titles" },
        el("strong", { className: "calendar-week-detail__title" }, primaryTitle),
        showTopicSub ? el("span", { className: "calendar-week-detail__topic" }, session.topic_title) : null,
      ),
      closeDetailBtn,
    ),
    el(
      "div",
      { className: "calendar-session-tile__meta" },
      el("span", { className: "calendar-session-subj", title: session.course_title }, subjAbbr),
      el("span", { className: "calendar-week-detail__course" }, session.course_title),
    ),
    el(
      "div",
      { className: "calendar-session-tile__meta" },
      el(
        "span",
        { className: "calendar-session-tile__time tabular-nums" },
        `${session.session_date} · ${fmtTime(session.start_time)}–${fmtTime(session.end_time)} (${session.duration_minutes}m)`,
      ),
    ),
    el(
      "div",
      { className: "calendar-session-tile__meta" },
      el("span", { className: sessionTypeBadgeClass(session.session_type) }, session.session_type),
      el("span", { className: stBadge.className }, stBadge.label),
      hasConflict ? el("span", { className: "badge badge--danger" }, "Conflict") : null,
    ),
    session.purpose ? el("p", { className: "calendar-week-detail__purpose" }, session.purpose) : null,
    el("div", { className: "calendar-week-detail__footer" }, actionsNode, openDayBtn),
  );

  if (scrim) layer.appendChild(scrim);
  layer.appendChild(card);
  document.body.appendChild(layer);

  anchorEl.classList.add("is-expanded");
  anchorEl.setAttribute("aria-expanded", "true");

  if (!isMobile) {
    positionWeekPopover(card, anchorEl);
  }

  const onDocPointerDown = (evt) => {
    const target = evt.target;
    if (!(target instanceof Node)) return;
    if (card.contains(target) || anchorEl.contains(target)) return;
    const modalRoot = document.getElementById("modal-root");
    if (modalRoot && modalRoot.contains(target)) return;
    const menuLayer = document.getElementById("session-context-menu-layer");
    if (menuLayer && menuLayer.contains(target)) return;
    closeWeekSessionPopover({ restoreFocus: false });
  };
  const onKeyDown = (evt) => {
    if (evt.key === "Escape") {
      evt.stopPropagation();
      closeWeekSessionPopover({ restoreFocus: true });
    }
  };
  const onWindowChange = () => closeWeekSessionPopover({ restoreFocus: false });

  document.addEventListener("pointerdown", onDocPointerDown, true);
  document.addEventListener("keydown", onKeyDown);
  window.addEventListener("resize", onWindowChange);
  window.addEventListener("hashchange", onWindowChange);

  activeWeekPopoverState = {
    sessionId: session.id,
    layer,
    anchorEl,
    onDocPointerDown,
    onKeyDown,
    onWindowChange,
  };

  closeDetailBtn.focus({ preventScroll: true });
}

/**
 * Shared calendar & scheduling engine for BOTH `#/timetable` (all subjects)
 * and `#/courses/:courseId/plan` (subject-filtered view of the same GlobalStudySession records).
 */
export async function renderUnifiedPlannerView({ root, fixedCourseId = null, fixedCourse = null, subjectTopics = [] }) {
  let viewMode = "week"; // "day" | "week" | "month"
  let anchorIso = formatLocalIsoDate();
  let subjectFilter = fixedCourseId || "";
  let typeFilter = "";
  let statusFilter = "";
  let unscheduledNotice = [];
  const courseTopicsCache = new Map();
  if (fixedCourseId && subjectTopics.length > 0) {
    courseTopicsCache.set(fixedCourseId, subjectTopics);
  }

  const loadAndRender = async () => {
    closeWeekSessionPopover({ restoreFocus: false });
    try {
      const todayIso = formatLocalIsoDate();
      const [avail, coursesRes, sessionsRes, freshSubjectTopicsRes] = await Promise.all([
        api.getAvailability(),
        api.listCourses(50, 0),
        api.listGlobalSessions(fixedCourseId ? { course_id: fixedCourseId } : {}),
        fixedCourseId ? api.listTopics(fixedCourseId, true).catch(() => ({ items: [] })) : Promise.resolve(null),
      ]);

      const courses = coursesRes.items || [];
      const courseIdsOrder = courses.map((c) => c.id);
      const allSessions = sessionsRes.items || [];
      const currentSubjectTopics = freshSubjectTopicsRes
        ? flattenTopics(filterDisplayTopics(freshSubjectTopicsRes.items))
        : subjectTopics;
      if (fixedCourseId) {
        courseTopicsCache.set(fixedCourseId, currentSubjectTopics);
      }

      const filteredSessions = allSessions.filter((s) => {
        if (subjectFilter && s.course_id !== subjectFilter) return false;
        if (typeFilter && s.session_type !== typeFilter) return false;
        if (statusFilter) {
          const overdue = isSessionOverdue(s, todayIso);
          if (statusFilter === "overdue") return overdue;
          if (s.status !== statusFilter) return false;
        }
        return true;
      });

      const conflicts = detectSessionConflicts(allSessions.filter((s) => s.status !== "skipped"));

      clearEl(root);

      const availBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          onClick: () =>
            openAvailabilityModal(avail, {
              hasSessions: allSessions.length > 0,
              todayIso,
              onSaved: loadAndRender,
              onShowUnscheduled: (u) => {
                unscheduledNotice = u;
              },
            }),
        },
        "Configure availability",
      );

      const generateBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--primary btn--sm",
          onClick: () =>
            openGenerateScheduleModal({
              fixedCourseId,
              courses,
              todayIso,
              onGenerated: loadAndRender,
              onShowUnscheduled: (u) => {
                unscheduledNotice = u;
              },
            }),
        },
        fixedCourseId ? "Schedule subject" : "Generate timetable",
      );

      const adjustBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          onClick: () =>
            openAdjustPreviewModal({
              todayIso,
              endIso: addDaysIso(todayIso, 21),
              courseIds: fixedCourseId ? [fixedCourseId] : null,
              heading: fixedCourseId ? "Adjust Subject Schedule from Today" : "Adjust Global Timetable from Today",
              reasonText: `Redistributes eligible future pending sessions from ${todayIso} (${getBrowserTimeZone()}) while keeping completed and skipped sessions untouched.`,
              onApplied: loadAndRender,
              onShowUnscheduled: (u) => {
                unscheduledNotice = u;
              },
            }),
        },
        "Adjust from today",
      );

      const manualBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          onClick: () => openManualSessionModal(courses, fixedCourseId, anchorIso, loadAndRender),
        },
        "Add session",
      );

      const subtitleText = fixedCourseId
        ? `Subject view of your unified Global Timetable (${fixedCourse?.target_date ? `Exam: ${fixedCourse.target_date}` : "No exam date set"} · ${avail.preferences.daily_max_minutes} min/day budget · ${getBrowserTimeZone()}).`
        : `One global calendar across all active subjects (${avail.preferences.daily_max_minutes} min/day max · ${getBrowserTimeZone()}).`;

      root.appendChild(
        el(
          "div",
          { className: "page-header" },
          el(
            "div",
            {},
            el("h1", { className: "page-title" }, fixedCourseId ? `${fixedCourse?.title || "Subject"} Study Plan` : "Global Study Timetable"),
            el("p", { className: "page-subtitle" }, subtitleText),
          ),
          el(
            "div",
            { className: "page-actions" },
            fixedCourseId
              ? el("a", { href: "#/timetable", className: "btn btn--sm" }, "All subjects timetable")
              : null,
            availBtn,
            generateBtn,
            adjustBtn,
            manualBtn,
          ),
        ),
      );

      // Subject exam date & topic metadata strip when viewing a single subject
      if (fixedCourseId && fixedCourse) {
        const examIn = el("input", {
          id: "subject-exam-date",
          type: "date",
          value: fixedCourse.target_date || "",
          "aria-label": "Subject exam date",
        });
        const saveExamBtn = el(
          "button",
          {
            type: "button",
            className: "btn btn--sm",
            onClick: async () => {
              setSubmitting(saveExamBtn, true, "Saving…");
              try {
                await api.updateCourse(fixedCourseId, { target_date: examIn.value || null });
                showToast("Exam date saved. Use Adjust or Schedule subject to update sessions.", "success");
                fixedCourse.target_date = examIn.value || null;
                await loadAndRender();
              } catch (err) {
                showToast(err.message, "error", err.requestId);
                setSubmitting(saveExamBtn, false);
              }
            },
          },
          "Save exam date",
        );

        const doneCount = allSessions.filter((s) => s.status === "completed").length;
        const pendingCount = allSessions.filter((s) => s.status === "pending").length;
        const overdueCount = allSessions.filter((s) => isSessionOverdue(s, todayIso)).length;
        const totalMins = allSessions.reduce((acc, s) => acc + (s.duration_minutes || 0), 0);

        root.appendChild(
          el(
            "section",
            { className: "card upload-panel" },
            el(
              "div",
              { className: "plan-kpi-grid" },
              el("div", { className: "plan-kpi-item" }, el("span", { className: "stat-card__label" }, "Topics"), el("strong", {}, String(currentSubjectTopics.length))),
              el("div", { className: "plan-kpi-item" }, el("span", { className: "stat-card__label" }, "Completed"), el("strong", {}, `${doneCount}/${allSessions.length}`)),
              el("div", { className: "plan-kpi-item" }, el("span", { className: "stat-card__label" }, "Pending / Overdue"), el("strong", {}, `${pendingCount} / ${overdueCount}`)),
              el("div", { className: "plan-kpi-item" }, el("span", { className: "stat-card__label" }, "Planned Time"), el("strong", {}, `${totalMins} min`)),
            ),
            el(
              "div",
              { className: "page-actions mt-2" },
              el("label", { for: "subject-exam-date", className: "stat-card__label" }, "Target exam date:"),
              examIn,
              saveExamBtn,
              el("a", { href: `#/courses/${fixedCourseId}/recommendations`, className: "btn btn--sm" }, "View recommendations"),
            ),
          ),
        );
      }

      if (!avail.has_configured_availability) {
        root.appendChild(
          el(
            "div",
            { className: "card upload-panel card--warn" },
            el("strong", {}, "Availability not configured yet"),
            el("p", { className: "page-subtitle" }, "Configure your weekly study hours or date-specific free blocks so IntelliLearn can build your unified calendar."),
            el("div", { className: "page-actions mt-2" }, el("button", { type: "button", className: "btn btn--primary btn--sm", onClick: () => availBtn.click() }, "Set availability now")),
          ),
        );
      } else if (isMonSatConfiguredOnly(avail)) {
        root.appendChild(
          el(
            "div",
            { className: "card card--info" },
            el("strong", {}, "Monday–Saturday study week active"),
            el("p", { className: "page-subtitle" }, "Calendar weeks always show all 7 days (Mon–Sun). Sunday currently has no recurring study window configured (rest day unless you add a free block)."),
          ),
        );
      }

      if (conflicts.pairs.length > 0) {
        const relevantPairs = fixedCourseId
          ? conflicts.pairs.filter((p) => p.a.course_id === fixedCourseId || p.b.course_id === fixedCourseId)
          : conflicts.pairs;
        if (relevantPairs.length > 0) {
          root.appendChild(
            el(
              "div",
              { className: "card card--warn" },
              el("strong", {}, `Schedule conflict detected (${relevantPairs.length})`),
              el(
                "ul",
                { className: "rec-list mt-2" },
                ...relevantPairs.map((p) =>
                  el(
                    "li",
                    {},
                    `${p.date}: "${p.a.title}" (${fmtTime(p.a.start_time)}–${fmtTime(p.a.end_time)}) overlaps "${p.b.title}" (${fmtTime(p.b.start_time)}–${fmtTime(p.b.end_time)})`,
                  ),
                ),
              ),
            ),
          );
        }
      }

      if (unscheduledNotice.length > 0) {
        root.appendChild(
          el(
            "div",
            { className: "card upload-panel card--warn" },
            el("strong", {}, "Topics that could not fit in the requested window:"),
            el(
              "ul",
              { className: "rec-list mt-2" },
              ...unscheduledNotice.map((u) =>
                el("li", {}, `${u.course_title} · ${u.topic_title} (${u.remaining_minutes}m remaining): ${u.reason}`),
              ),
            ),
          ),
        );
      }

      // Subject color legend when viewing Global Timetable
      if (!fixedCourseId && courses.length > 0) {
        root.appendChild(
          el(
            "div",
            { className: "planner-legend" },
            ...courses.map((c) =>
              el(
                "span",
                { className: "planner-legend__item" },
                el("span", { className: `planner-dot planner-dot--${subjectColorIndex(c.id, courseIdsOrder)}` }),
                c.title,
              ),
            ),
          ),
        );
      }

      // Today + Upcoming summary strip
      const todaySessions = filteredSessions.filter((s) => s.session_date === todayIso);
      const upcomingCount = filteredSessions.filter((s) => s.session_date > todayIso && s.status === "pending").length;
      const doneToday = todaySessions.filter((s) => s.status === "completed").length;
      root.appendChild(
        el(
          "div",
          { className: "planner-summary-strip" },
          el("span", { className: "badge" }, `Today (${todayIso}): ${todaySessions.length} session(s) · ${doneToday} completed`),
          el("span", { className: "badge" }, `Upcoming pending: ${upcomingCount}`),
          el("span", { className: "badge" }, `Showing ${filteredSessions.length} total session(s)`),
        ),
      );

      // Calendar Toolbar: Day | Week | Month + Prev / Today / Next + Filters
      const viewTabs = ["day", "week", "month"].map((mode) =>
        el(
          "button",
          {
            type: "button",
            role: "tab",
            "aria-selected": viewMode === mode ? "true" : "false",
            className: `btn btn--sm${viewMode === mode ? " btn--primary" : ""}`,
            onClick: () => {
              viewMode = mode;
              loadAndRender();
            },
          },
          mode === "day" ? "Day" : mode === "week" ? "Week (Mon–Sun)" : "Month",
        ),
      );

      const prevBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          "aria-label": "Previous period",
          onClick: () => {
            anchorIso = viewMode === "day" ? addDaysIso(anchorIso, -1) : viewMode === "week" ? addDaysIso(anchorIso, -7) : addMonthsIso(anchorIso, -1);
            loadAndRender();
          },
        },
        el("span", { "aria-hidden": "true" }, "← "),
        "Previous",
      );
      const todayNavBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          onClick: () => {
            anchorIso = todayIso;
            loadAndRender();
          },
        },
        "Today",
      );
      const nextBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          "aria-label": "Next period",
          onClick: () => {
            anchorIso = viewMode === "day" ? addDaysIso(anchorIso, 1) : viewMode === "week" ? addDaysIso(anchorIso, 7) : addMonthsIso(anchorIso, 1);
            loadAndRender();
          },
        },
        "Next",
        el("span", { "aria-hidden": "true" }, " →"),
      );

      const subjSelect = !fixedCourseId
        ? el(
            "select",
            {
              id: "calendar-filter-subject",
              name: "subject_filter",
              "aria-label": "Filter by subject",
              value: subjectFilter,
              onChange: (e) => {
                subjectFilter = e.target.value;
                loadAndRender();
              },
            },
            el("option", { value: "" }, "All subjects"),
            ...courses.map((c) => el("option", { value: c.id, selected: c.id === subjectFilter }, c.title)),
          )
        : null;

      const typeSelect = el(
        "select",
        {
          id: "calendar-filter-type",
          name: "session_type_filter",
          "aria-label": "Filter by session type",
          value: typeFilter,
          onChange: (e) => {
            typeFilter = e.target.value;
            loadAndRender();
          },
        },
        el("option", { value: "" }, "All types"),
        ...["learning", "practice", "revision", "assessment"].map((st) =>
          el("option", { value: st, selected: typeFilter === st }, st),
        ),
      );

      const statusSelect = el(
        "select",
        {
          id: "calendar-filter-status",
          name: "status_filter",
          "aria-label": "Filter by status",
          value: statusFilter,
          onChange: (e) => {
            statusFilter = e.target.value;
            loadAndRender();
          },
        },
        el("option", { value: "" }, "All statuses"),
        el("option", { value: "pending", selected: statusFilter === "pending" }, "Pending"),
        el("option", { value: "completed", selected: statusFilter === "completed" }, "Completed"),
        el("option", { value: "skipped", selected: statusFilter === "skipped" }, "Skipped"),
        el("option", { value: "overdue", selected: statusFilter === "overdue" }, "Overdue"),
      );

      root.appendChild(
        el(
          "div",
          { className: "calendar-toolbar" },
          el("div", { className: "calendar-view-tabs", role: "tablist", "aria-label": "Calendar view mode" }, ...viewTabs),
          el(
            "div",
            { className: "calendar-nav" },
            prevBtn,
            todayNavBtn,
            nextBtn,
            el("strong", { className: "calendar-period-label" }, formatCalendarPeriodLabel(viewMode, anchorIso)),
          ),
          el("div", { className: "calendar-filters" }, subjSelect, typeSelect, statusSelect),
        ),
      );

      // Build lookup helpers for availability & sessions
      const sessionsByDate = new Map();
      for (const s of filteredSessions) {
        if (!sessionsByDate.has(s.session_date)) sessionsByDate.set(s.session_date, []);
        sessionsByDate.get(s.session_date).push(s);
      }
      for (const arr of sessionsByDate.values()) {
        arr.sort((a, b) => timeToMinutes(a.start_time) - timeToMinutes(b.start_time));
      }

      const weeklyByWd = new Map();
      for (const r of avail?.weekly_rules || []) {
        const wd = Number(r.weekday);
        if (!weeklyByWd.has(wd)) weeklyByWd.set(wd, []);
        weeklyByWd.get(wd).push(`${fmtTime(r.start_time)}–${fmtTime(r.end_time)}`);
      }
      const excByDate = new Map();
      for (const ex of avail?.exceptions || []) {
        if (!excByDate.has(ex.exception_date)) excByDate.set(ex.exception_date, []);
        excByDate.get(ex.exception_date).push(ex);
      }

      const dayAvailSummary = (isoDate) => {
        const excs = excByDate.get(isoDate) || [];
        if (excs.some((e) => e.kind === "unavailable_day")) return { label: "Unavailable", isOff: true };
        const wd = isoWeekdayIndex(parseIsoDate(isoDate));
        const wins = [...(weeklyByWd.get(wd) || [])];
        for (const ex of excs) {
          if (ex.kind === "free_block" && ex.start_time && ex.end_time) {
            wins.push(`+${fmtTime(ex.start_time)}–${fmtTime(ex.end_time)}`);
          }
        }
        if (wins.length === 0) return { label: "No recurring slot", isOff: true };
        return { label: wins.join(", "), isOff: false };
      };

      const renderRichSessionCard = (s) => {
        const stBadge = sessionStatusBadge(s, todayIso);
        const colorIdx = subjectColorIndex(s.course_id, courseIdsOrder);
        const hasConflict = conflicts.conflictIds.has(s.id);
        return el(
          "article",
          {
            className: `planner-session-card planner-subject--${colorIdx}${s.status === "completed" ? " is-completed-task" : ""}${hasConflict ? " has-conflict" : ""}`,
          },
          el(
            "div",
            { className: "planner-session-card__main" },
            el(
              "div",
              { className: "planner-session-card__top" },
              el("span", { className: "planner-time-range tabular-nums" }, `${fmtTime(s.start_time)}–${fmtTime(s.end_time)} (${s.duration_minutes}m)`),
              el("span", { className: sessionTypeBadgeClass(s.session_type) }, s.session_type),
              el("span", { className: stBadge.className }, stBadge.label),
              hasConflict ? el("span", { className: "badge badge--danger" }, "Conflict") : null,
            ),
            el(
              "strong",
              {},
              el("a", { href: `#/courses/${s.course_id}/study-partner`, className: "planner-session-link" }, s.title),
            ),
            el(
              "div",
              { className: "course-card__meta" },
              el("span", {}, s.course_title),
              el("span", { className: "badge" }, s.topic_title),
              s.purpose ? el("span", { className: "sp-source-item__meta" }, s.purpose) : null,
            ),
          ),
          renderSessionActions(s, courseTopicsCache, loadAndRender),
        );
      };

      if (viewMode === "day") {
        const dayAvail = dayAvailSummary(anchorIso);
        const dayList = sessionsByDate.get(anchorIso) || [];
        const daySection = el("section", { className: "card upload-panel stack-sm" });
        daySection.appendChild(
          el(
            "div",
            { className: "plan-day-group__header" },
            el("h2", { className: "plan-date-heading" }, `${formatCalendarPeriodLabel("day", anchorIso)} (${anchorIso})`),
            el("span", { className: dayAvail.isOff ? "badge" : "badge badge--success" }, `Availability: ${dayAvail.label}`),
          ),
        );
        if (dayList.length === 0) {
          daySection.appendChild(
            el("div", { className: "empty-state" }, `No sessions scheduled for ${anchorIso}.`),
          );
        } else {
          daySection.appendChild(el("div", { className: "material-list" }, ...dayList.map(renderRichSessionCard)));
        }
        root.appendChild(daySection);
      } else if (viewMode === "week") {
        const weekDates = getWeekDates(anchorIso);
        const courseById = new Map(courses.map((c) => [c.id, c]));
        const weekCols = [];
        const weekGrid = el("div", { className: "calendar-week-grid", role: "region", "aria-label": "Weekly study schedule" });

        // Compact mobile/tablet day jumper pills for fast navigation within the 7-day strip
        const jumperBar = el(
          "div",
          { className: "calendar-week-jumper", role: "navigation", "aria-label": "Jump to day in week" },
          ...weekDates.map((dIso, idx) =>
            el(
              "button",
              {
                type: "button",
                className: `btn btn--sm calendar-week-jumper__btn${dIso === todayIso ? " btn--primary" : ""}`,
                onClick: () => {
                  const target = weekCols[idx];
                  if (target && typeof target.scrollIntoView === "function") {
                    target.scrollIntoView({ behavior: "smooth", inline: "start", block: "nearest" });
                  }
                },
              },
              WEEKDAY_SHORT[idx],
            ),
          ),
        );

        weekDates.forEach((dIso, idx) => {
          const dayAvail = dayAvailSummary(dIso);
          const daySessions = sessionsByDate.get(dIso) || [];
          const dObj = parseIsoDate(dIso);
          const col = el(
            "section",
            { className: `calendar-week-col${dIso === todayIso ? " is-today" : ""}` },
            el(
              "div",
              { className: "calendar-week-col__head" },
              el(
                "button",
                {
                  type: "button",
                  className: "calendar-day-btn",
                  onClick: () => {
                    anchorIso = dIso;
                    viewMode = "day";
                    loadAndRender();
                  },
                },
                el("strong", {}, `${WEEKDAY_SHORT[idx]}`),
                el("span", { className: "sp-source-item__meta" }, `${MONTH_NAMES[dObj.getMonth()].slice(0, 3)} ${dObj.getDate()}`),
              ),
              el("div", { className: `sp-source-item__meta${dayAvail.isOff ? " is-off-day" : ""}` }, dayAvail.label),
            ),
          );

          if (daySessions.length === 0) {
            col.appendChild(el("p", { className: "calendar-empty-cell" }, dayAvail.isOff ? "Rest / unavailable" : "Free"));
          } else {
            const listEl = el("div", { className: "calendar-week-col__sessions" });
            for (const s of daySessions) {
              const stBadge = sessionStatusBadge(s, todayIso);
              const colorIdx = subjectColorIndex(s.course_id, courseIdsOrder);
              const hasConflict = conflicts.conflictIds.has(s.id);
              const overdue = isSessionOverdue(s, todayIso);
              const subjAbbr = abbreviateSubject(courseById.get(s.course_id), s.course_title);
              const stateCls =
                s.status === "completed"
                  ? " is-completed-task"
                  : s.status === "skipped"
                    ? " is-skipped-task"
                    : overdue
                      ? " is-overdue-task"
                      : "";

              let compactStatus = null;
              if (s.status === "completed") {
                compactStatus = el("span", { className: "calendar-week-status is-done", title: "Completed" }, "Done");
              } else if (hasConflict) {
                compactStatus = el("span", { className: "calendar-week-status is-conflict", title: "Schedule conflict" }, "Conflict");
              } else if (overdue) {
                compactStatus = el("span", { className: "calendar-week-status is-overdue", title: "Overdue" }, "Overdue");
              } else if (s.status === "skipped") {
                compactStatus = el("span", { className: "calendar-week-status is-skipped", title: "Skipped" }, "Skipped");
              }

              const compactItemBtn = el(
                "button",
                {
                  type: "button",
                  className: `calendar-week-item planner-subject--${colorIdx}${stateCls}${hasConflict ? " has-conflict" : ""}`,
                  "aria-expanded": "false",
                  "aria-haspopup": "dialog",
                  "aria-controls": `week-detail-${s.id}`,
                  title: `${fmtTime(s.start_time)}–${fmtTime(s.end_time)} · ${s.course_title}: ${s.topic_title}`,
                  onClick: (evt) => {
                    evt.stopPropagation();
                    openWeekSessionPopover({
                      session: s,
                      anchorEl: compactItemBtn,
                      colorIdx,
                      subjAbbr,
                      stBadge,
                      hasConflict,
                      stateCls,
                      courseTopicsCache,
                      onRefresh: loadAndRender,
                      onOpenDay: (dateIso) => {
                        anchorIso = dateIso;
                        viewMode = "day";
                        loadAndRender();
                      },
                    });
                  },
                },
                el("span", { className: "calendar-week-item__time tabular-nums" }, fmtTime(s.start_time)),
                el("span", { className: `planner-dot planner-dot--${colorIdx}`, "aria-hidden": "true" }),
                el("span", { className: "calendar-week-item__title" }, s.topic_title),
                compactStatus,
              );
              listEl.appendChild(compactItemBtn);
            }
            col.appendChild(listEl);
          }
          weekCols.push(col);
          weekGrid.appendChild(col);
        });
        root.appendChild(el("div", { className: "calendar-week-wrap" }, jumperBar, el("div", { className: "calendar-week-scroll" }, weekGrid)));
      } else {
        // Month view: 7-column Mon–Sun calendar matrix
        const cells = getMonthGridDates(anchorIso);
        const monthGrid = el("div", { className: "calendar-month-grid", role: "region", "aria-label": "Monthly study calendar" });
        for (const wdLabel of WEEKDAY_SHORT) {
          monthGrid.appendChild(el("div", { className: "calendar-month-head" }, wdLabel));
        }
        for (const cell of cells) {
          const daySessions = sessionsByDate.get(cell.iso) || [];
          const pills = daySessions.slice(0, 3).map((s) => {
            const colorIdx = subjectColorIndex(s.course_id, courseIdsOrder);
            const overdue = isSessionOverdue(s, todayIso);
            const conflict = conflicts.conflictIds.has(s.id);
            return el(
              "div",
              {
                className: `calendar-month-pill planner-subject--${colorIdx}${s.status === "completed" ? " is-completed-task" : ""}${overdue || conflict ? " has-conflict" : ""}`,
                title: `${fmtTime(s.start_time)}–${fmtTime(s.end_time)} ${s.course_title}: ${s.topic_title}`,
              },
              `${fmtTime(s.start_time)} ${s.topic_title}`,
            );
          });
          if (daySessions.length > 3) {
            pills.push(el("span", { className: "sp-source-item__meta" }, `+${daySessions.length - 3} more`));
          }

          monthGrid.appendChild(
            el(
              "button",
              {
                type: "button",
                className: `calendar-month-cell${cell.inMonth ? "" : " is-outside-month"}${cell.iso === todayIso ? " is-today" : ""}`,
                onClick: () => {
                  anchorIso = cell.iso;
                  viewMode = "day";
                  loadAndRender();
                },
              },
              el("span", { className: "calendar-month-daynum" }, String(cell.dayNumber)),
              el("div", { className: "calendar-month-pills" }, ...pills),
            ),
          );
        }
        root.appendChild(monthGrid);
      }
    } catch (err) {
      clearEl(root);
      root.appendChild(
        el(
          "div",
          { className: "error-state" },
          el("p", {}, err.message),
          fixedCourseId
            ? el("a", { href: `#/courses/${fixedCourseId}`, className: "btn btn--sm" }, "Back to overview")
            : el("a", { href: "#/courses", className: "btn btn--sm" }, "Back to dashboard"),
        ),
      );
    }
  };

  await loadAndRender();
}

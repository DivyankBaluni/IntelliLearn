import assert from "node:assert/strict";
import test from "node:test";

import {
  addDaysIso,
  addMonthsIso,
  daysInMonth,
  detectSessionConflicts,
  findNextFreeGlobalSlot,
  getMonthGridDates,
  getWeekDates,
  isLeapYear,
  isMonSatConfiguredOnly,
  isSessionOverdue,
} from "../js/ui/planner-calendar.js";

test("getWeekDates returns 7 consecutive dates Monday through Sunday", () => {
  const week = getWeekDates("2026-12-16"); // Wednesday
  assert.equal(week.length, 7);
  assert.equal(week[0], "2026-12-14"); // Monday
  assert.equal(week[6], "2026-12-20"); // Sunday
});

test("leap-year month boundaries and addMonthsIso clamping behave accurately", () => {
  assert.equal(isLeapYear(2024), true);
  assert.equal(isLeapYear(2026), false);
  assert.equal(isLeapYear(2100), false);
  assert.equal(isLeapYear(2000), true);
  assert.equal(daysInMonth(2024, 1), 29);
  assert.equal(daysInMonth(2026, 1), 28);
  assert.equal(addMonthsIso("2024-01-31", 1), "2024-02-29");
  assert.equal(addMonthsIso("2026-01-31", 1), "2026-02-28");

  const leapGrid = getMonthGridDates("2024-02-15");
  const inMonthDays = leapGrid.filter((c) => c.inMonth);
  assert.equal(inMonthDays.length, 29);
  assert.equal(inMonthDays[0].iso, "2024-02-01");
  assert.equal(inMonthDays[28].iso, "2024-02-29");
  assert.equal(leapGrid.length % 7, 0);
});

test("isMonSatConfiguredOnly flags Mon-Sat rules without Sunday", () => {
  const monSat = {
    weekly_rules: [0, 1, 2, 3, 4, 5].map((wd) => ({ weekday: wd, start_time: "18:00:00", end_time: "20:00:00" })),
  };
  assert.equal(isMonSatConfiguredOnly(monSat), true);

  const monSun = {
    weekly_rules: [...monSat.weekly_rules, { weekday: 6, start_time: "10:00:00", end_time: "12:00:00" }],
  };
  assert.equal(isMonSatConfiguredOnly(monSun), false);
});

test("detectSessionConflicts flags overlapping intervals and ignores back-to-back sessions", () => {
  const res = detectSessionConflicts([
    { id: "a", session_date: "2026-12-16", start_time: "18:00:00", end_time: "18:45:00" },
    { id: "b", session_date: "2026-12-16", start_time: "18:30:00", end_time: "19:15:00" },
    { id: "c", session_date: "2026-12-16", start_time: "19:15:00", end_time: "20:00:00" },
  ]);
  assert.equal(res.pairs.length, 1);
  assert.equal(res.conflictIds.has("a"), true);
  assert.equal(res.conflictIds.has("b"), true);
  assert.equal(res.conflictIds.has("c"), false);
});

test("isSessionOverdue checks date and end_time for pending sessions only", () => {
  assert.equal(isSessionOverdue({ status: "pending", session_date: "2026-12-15", end_time: "20:00:00" }, "2026-12-16", 600), true);
  assert.equal(isSessionOverdue({ status: "pending", session_date: "2026-12-16", end_time: "09:00:00" }, "2026-12-16", 600), true);
  assert.equal(isSessionOverdue({ status: "pending", session_date: "2026-12-16", end_time: "19:00:00" }, "2026-12-16", 600), false);
  assert.equal(isSessionOverdue({ status: "completed", session_date: "2026-12-15", end_time: "09:00:00" }, "2026-12-16", 600), false);
});

test("findNextFreeGlobalSlot avoids occupied slots and unavailable_day exceptions", () => {
  const startIso = "2026-12-14"; // Monday
  const avail = {
    preferences: { break_minutes: 10 },
    weekly_rules: [
      { weekday: 0, start_time: "18:00:00", end_time: "20:00:00" },
      { weekday: 1, start_time: "18:00:00", end_time: "20:00:00" },
    ],
    exceptions: [{ exception_date: startIso, kind: "unavailable_day" }],
  };
  const slot = findNextFreeGlobalSlot({
    avail,
    existingSessions: [
      { session_date: addDaysIso(startIso, 1), start_time: "18:00:00", end_time: "18:45:00" },
    ],
    startIso,
    durationMinutes: 45,
  });
  assert.equal(slot.session_date, "2026-12-15");
  assert.equal(slot.start_time, "18:55");
  assert.equal(slot.end_time, "19:40");
});

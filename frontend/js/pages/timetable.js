import { announcePage, renderShell } from "../shell.js";
import { renderUnifiedPlannerView } from "../ui/planner-calendar.js";

export async function renderGlobalTimetablePage(root, initialCourseFilter = "") {
  renderShell({
    section: "timetable",
    sectionLabel: "Global Timetable",
  });
  announcePage("Global Study Timetable");
  await renderUnifiedPlannerView({
    root,
    fixedCourseId: initialCourseFilter || null,
  });
}

import { api } from "../api.js";
import { setState } from "../state.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, filterDisplayTopics, flattenTopics, renderShell } from "../shell.js";
import { renderUnifiedPlannerView } from "../ui/planner-calendar.js";

export async function renderPlanPage(root, courseId) {
  try {
    const [course, topicsRes] = await Promise.all([
      api.getCourse(courseId),
      api.listTopics(courseId, true),
    ]);
    setState({ currentCourse: course });
    renderShell({
      courseId,
      courseTitle: course.title,
      section: "plan",
      sectionLabel: "Study Plan",
    });
    announcePage("Study Plan", course.title);
    const subjectTopics = flattenTopics(filterDisplayTopics(topicsRes.items));
    await renderUnifiedPlannerView({
      root,
      fixedCourseId: courseId,
      fixedCourse: course,
      subjectTopics,
    });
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
}

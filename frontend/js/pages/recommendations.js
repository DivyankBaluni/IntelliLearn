import { api } from "../api.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, renderShell } from "../shell.js";
import { setSubmitting } from "../ui/form.js";
import { showToast } from "../ui/toast.js";

function recTypeLabel(type) {
  if (type === "assess_topic") return "Assess topic";
  if (type === "review_topic") return "Review topic";
  if (type === "study_material") return "Study material";
  if (type === "practice_quiz") return "Practice quiz";
  return type;
}

export async function renderRecommendationsPage(root, courseId) {
  clearEl(root);
  root.appendChild(el("div", { className: "loading-state" }, "Loading recommendations…"));

  const loadAndRender = async () => {
    try {
      const [course, recRes] = await Promise.all([
        api.getCourse(courseId),
        api.listRecommendations(courseId, "active"),
      ]);

      renderShell({
        courseId,
        courseTitle: course.title,
        section: "recommendations",
        sectionLabel: "Recommendations",
      });
      announcePage("Recommendations", course.title);
      clearEl(root);

      const refreshBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--primary btn--sm",
          onClick: async () => {
            setSubmitting(refreshBtn, true, "Refreshing…");
            try {
              await api.refreshRecommendations(courseId);
              showToast("Recommendations updated.", "success");
              await loadAndRender();
            } catch (err) {
              showToast(err.message, "error", err.requestId);
              setSubmitting(refreshBtn, false);
            }
          },
        },
        "Refresh recommendations",
      );

      root.appendChild(
        el(
          "div",
          { className: "page-header" },
          el(
            "div",
            {},
            el("h1", { className: "page-title" }, "Recommendations"),
            el(
              "p",
              { className: "page-subtitle" },
              `Prioritised next study actions for ${course.title} based on mastery and prerequisites.`,
            ),
          ),
          el("div", { className: "page-actions" }, refreshBtn),
        ),
      );

      if (recRes.items.length === 0) {
        root.appendChild(
          el(
            "div",
            { className: "empty-state" },
            el("p", {}, "No active recommendations yet. Click Refresh recommendations to generate prioritised actions."),
          ),
        );
        return;
      }

      const list = el("div", { className: "material-list" });
      for (const rec of recRes.items) {
        const doneBtn = el(
          "button",
          {
            type: "button",
            className: "btn btn--sm",
            onClick: async () => {
              try {
                await api.updateRecommendation(rec.id, { status: "completed" });
                showToast("Marked completed.", "success");
                await loadAndRender();
              } catch (err) {
                showToast(err.message, "error", err.requestId);
              }
            },
          },
          "Complete",
        );
        const dismissBtn = el(
          "button",
          {
            type: "button",
            className: "btn btn--sm",
            onClick: async () => {
              try {
                await api.updateRecommendation(rec.id, { status: "dismissed" });
                showToast("Dismissed.", "info");
                await loadAndRender();
              } catch (err) {
                showToast(err.message, "error", err.requestId);
              }
            },
          },
          "Dismiss",
        );

        const targetHref =
          rec.rec_type === "study_material"
            ? `#/courses/${courseId}/materials`
            : `#/courses/${courseId}/quizzes`;
        const targetLabel = rec.rec_type === "study_material" ? "Go to Materials" : "Go to Quizzes";

        list.appendChild(
          el(
            "article",
            { className: "card rec-card" },
            el(
              "div",
              { className: "rec-card__head" },
              el("strong", {}, `#${rec.rank} · ${rec.topic_title}`),
              el(
                "div",
                { className: "course-card__meta" },
                el("span", { className: "badge" }, recTypeLabel(rec.rec_type)),
                el("span", { className: "badge" }, `Priority ${Math.round(rec.priority_score * 100)}%`),
              ),
            ),
            el("p", { className: "page-subtitle" }, rec.explanation),
            el(
              "div",
              { className: "page-actions" },
              el("a", { href: targetHref, className: "btn btn--primary btn--sm" }, targetLabel),
              doneBtn,
              dismissBtn,
            ),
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

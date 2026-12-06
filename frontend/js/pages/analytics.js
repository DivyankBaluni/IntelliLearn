import { api } from "../api.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, renderShell } from "../shell.js";
import { setSubmitting } from "../ui/form.js";
import { showToast } from "../ui/toast.js";

const SVG_NS = "http://www.w3.org/2000/svg";

function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v !== null && v !== undefined) {
      node.setAttribute(k, String(v));
    }
  }
  return node;
}

function statusBadgeClass(status) {
  if (status === "strong") return "badge badge--success";
  if (status === "weak") return "badge badge--danger";
  if (status === "developing") return "badge badge--warn";
  return "badge";
}

function renderTrendChart(points) {
  if (!points || points.length === 0) {
    return el("div", { className: "empty-state" }, "Complete a quiz attempt to see mastery trends.");
  }

  const width = 640;
  const height = 200;
  const padL = 38;
  const padR = 16;
  const padT = 16;
  const padB = 28;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const svg = svgEl("svg", {
    viewBox: `0 0 ${width} ${height}`,
    class: "analytics-svg",
    role: "img",
    "aria-label": "Mastery and accuracy trend over submitted attempts",
  });

  for (const pct of [0, 50, 100]) {
    const y = padT + plotH - (pct / 100) * plotH;
    svg.appendChild(
      svgEl("line", {
        x1: padL,
        y1: y,
        x2: width - padR,
        y2: y,
        stroke: "var(--border-subtle)",
        "stroke-dasharray": "3 3",
      }),
    );
    const lbl = svgEl("text", {
      x: padL - 6,
      y: y + 4,
      "text-anchor": "end",
      fill: "var(--text-muted)",
      "font-size": "10",
    });
    lbl.textContent = `${pct}%`;
    svg.appendChild(lbl);
  }

  const xFor = (i) =>
    points.length === 1 ? padL + plotW / 2 : padL + (i / (points.length - 1)) * plotW;
  const yFor = (val) => padT + plotH - Math.max(0, Math.min(1, val)) * plotH;

  const accCoords = points.map((p, i) => `${xFor(i).toFixed(1)},${yFor(p.accuracy).toFixed(1)}`);
  const masCoords = points.map((p, i) => `${xFor(i).toFixed(1)},${yFor(p.mastery_after).toFixed(1)}`);

  if (points.length > 1) {
    svg.appendChild(
      svgEl("polyline", {
        fill: "none",
        stroke: "var(--text-muted)",
        "stroke-width": "1.75",
        points: accCoords.join(" "),
      }),
    );
    svg.appendChild(
      svgEl("polyline", {
        fill: "none",
        stroke: "var(--accent)",
        "stroke-width": "2.5",
        points: masCoords.join(" "),
      }),
    );
  }

  points.forEach((p, i) => {
    svg.appendChild(
      svgEl("circle", {
        cx: xFor(i).toFixed(1),
        cy: yFor(p.mastery_after).toFixed(1),
        r: 4,
        fill: "var(--accent)",
      }),
    );
  });

  return el(
    "div",
    { className: "chart-wrap" },
    svg,
    el(
      "div",
      { className: "course-card__meta" },
      el("span", {}, "Accent line: Mastery after attempt"),
      el("span", {}, "Muted line: Attempt accuracy"),
    ),
  );
}

function renderActivityChart(days) {
  const recent = (days || []).slice(-14);
  if (recent.length === 0) {
    return el("div", { className: "empty-state" }, "No study activity recorded yet.");
  }

  const width = 640;
  const height = 160;
  const padL = 28;
  const padR = 12;
  const padT = 14;
  const padB = 24;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const maxVal = Math.max(1, ...recent.map((d) => d.total));

  const svg = svgEl("svg", {
    viewBox: `0 0 ${width} ${height}`,
    class: "analytics-svg",
    role: "img",
    "aria-label": "Daily learning activity over the last 14 days",
  });

  const barStep = plotW / recent.length;
  const barW = Math.max(8, barStep * 0.65);

  recent.forEach((d, i) => {
    const h = (d.total / maxVal) * plotH;
    const x = padL + i * barStep + (barStep - barW) / 2;
    const y = padT + plotH - h;
    svg.appendChild(
      svgEl("rect", {
        x: x.toFixed(1),
        y: y.toFixed(1),
        width: barW.toFixed(1),
        height: Math.max(2, h).toFixed(1),
        rx: 3,
        fill: d.total > 0 ? "var(--accent)" : "var(--border-subtle)",
      }),
    );
    if (i === 0 || i === recent.length - 1 || i === Math.floor(recent.length / 2)) {
      const lbl = svgEl("text", {
        x: (x + barW / 2).toFixed(1),
        y: height - 6,
        "text-anchor": "middle",
        fill: "var(--text-muted)",
        "font-size": "10",
      });
      lbl.textContent = String(d.day).slice(5);
      svg.appendChild(lbl);
    }
  });

  return el("div", { className: "chart-wrap" }, svg);
}

export async function renderAnalyticsPage(root, courseId) {
  clearEl(root);
  root.appendChild(el("div", { className: "loading-state" }, "Loading analytics…"));

  const loadAndRender = async () => {
    try {
      const [course, overview, topics, history, activity] = await Promise.all([
        api.getCourse(courseId),
        api.getAnalyticsOverview(courseId),
        api.getAnalyticsTopics(courseId),
        api.getAnalyticsHistory(courseId),
        api.getAnalyticsActivity(courseId),
      ]);

      renderShell({
        courseId,
        courseTitle: course.title,
        section: "analytics",
        sectionLabel: "Analytics",
      });
      announcePage("Analytics", course.title);
      clearEl(root);

      const recomputeBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          onClick: async () => {
            setSubmitting(recomputeBtn, true, "Recomputing…");
            try {
              await api.recomputeAnalytics(courseId);
              showToast("Mastery recomputed.", "success");
              await loadAndRender();
            } catch (err) {
              showToast(err.message, "error", err.requestId);
              setSubmitting(recomputeBtn, false);
            }
          },
        },
        "Recompute mastery",
      );

      root.appendChild(
        el(
          "div",
          { className: "page-header" },
          el(
            "div",
            {},
            el("h1", { className: "page-title" }, "Analytics"),
            el("p", { className: "page-subtitle" }, `Mastery estimates and quiz accuracy for ${course.title}.`),
          ),
          el("div", { className: "page-actions" }, recomputeBtn),
        ),
      );

      const accLabel =
        overview.overall_accuracy === null
          ? "—"
          : `${Math.round(overview.overall_accuracy * 100)}%`;

      root.appendChild(
        el(
          "div",
          { className: "stats-row" },
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Quiz Attempts"), el("div", { className: "stat-card__value" }, String(overview.attempts_total))),
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Questions Answered"), el("div", { className: "stat-card__value" }, String(overview.questions_answered))),
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Overall Accuracy"), el("div", { className: "stat-card__value" }, accLabel)),
          el("div", { className: "card" }, el("div", { className: "stat-card__label" }, "Active Streak"), el("div", { className: "stat-card__value" }, `${overview.streak_days}d`)),
        ),
      );

      const topicList = el("div", { className: "material-list" });
      for (const t of topics) {
        const pct = Math.round(t.mastery_score * 100);
        const barFill = el("div", { className: "mastery-bar__fill" });
        barFill.style.width = `${pct}%`;

        topicList.appendChild(
          el(
            "div",
            { className: "card topic-mastery-row" },
            el(
              "div",
              { className: "topic-mastery-row__head" },
              el("strong", {}, t.title),
              el(
                "div",
                { className: "course-card__meta" },
                el("span", { className: statusBadgeClass(t.status) }, t.status),
                el("span", {}, `${pct}% mastery`),
                el("span", {}, `${t.correct_count}/${t.attempts_count} correct`),
                el("span", {}, `${Math.round(t.confidence * 100)}% conf`),
              ),
            ),
            el("div", { className: "mastery-bar", role: "progressbar", "aria-valuenow": pct, "aria-valuemin": 0, "aria-valuemax": 100 }, barFill),
          ),
        );
      }

      root.appendChild(el("section", { className: "analytics-section" }, el("h2", {}, "Topic Mastery"), topicList));
      root.appendChild(el("section", { className: "analytics-section card" }, el("h2", {}, "Mastery & Accuracy Trend"), renderTrendChart(history.points)));
      root.appendChild(el("section", { className: "analytics-section card" }, el("h2", {}, "14-Day Study Activity"), renderActivityChart(activity.days)));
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

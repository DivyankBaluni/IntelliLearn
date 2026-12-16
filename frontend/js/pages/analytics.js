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

export function computeTopicBarPct(topic) {
  const isAssessed = Number(topic?.attempts_count || 0) > 0;
  return isAssessed ? Math.round(Number(topic?.mastery_score || 0) * 100) : 0;
}

export function summarizeAndSelectWeakestTopics(topics, limit = 5) {
  const list = Array.isArray(topics) ? [...topics] : [];
  const assessed = list.filter((t) => Number(t.attempts_count || 0) > 0);
  const unassessed = list.filter((t) => Number(t.attempts_count || 0) === 0);
  const weakCount = assessed.filter((t) => t.status === "weak").length;
  const developingCount = assessed.filter((t) => t.status === "developing").length;
  const strongCount = assessed.filter((t) => t.status === "strong").length;
  const avgMastery =
    assessed.length > 0
      ? assessed.reduce((sum, t) => sum + Number(t.mastery_score || 0), 0) / assessed.length
      : null;

  const sortedAssessed = [...assessed].sort((a, b) => {
    if (a.mastery_score !== b.mastery_score) return a.mastery_score - b.mastery_score;
    return String(a.title || "").localeCompare(String(b.title || ""));
  });
  const sortedUnassessed = [...unassessed].sort((a, b) =>
    String(a.title || "").localeCompare(String(b.title || "")),
  );
  const allSorted = [...sortedAssessed, ...sortedUnassessed];
  const weakestTopics = allSorted.slice(0, limit);
  const revisionTopics = sortedAssessed.filter(
    (t) => t.status === "weak" || t.status === "developing",
  );
  return {
    totalCount: list.length,
    assessedCount: assessed.length,
    unassessedCount: unassessed.length,
    weakCount,
    developingCount,
    strongCount,
    avgMastery,
    weakestTopics,
    revisionTopics,
    allSorted,
  };
}

function summarizeTrend(points) {
  if (!Array.isArray(points) || points.length === 0) {
    return { label: "No quiz history yet", cls: "badge" };
  }
  if (points.length === 1) {
    return { label: "Single baseline recorded", cls: "badge" };
  }
  const first = Number(points[0].mastery_after || 0);
  const last = Number(points[points.length - 1].mastery_after || 0);
  const deltaPct = Math.round((last - first) * 100);
  if (deltaPct >= 3) {
    return { label: `Improving (+${deltaPct}% vs first attempt)`, cls: "badge badge--success" };
  }
  if (deltaPct <= -3) {
    return { label: `Declining (${deltaPct}% vs first attempt)`, cls: "badge badge--warn" };
  }
  return { label: "Stable across recent attempts", cls: "badge" };
}

function formatShortDate(iso) {
  if (!iso) return "—";
  return String(iso).slice(0, 10);
}

function attachChartTooltip(wrap, target, lines, xPct, yPct) {
  let tooltip = wrap.querySelector(".chart-tooltip");
  if (!tooltip) {
    tooltip = el("div", { className: "chart-tooltip", role: "status", hidden: true });
    wrap.appendChild(tooltip);
  }

  const show = () => {
    clearEl(tooltip);
    for (const line of lines) {
      tooltip.appendChild(el("div", {}, line));
    }
    tooltip.style.left = `${Math.max(12, Math.min(88, xPct))}%`;
    tooltip.style.top = `${Math.max(8, Math.min(78, yPct))}%`;
    tooltip.hidden = false;
  };
  const hide = () => {
    tooltip.hidden = true;
  };

  target.addEventListener("mouseenter", show);
  target.addEventListener("mouseleave", hide);
  target.addEventListener("focus", show);
  target.addEventListener("blur", hide);
  target.addEventListener("click", (evt) => {
    evt.stopPropagation();
    if (tooltip.hidden) show();
    else hide();
  });
}

function renderTrendChart(points) {
  if (!points || points.length === 0) {
    return el("div", { className: "empty-state" }, "Complete a quiz attempt to see mastery trends.");
  }

  const width = 640;
  const height = 220;
  const padL = 46;
  const padR = 18;
  const padT = 16;
  const padB = 36;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const svg = svgEl("svg", {
    viewBox: `0 0 ${width} ${height}`,
    class: "analytics-svg",
    role: "group",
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

  // Y-axis unit label
  const yAxisLbl = svgEl("text", {
    x: 12,
    y: padT + plotH / 2,
    transform: `rotate(-90 12 ${padT + plotH / 2})`,
    "text-anchor": "middle",
    fill: "var(--text-muted)",
    "font-size": "10",
  });
  yAxisLbl.textContent = "Score / Mastery (%)";
  svg.appendChild(yAxisLbl);

  // X-axis label
  const xAxisLbl = svgEl("text", {
    x: padL + plotW / 2,
    y: height - 4,
    "text-anchor": "middle",
    fill: "var(--text-muted)",
    "font-size": "10",
  });
  xAxisLbl.textContent = "Submitted Quiz Attempts (chronological)";
  svg.appendChild(xAxisLbl);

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

  const wrap = el("div", { className: "chart-wrap" }, svg);

  points.forEach((p, i) => {
    const cx = xFor(i);
    const cyMas = yFor(p.mastery_after);
    const cyAcc = yFor(p.accuracy);
    const dateStr = formatShortDate(p.occurred_at || p.submitted_at);
    const masPct = Math.round(p.mastery_after * 100);
    const accPct = Math.round(p.accuracy * 100);
    const lines = [
      `Attempt #${i + 1} (${dateStr})`,
      p.topic_title ? `Topic: ${p.topic_title}` : null,
      `Mastery after: ${masPct}%`,
      `Attempt accuracy: ${accPct}%`,
    ].filter(Boolean);

    const accDot = svgEl("circle", {
      cx: cx.toFixed(1),
      cy: cyAcc.toFixed(1),
      r: 4,
      fill: "var(--text-muted)",
      class: "chart-point",
      tabindex: "0",
      role: "button",
      "aria-label": lines.join(", "),
    });
    svg.appendChild(accDot);
    attachChartTooltip(wrap, accDot, lines, (cx / width) * 100, (cyAcc / height) * 100);

    const masDot = svgEl("circle", {
      cx: cx.toFixed(1),
      cy: cyMas.toFixed(1),
      r: 5,
      fill: "var(--accent)",
      class: "chart-point",
      tabindex: "0",
      role: "button",
      "aria-label": lines.join(", "),
    });
    svg.appendChild(masDot);
    attachChartTooltip(wrap, masDot, lines, (cx / width) * 100, (cyMas / height) * 100);

    if (i === 0 || i === points.length - 1 || i === Math.floor(points.length / 2)) {
      const xTick = svgEl("text", {
        x: cx.toFixed(1),
        y: height - 18,
        "text-anchor": "middle",
        fill: "var(--text-muted)",
        "font-size": "9",
      });
      xTick.textContent = `#${i + 1}`;
      svg.appendChild(xTick);
    }
  });

  wrap.appendChild(
    el(
      "div",
      { className: "course-card__meta" },
      el("span", {}, "Purple dots/line: Topic Mastery (%)"),
      el("span", {}, "Muted dots/line: Attempt Accuracy (%)"),
      el("span", { className: "sp-source-item__meta" }, "Hover, tap, or focus any point for details."),
    ),
  );
  return wrap;
}

function renderActivityChart(days) {
  const recent = (days || []).slice(-14);
  if (recent.length === 0) {
    return el("div", { className: "empty-state" }, "No study activity recorded yet.");
  }

  const width = 640;
  const height = 185;
  const padL = 40;
  const padR = 14;
  const padT = 16;
  const padB = 34;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const maxVal = Math.max(1, ...recent.map((d) => d.total));

  const svg = svgEl("svg", {
    viewBox: `0 0 ${width} ${height}`,
    class: "analytics-svg",
    role: "group",
    "aria-label": "Daily learning activity over the last 14 days",
  });

  for (const val of [0, maxVal]) {
    const y = padT + plotH - (val / maxVal) * plotH;
    const lbl = svgEl("text", {
      x: padL - 6,
      y: y + 4,
      "text-anchor": "end",
      fill: "var(--text-muted)",
      "font-size": "10",
    });
    lbl.textContent = String(val);
    svg.appendChild(lbl);
  }

  const yAxisLbl = svgEl("text", {
    x: 12,
    y: padT + plotH / 2,
    transform: `rotate(-90 12 ${padT + plotH / 2})`,
    "text-anchor": "middle",
    fill: "var(--text-muted)",
    "font-size": "10",
  });
  yAxisLbl.textContent = "Events";
  svg.appendChild(yAxisLbl);

  const xAxisLbl = svgEl("text", {
    x: padL + plotW / 2,
    y: height - 4,
    "text-anchor": "middle",
    fill: "var(--text-muted)",
    "font-size": "10",
  });
  xAxisLbl.textContent = "Date (UTC, last 14 days)";
  svg.appendChild(xAxisLbl);

  const wrap = el("div", { className: "chart-wrap" }, svg);
  const barStep = plotW / recent.length;
  const barW = Math.max(8, barStep * 0.65);

  recent.forEach((d, i) => {
    const h = (d.total / maxVal) * plotH;
    const x = padL + i * barStep + (barStep - barW) / 2;
    const y = padT + plotH - h;
    const breakdown = Object.entries(d.by_type || {})
      .filter(([, count]) => count > 0)
      .map(([kind, count]) => `${kind.replaceAll("_", " ")}: ${count}`);
    const lines = [
      `Date: ${d.day}`,
      `Total learning events: ${d.total}`,
      ...breakdown,
    ];

    const bar = svgEl("rect", {
      x: x.toFixed(1),
      y: y.toFixed(1),
      width: barW.toFixed(1),
      height: Math.max(4, h).toFixed(1),
      rx: 3,
      fill: d.total > 0 ? "var(--accent)" : "var(--border-subtle)",
      class: "chart-point",
      tabindex: "0",
      role: "button",
      "aria-label": lines.join(", "),
    });
    svg.appendChild(bar);
    attachChartTooltip(wrap, bar, lines, ((x + barW / 2) / width) * 100, (y / height) * 100);

    if (i === 0 || i === recent.length - 1 || i === Math.floor(recent.length / 2)) {
      const lbl = svgEl("text", {
        x: (x + barW / 2).toFixed(1),
        y: height - 18,
        "text-anchor": "middle",
        fill: "var(--text-muted)",
        "font-size": "10",
      });
      lbl.textContent = String(d.day).slice(5);
      svg.appendChild(lbl);
    }
  });

  wrap.appendChild(
    el(
      "div",
      { className: "course-card__meta" },
      el("span", {}, "Bars: Total recorded study events per day"),
      el("span", { className: "sp-source-item__meta" }, "Hover, tap, or focus any bar for breakdown."),
    ),
  );
  return wrap;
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
      const summary = summarizeAndSelectWeakestTopics(topics, 5);
      const trendMeta = summarizeTrend(history.points);
      const avgMasteryLabel =
        summary.avgMastery === null ? "Unassessed" : `${Math.round(summary.avgMastery * 100)}%`;

      root.appendChild(
        el(
          "div",
          { className: "stats-row" },
          el(
            "div",
            { className: "card" },
            el("div", { className: "stat-card__label" }, "Average Mastery"),
            el("div", { className: "stat-card__value tabular-nums" }, avgMasteryLabel),
            el(
              "div",
              { className: "sp-source-item__meta" },
              `${summary.assessedCount}/${summary.totalCount} topic(s) assessed · ${summary.strongCount} strong`,
            ),
          ),
          el(
            "div",
            { className: "card" },
            el("div", { className: "stat-card__label" }, "Overall Accuracy"),
            el("div", { className: "stat-card__value tabular-nums" }, accLabel),
            el(
              "div",
              { className: "sp-source-item__meta" },
              `${overview.questions_answered} answered · ${overview.attempts_total} attempt(s)`,
            ),
          ),
          el(
            "div",
            { className: "card" },
            el("div", { className: "stat-card__label" }, "Needs Revision"),
            el(
              "div",
              { className: "stat-card__value tabular-nums" },
              String(summary.revisionTopics.length),
            ),
            el(
              "div",
              { className: "sp-source-item__meta" },
              `${summary.weakCount} weak · ${summary.unassessedCount} unassessed`,
            ),
          ),
          el(
            "div",
            { className: "card" },
            el("div", { className: "stat-card__label" }, "Active Streak"),
            el("div", { className: "stat-card__value tabular-nums" }, `${overview.streak_days}d`),
          ),
        ),
      );

      root.appendChild(
        el(
          "details",
          { className: "card upload-panel" },
          el("summary", { className: "quiz-sources-box__summary" }, "How metrics are calculated"),
          el(
            "div",
            { className: "stack-sm mt-2" },
            el("p", { className: "page-subtitle" }, "Overall Accuracy = correct answers / total questions answered across submitted attempts."),
            el("p", { className: "page-subtitle" }, "Topic Mastery = recency-weighted Beta posterior estimate (baseline_beta_decay_v1, 14-day half-life). Mastery is a statistical estimate, not identical to raw quiz accuracy."),
            el("p", { className: "page-subtitle" }, "Active Streak = consecutive UTC days with at least one recorded learning event (quiz, study question, material, or study task)."),
          ),
        ),
      );

      // Concise top-5 weakest / unassessed topics section (no duplicated full list)
      const weakCard = el("section", { className: "analytics-section card" });
      weakCard.appendChild(
        el(
          "div",
          { className: "plan-day-group__header" },
          el("h2", {}, "Weakest Topics & Revision Focus"),
          el(
            "a",
            { href: `#/courses/${courseId}/recommendations`, className: "btn btn--sm" },
            "Open study recommendations",
          ),
        ),
      );

      if (summary.totalCount === 0) {
        weakCard.appendChild(
          el("div", { className: "empty-state mt-2" }, "No topics in this subject yet. Upload a PDF or add topics first."),
        );
      } else if (summary.assessedCount === 0) {
        weakCard.appendChild(
          el(
            "p",
            { className: "page-subtitle mt-2" },
            "No quizzes completed yet — all topics below are currently unassessed. Take a diagnostic quiz to establish baseline mastery.",
          ),
        );
      }

      if (summary.weakestTopics.length > 0) {
        const weakList = el("div", { className: "material-list mt-2" });
        for (const t of summary.weakestTopics) {
          const pct = computeTopicBarPct(t);
          const barFill = el("div", { className: "mastery-bar__fill" });
          barFill.style.width = `${pct}%`;

          weakList.appendChild(
            el(
              "div",
              { className: "topic-mastery-row" },
              el(
                "div",
                { className: "topic-mastery-row__head" },
                el("strong", {}, t.title),
                el(
                  "div",
                  { className: "course-card__meta" },
                  el("span", { className: statusBadgeClass(t.status) }, t.status),
                  el("span", { className: "tabular-nums" }, t.attempts_count > 0 ? `${pct}% mastery` : "Unassessed"),
                  t.attempts_count > 0
                    ? el("span", { className: "sp-source-item__meta" }, `${t.correct_count}/${t.attempts_count} correct`)
                    : null,
                ),
              ),
              el(
                "div",
                {
                  className: "mastery-bar",
                  role: "progressbar",
                  "aria-label": `${t.title} mastery`,
                  "aria-valuenow": pct,
                  "aria-valuemin": 0,
                  "aria-valuemax": 100,
                },
                barFill,
              ),
            ),
          );
        }
        weakCard.appendChild(weakList);
      }
      root.appendChild(weakCard);

      if (summary.allSorted.length > 0) {
        const tableRows = summary.allSorted.map((t) => {
          const accText =
            t.attempts_count > 0
              ? `${Math.round((t.correct_count / t.attempts_count) * 100)}%`
              : "—";
          return el(
            "tr",
            {},
            el("td", {}, t.title),
            el("td", { className: "tabular-nums" }, String(t.attempts_count)),
            el("td", { className: "tabular-nums" }, String(t.correct_count)),
            el("td", { className: "tabular-nums" }, accText),
            el("td", { className: "tabular-nums" }, t.attempts_count > 0 ? `${Math.round(t.mastery_score * 100)}%` : "Unassessed"),
            el("td", {}, el("span", { className: statusBadgeClass(t.status) }, t.status)),
          );
        });
        root.appendChild(
          el(
            "details",
            { className: "analytics-section card" },
            el(
              "summary",
              { className: "quiz-sources-box__summary" },
              `View all topics (${summary.allSorted.length}) — Topic Accuracy vs. Mastery`,
            ),
            el(
              "div",
              { className: "analytics-table-wrap mt-2" },
              el(
                "table",
                { className: "analytics-table" },
                el(
                  "thead",
                  {},
                  el(
                    "tr",
                    {},
                    el("th", {}, "Topic"),
                    el("th", {}, "Attempts"),
                    el("th", {}, "Correct"),
                    el("th", {}, "Accuracy"),
                    el("th", {}, "Mastery"),
                    el("th", {}, "Status"),
                  ),
                ),
                el("tbody", {}, ...tableRows),
              ),
            ),
          ),
        );
      }

      root.appendChild(
        el(
          "section",
          { className: "analytics-section card" },
          el(
            "div",
            { className: "plan-day-group__header" },
            el("h2", {}, "Mastery & Accuracy Trend"),
            el("span", { className: trendMeta.cls }, trendMeta.label),
          ),
          renderTrendChart(history.points),
        ),
      );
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

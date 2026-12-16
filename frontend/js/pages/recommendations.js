import { api } from "../api.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, renderShell } from "../shell.js";
import { setSubmitting } from "../ui/form.js";
import { findNextFreeGlobalSlot, formatLocalIsoDate } from "../ui/planner-calendar.js";
import { showToast } from "../ui/toast.js";

const SP_HANDOFF_KEY = "intellilearn.sp_handoff";

const REASON_LABELS = {
  start_here: "Start here",
  unlocked_next: "Unlocked next",
  challenge_topic: "Challenge",
  exam_urgent: "Exam soon",
  stale_mastery: "Needs revision",
  unassessed_topic: "Unassessed topic",
  no_ready_material: "No ready material",
  weak_mastery: "Weak mastery",
  prerequisite_gap: "Prerequisite gap",
  developing_mastery: "Developing mastery",
  maintain_strong_mastery: "Mastered",
  recurring_mistakes: "Recent mistakes",
};

function recTypeLabel(type) {
  if (type === "assess_topic") return "Assess topic";
  if (type === "review_topic") return "Review topic";
  if (type === "study_material") return "Study material";
  if (type === "practice_quiz") return "Practice quiz";
  return type;
}

function isoToday() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function formatComponents(comps) {
  if (!comps || typeof comps !== "object") return [];
  const items = [];
  const attempts = typeof comps.attempts_count === "number" ? Math.round(comps.attempts_count) : null;
  if (attempts === 0) {
    items.push("No quiz attempts yet");
  } else {
    if (typeof comps.accuracy === "number") items.push(`Accuracy ${Math.round(comps.accuracy * 100)}%`);
    if (typeof comps.weakness === "number" && comps.weakness > 0) items.push(`Weakness ${Math.round(comps.weakness * 100)}%`);
  }
  if (typeof comps.ready_materials === "number") {
    const mats = Math.round(comps.ready_materials);
    items.push(`${mats} ready material${mats === 1 ? "" : "s"}`);
  }
  if (typeof comps.prereq_gap === "number" && comps.prereq_gap > 0) {
    items.push(`Prereq gap +${Math.round(comps.prereq_gap * 100)}%`);
  }
  if (typeof comps.staleness === "number" && comps.staleness > 0 && attempts !== 0) {
    items.push(`Recency +${Math.round(comps.staleness * 100)}%`);
  }
  if (typeof comps.recent_mistakes === "number" && comps.recent_mistakes > 0) {
    items.push(`Mistakes: ${Math.round(comps.recent_mistakes)}`);
  }
  if (typeof comps.pending_plan_tasks === "number" && comps.pending_plan_tasks > 0) {
    items.push(`Plan tasks: ${Math.round(comps.pending_plan_tasks)}`);
  }
  return items;
}

function difficultyLabel(complexity) {
  if (complexity === "low") return "Easy";
  if (complexity === "high") return "Hard";
  return "Medium";
}

function renderExamEvidenceSection(rec) {
  const matEv = rec.material_exam_evidence || {};
  const extEv = rec.external_exam_evidence || {};
  const nodes = [];

  if (Array.isArray(matEv.signals) && matEv.signals.length > 0) {
    const scorePct = typeof matEv.score === "number" ? ` (confidence ${Math.round(matEv.score * 100)}%)` : "";
    nodes.push(
      el(
        "div",
        { className: "sp-source-item__meta" },
        `Uploaded-material evidence${scorePct}: ${matEv.signals.join(" · ")}`,
      ),
    );
  }

  if (extEv.status === "available" && Array.isArray(extEv.sources) && extEv.sources.length > 0) {
    const conf = typeof extEv.confidence === "number" ? ` (confidence ${Math.round(extEv.confidence * 100)}%)` : "";
    const links = [];
    extEv.sources.slice(0, 2).forEach((src, i) => {
      if (i > 0) links.push(document.createTextNode(", "));
      if (src.url && /^https?:\/\//i.test(src.url)) {
        links.push(
          el("a", { href: src.url, target: "_blank", rel: "noopener noreferrer", className: "auth-link" }, src.title || src.url),
        );
      } else {
        links.push(document.createTextNode(src.title || "External source"));
      }
    });
    nodes.push(
      el(
        "div",
        { className: "sp-source-item__meta" },
        `External web research evidence${conf}: `,
        ...links,
      ),
    );
  } else if (extEv.status === "unavailable") {
    nodes.push(
      el(
        "div",
        { className: "sp-source-item__meta" },
        `External web research evidence: ${extEv.note || "Unavailable offline"}`,
      ),
    );
  }

  return nodes;
}

export async function renderRecommendationsPage(root, courseId) {
  clearEl(root);
  root.appendChild(el("div", { className: "loading-state" }, "Loading recommendations…"));

  let autoRefreshedOnce = false;

  const loadAndRender = async () => {
    try {
      let [course, recRes, topicsRes] = await Promise.all([
        api.getCourse(courseId),
        api.listRecommendations(courseId, "active"),
        api.listTopics(courseId, false).catch(() => ({ items: [] })),
      ]);

      const nonDefaultTopics = (topicsRes.items || []).filter(
        (t) => !(t.is_default && String(t.title || "").trim().toLowerCase() === "general"),
      );
      if (!autoRefreshedOnce && (recRes.items || []).length === 0 && nonDefaultTopics.length > 0) {
        autoRefreshedOnce = true;
        const refreshed = await api.refreshRecommendations(courseId).catch(() => null);
        if (refreshed && Array.isArray(refreshed.items)) {
          recRes = { items: refreshed.items };
        }
      }
      const topicById = new Map((topicsRes.items || []).map((t) => [t.id, t]));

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

      const examEvBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          onClick: async () => {
            setSubmitting(examEvBtn, true, "Checking…");
            try {
              const res = await api.refreshExamEvidence(courseId);
              showToast(
                `Checked ${res.updated_topics} topic(s): ${res.available_count} with web sources, ${res.unavailable_count} unavailable.`,
                "info",
              );
              await loadAndRender();
            } catch (err) {
              showToast(err.message, "error", err.requestId);
              setSubmitting(examEvBtn, false);
            }
          },
        },
        "Check web exam evidence",
      );

      root.appendChild(
        el(
          "div",
          { className: "page-header" },
          el(
            "div",
            {},
            el("h1", { className: "page-title" }, "What to Study Next"),
            el(
              "p",
              { className: "page-subtitle" },
              `Personalised study guidance for ${course.title} based on your notes, quiz accuracy, study sessions, and upcoming exams.`,
            ),
          ),
          el("div", { className: "page-actions" }, examEvBtn, refreshBtn),
        ),
      );

      if (recRes.items.length === 0) {
        root.appendChild(
          el(
            "div",
            { className: "empty-state" },
            el("p", {}, "No recommendations yet. Upload a PDF material or add topics to get personalised next steps."),
            el("a", { href: `#/courses/${courseId}/materials`, className: "btn btn--primary btn--sm" }, "Go to Materials"),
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

        const studyPartnerBtn = el(
          "button",
          {
            type: "button",
            className: "btn btn--sm",
            onClick: () => {
              try {
                sessionStorage.setItem(
                  SP_HANDOFF_KEY,
                  JSON.stringify({
                    courseId,
                    topicId: rec.topic_id || "",
                    questionText: `Please help me review "${rec.topic_title}" using my course materials. Reason: ${rec.explanation}`,
                  }),
                );
              } catch {
                /* ignore */
              }
              window.location.hash = `#/courses/${courseId}/study-partner`;
            },
          },
          "Ask Study Partner",
        );

        const addToPlanBtn = rec.topic_id
          ? el(
              "button",
              {
                type: "button",
                className: "btn btn--sm",
                onClick: async () => {
                  setSubmitting(addToPlanBtn, true, "Adding…");
                  try {
                    const today = formatLocalIsoDate();
                    const [avail, sessRes] = await Promise.all([
                      api.getAvailability(),
                      api.listGlobalSessions({ start_date: today }),
                    ]);
                    const sType =
                      rec.rec_type === "practice_quiz" || rec.rec_type === "assess_topic"
                        ? "practice"
                        : rec.rec_type === "revise_topic"
                          ? "revision"
                          : "learning";
                    const existingPending = (sessRes.items || []).find(
                      (s) =>
                        s.topic_id === rec.topic_id &&
                        s.session_type === sType &&
                        s.status === "pending" &&
                        s.session_date >= today,
                    );
                    if (existingPending) {
                      showToast(
                        `Already scheduled on ${existingPending.session_date} (${String(existingPending.start_time).slice(0, 5)}).`,
                        "info",
                      );
                      return;
                    }
                    const duration = Math.max(
                      15,
                      Math.min(90, Number(avail?.preferences?.preferred_session_minutes || 45)),
                    );
                    const slot = findNextFreeGlobalSlot({
                      avail,
                      existingSessions: sessRes.items || [],
                      startIso: today,
                      durationMinutes: duration,
                    });
                    await api.createGlobalSession({
                      course_id: courseId,
                      topic_id: rec.topic_id,
                      session_date: slot.session_date,
                      start_time: `${slot.start_time}:00`,
                      end_time: `${slot.end_time}:00`,
                      session_type: sType,
                      title: `${recTypeLabel(rec.rec_type)}: ${rec.topic_title}`.slice(0, 255),
                      purpose: rec.explanation ? rec.explanation.slice(0, 950) : null,
                    });
                    showToast(
                      `Scheduled for ${slot.session_date} (${slot.start_time}–${slot.end_time}) in Study Plan & Global Timetable.`,
                      "success",
                    );
                  } catch (err) {
                    showToast(err.message, "error", err.requestId);
                  } finally {
                    setSubmitting(addToPlanBtn, false);
                  }
                },
              },
              "Add to Study Plan",
            )
          : null;

        const targetHref =
          rec.rec_type === "study_material"
            ? `#/courses/${courseId}/materials`
            : `#/courses/${courseId}/quizzes`;
        const targetLabel = rec.rec_type === "study_material" ? "Review Material" : "Practice Quiz";

        const reasonBadges = (rec.reason_codes || []).map((code) =>
          el("span", { className: code === "recurring_mistakes" || code === "weak_mastery" ? "badge badge--warn" : "badge" }, REASON_LABELS[code] || code),
        );
        const evidenceItems =
          Array.isArray(rec.evidence_items) && rec.evidence_items.length > 0
            ? rec.evidence_items
            : formatComponents(rec.score_components);
        const relationParts = [];
        if (Array.isArray(rec.prerequisite_titles) && rec.prerequisite_titles.length > 0) {
          relationParts.push(`Requires: ${rec.prerequisite_titles.join(", ")}`);
        }
        if (Array.isArray(rec.unlocks_titles) && rec.unlocks_titles.length > 0) {
          relationParts.push(`Unlocks: ${rec.unlocks_titles.join(", ")}`);
        }

        const topicObj = topicById.get(rec.topic_id);
        const firstPrereqId = topicObj?.prerequisite_topic_ids?.[0] || null;
        const firstPrereq = firstPrereqId ? topicById.get(firstPrereqId) : null;
        const learnPrereqBtn =
          (rec.reason_codes || []).includes("prerequisite_gap") && firstPrereq
            ? el(
                "button",
                {
                  type: "button",
                  className: "btn btn--sm",
                  onClick: () => {
                    try {
                      sessionStorage.setItem(
                        SP_HANDOFF_KEY,
                        JSON.stringify({
                          courseId,
                          topicId: firstPrereq.id,
                          questionText: `Before studying "${rec.topic_title}", please explain the prerequisite topic "${firstPrereq.title}" using my course materials.`,
                        }),
                      );
                    } catch {
                      /* ignore */
                    }
                    window.location.hash = `#/courses/${courseId}/study-partner`;
                  },
                },
                `Learn prerequisite: ${firstPrereq.title}`,
              )
            : null;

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
                el("span", { className: "badge badge--accent" }, rec.category_label || recTypeLabel(rec.rec_type)),
                el("span", { className: "badge" }, rec.priority_label || "Recommended next"),
                rec.complexity ? el("span", { className: "badge" }, `Difficulty: ${difficultyLabel(rec.complexity)}`) : null,
                rec.estimated_minutes ? el("span", { className: "badge" }, `~${rec.estimated_minutes} min`) : null,
              ),
            ),
            el("p", { className: "page-subtitle" }, rec.explanation),
            rec.next_action
              ? el("div", { className: "sp-source-item__meta" }, `Next step: ${rec.next_action}`)
              : null,
            relationParts.length > 0
              ? el("div", { className: "sp-source-item__meta" }, relationParts.join(" · "))
              : null,
            reasonBadges.length > 0 ? el("div", { className: "course-card__meta" }, ...reasonBadges) : null,
            evidenceItems.length > 0
              ? el("div", { className: "sp-source-item__meta" }, `Why this is suggested: ${evidenceItems.join(" · ")}`)
              : null,
            ...renderExamEvidenceSection(rec),
              el(
                "div",
                { className: "page-actions" },
                el("a", { href: targetHref, className: "btn btn--primary btn--sm" }, targetLabel),
                learnPrereqBtn,
                studyPartnerBtn,
                el("a", { href: "#/timetable", className: "btn btn--sm" }, "Global Timetable"),
                addToPlanBtn,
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

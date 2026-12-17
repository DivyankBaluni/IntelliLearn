import { api } from "../api.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, filterDisplayTopics, renderShell } from "../shell.js";
import { createField, setSubmitting } from "../ui/form.js";
import { attachHoldToConfirm } from "../ui/hold-confirm.js";
import { closeModal, openModal } from "../ui/modal.js";
import { showToast } from "../ui/toast.js";

const SP_HANDOFF_KEY = "intellilearn.sp_handoff";

function quizStatusBadge(status) {
  if (status === "ready") return "badge badge--success";
  if (status === "failed") return "badge badge--danger";
  return "badge badge--warn";
}

function openDeleteQuizModal(quiz, onDeleted) {
  const btn = el("button", { type: "button", className: "btn btn--danger" }, "Delete quiz");
  attachHoldToConfirm(btn, {
    label: "Delete quiz",
    durationMs: 2500,
    holdingPrefix: "Deleting",
    armedLabel: "Press Enter again to delete",
    busyLabel: "Deleting…",
    onConfirm: async () => {
      try {
        await api.deleteQuiz(quiz.id);
        closeModal();
        showToast("Quiz deleted.", "success");
        await onDeleted();
      } catch (err) {
        showToast(err.message, "error", err.requestId);
      }
    },
  });
  openModal({
    title: "Delete quiz",
    content: el(
      "div",
      {},
      el("p", {}, `Delete "${quiz.title}" and all of its attempts?`),
      el(
        "div",
        { className: "modal__actions" },
        el("button", { type: "button", className: "btn", onClick: closeModal }, "Cancel"),
        btn,
      ),
    ),
  });
}

async function loadChunkLookup(readyMaterials) {
  const map = new Map();
  if (!readyMaterials || readyMaterials.length === 0) return map;
  const pages = await Promise.all(
    readyMaterials.map((m) =>
      api
        .listMaterialChunks(m.id, 100, 0)
        .then((res) => ({ material: m, chunks: res.items || [] }))
        .catch(() => ({ material: m, chunks: [] })),
    ),
  );
  for (const { material, chunks } of pages) {
    for (const ch of chunks) {
      map.set(ch.id, {
        materialTitle: material.title,
        pageStart: ch.page_start,
        pageEnd: ch.page_end,
        content: ch.content,
      });
    }
  }
  return map;
}

function openExplainInStudyPartner(courseId, item, resolvedSources) {
  const letters = ["A", "B", "C", "D"];
  const optionsText = item.options
    .map((opt, idx) => `${letters[idx]}. ${opt}`)
    .join("\n");
  const selectedText =
    item.selected_index === null || item.selected_index === undefined
      ? "Skipped (no answer selected)"
      : `${letters[item.selected_index]}. ${item.options[item.selected_index]}`;
  const correctText = `${letters[item.correct_index]}. ${item.options[item.correct_index]}`;

  const promptLines = [
    `Please explain this quiz question using my course materials (and clearly state if the concept is not covered in my notes):`,
    ``,
    `Question: ${item.question_text}`,
    `Options:\n${optionsText}`,
    `My answer: ${selectedText}`,
    `Correct answer: ${correctText}`,
  ];
  if (resolvedSources.length > 0) {
    const refs = resolvedSources
      .map((s) => `${s.materialTitle} (${s.pageStart === s.pageEnd ? `p. ${s.pageStart}` : `pp. ${s.pageStart}–${s.pageEnd}`})`)
      .join(", ");
    promptLines.push(`Referenced source(s): ${refs}`);
  }

  try {
    sessionStorage.setItem(
      SP_HANDOFF_KEY,
      JSON.stringify({
        courseId,
        topicId: item.topic_id || "",
        questionText: promptLines.join("\n"),
      }),
    );
  } catch {
    /* ignore storage errors */
  }
  window.location.hash = `#/courses/${courseId}/study-partner`;
}

async function renderResultView(root, courseId, result, topicTitleById, readyMaterials, onBack) {
  clearEl(root);
  root.appendChild(el("div", { className: "loading-state" }, "Loading quiz results…"));

  const hasChunkIds = (result.results || []).some(
    (item) => Array.isArray(item.source_chunk_ids) && item.source_chunk_ids.length > 0,
  );
  const chunkLookup = hasChunkIds ? await loadChunkLookup(readyMaterials) : new Map();

  clearEl(root);

  root.appendChild(
    el(
      "div",
      { className: "page-header" },
      el(
        "div",
        {},
        el("h1", { className: "page-title" }, "Quiz Results"),
        el(
          "p",
          { className: "page-subtitle" },
          `Score: ${result.score}/${result.max_score} (${result.percentage}%) · ${result.duration_seconds}s`,
        ),
      ),
      el(
        "div",
        { className: "page-actions" },
        el("button", { type: "button", className: "btn btn--primary btn--sm", onClick: onBack }, "Back to Quizzes"),
      ),
    ),
  );

  if (result.mastery_update && result.mastery_update.length > 0) {
    const masteryCards = el(
      "div",
      { className: "stats-row" },
      ...result.mastery_update.map((m) => {
        const beforePct = Math.round(m.before * 100);
        const afterPct = Math.round(m.after * 100);
        const diff = afterPct - beforePct;
        const diffStr = diff >= 0 ? `+${diff}%` : `${diff}%`;
        return el(
          "div",
          { className: "card" },
          el("div", { className: "stat-card__label" }, topicTitleById.get(m.topic_id) || "Topic Mastery"),
          el("div", { className: "stat-card__value" }, `${afterPct}% (${diffStr})`),
          el("div", { className: "page-subtitle" }, `Confidence ${Math.round(m.confidence * 100)}% · ${m.estimator}`),
        );
      }),
    );
    root.appendChild(masteryCards);
  }

  const list = el("div", { className: "quiz-results-list" });
  result.results.forEach((item, idx) => {
    const optionRows = item.options.map((opt, optIdx) => {
      let cls = "quiz-option-review";
      let tag = "";
      if (optIdx === item.correct_index) {
        cls += " is-correct";
        tag = " (Correct)";
      } else if (optIdx === item.selected_index && !item.is_correct) {
        cls += " is-wrong";
        tag = " (Your answer)";
      }
      return el("div", { className: cls }, `${String.fromCharCode(65 + optIdx)}. ${opt}${tag}`);
    });

    const resolvedSources = (item.source_chunk_ids || [])
      .map((cid) => chunkLookup.get(cid))
      .filter(Boolean);

    const sourceBlock =
      resolvedSources.length > 0
        ? el(
            "details",
            { className: "quiz-sources-box" },
            el(
              "summary",
              { className: "quiz-sources-box__summary" },
              `Source evidence (${resolvedSources.length})`,
            ),
            el(
              "div",
              { className: "quiz-sources-box__list" },
              ...resolvedSources.map((src) => {
                const pages =
                  src.pageStart === src.pageEnd
                    ? `p. ${src.pageStart}`
                    : `pp. ${src.pageStart}–${src.pageEnd}`;
                return el(
                  "div",
                  { className: "sp-source-item" },
                  el(
                    "div",
                    { className: "sp-source-item__summary" },
                    el("strong", { className: "sp-source-item__title" }, src.materialTitle),
                    el("span", { className: "sp-source-item__meta" }, pages),
                  ),
                  el("p", { className: "sp-source-item__snippet" }, src.content),
                );
              }),
            ),
          )
        : el(
            "p",
            { className: "sp-source-item__meta" },
            "No supporting source excerpt available for this question.",
          );

    const explainBtn = el(
      "button",
      {
        type: "button",
        className: item.is_correct ? "btn btn--sm" : "btn btn--primary btn--sm",
        onClick: () => openExplainInStudyPartner(courseId, item, resolvedSources),
      },
      "Explain in Study Partner",
    );

    list.appendChild(
      el(
        "article",
        { className: "card quiz-question-card" },
        el(
          "div",
          { className: "quiz-question-card__head" },
          el("strong", {}, `Q${idx + 1}. ${item.question_text}`),
          el(
            "span",
            { className: item.is_correct ? "badge badge--success" : "badge badge--danger" },
            item.is_correct ? "Correct" : item.selected_index === null ? "Skipped" : "Incorrect",
          ),
        ),
        el("div", { className: "quiz-options-stack" }, ...optionRows),
        el("p", { className: "page-subtitle" }, `Explanation: ${item.explanation}`),
        sourceBlock,
        el("div", { className: "page-actions" }, explainBtn),
      ),
    );
  });
  root.appendChild(list);
}

function renderAttemptView(root, courseId, quizDetail, attempt, topicTitleById, readyMaterials, onBack) {
  clearEl(root);
  const selectedByQid = new Map();
  const timeByQid = new Map();
  let lastActionMs = Date.now();

  root.appendChild(
    el(
      "div",
      { className: "page-header" },
      el(
        "div",
        {},
        el("h1", { className: "page-title" }, quizDetail.title),
        el("p", { className: "page-subtitle" }, `${quizDetail.questions.length} questions · ${quizDetail.difficulty}`),
      ),
      el(
        "div",
        { className: "page-actions" },
        el("button", { type: "button", className: "btn btn--sm", onClick: onBack }, "Back"),
      ),
    ),
  );

  const submitBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Submit quiz");
  const form = el(
    "form",
    {
      className: "quiz-attempt-form",
      onSubmit: async (evt) => {
        evt.preventDefault();
        setSubmitting(submitBtn, true, "Grading…");
        const answers = [];
        for (const q of quizDetail.questions) {
          if (selectedByQid.has(q.id)) {
            answers.push({
              question_id: q.id,
              selected_index: selectedByQid.get(q.id),
              time_taken_seconds: timeByQid.get(q.id) ?? 1,
            });
          }
        }
        try {
          const result = await api.submitAttempt(attempt.id, { answers });
          showToast(`Submitted! Score: ${result.score}/${result.max_score}`, "success");
          await renderResultView(root, courseId, result, topicTitleById, readyMaterials, onBack);
        } catch (err) {
          showToast(err.message, "error", err.requestId);
          setSubmitting(submitBtn, false);
        }
      },
    },
  );

  quizDetail.questions.forEach((q, idx) => {
    const opts = q.options.map((optText, optIdx) => {
      const radio = el("input", {
        type: "radio",
        name: `q-${q.id}`,
        value: String(optIdx),
        onChange: () => {
          const nowMs = Date.now();
          const deltaSec = Math.max(1, Math.min(3600, Math.round((nowMs - lastActionMs) / 1000)));
          lastActionMs = nowMs;
          selectedByQid.set(q.id, optIdx);
          timeByQid.set(q.id, deltaSec);
        },
      });
      return el(
        "label",
        { className: "quiz-option-label" },
        radio,
        el("span", {}, `${String.fromCharCode(65 + optIdx)}. ${optText}`),
      );
    });

    form.appendChild(
      el(
        "fieldset",
        { className: "card quiz-question-card" },
        el("legend", { className: "quiz-question-legend" }, `Q${idx + 1}. ${q.question_text}`),
        el(
          "div",
          { className: "course-card__meta" },
          el("span", { className: "badge" }, q.difficulty),
          el("span", { className: "badge" }, topicTitleById.get(q.topic_id) || "Topic"),
        ),
        el("div", { className: "quiz-options-stack" }, ...opts),
      ),
    );
  });

  form.appendChild(el("div", { className: "page-actions" }, submitBtn));
  root.appendChild(form);
}

export async function renderQuizzesPage(root, courseId) {
  let pollTimer = null;
  let disposed = false;

  const cleanup = () => {
    disposed = true;
    if (pollTimer) {
      window.clearTimeout(pollTimer);
      pollTimer = null;
    }
    window.removeEventListener("hashchange", cleanup);
  };
  window.addEventListener("hashchange", cleanup);

  clearEl(root);
  root.appendChild(el("div", { className: "loading-state" }, "Loading quizzes…"));

  const loadAndRender = async () => {
    if (pollTimer) {
      window.clearTimeout(pollTimer);
      pollTimer = null;
    }
    try {
      const [course, topicsRes, matsPage, quizzesPage] = await Promise.all([
        api.getCourse(courseId),
        api.listTopics(courseId, false),
        api.listMaterials(courseId),
        api.listQuizzes(courseId),
      ]);
      if (disposed) return;

      renderShell({
        courseId,
        courseTitle: course.title,
        section: "quizzes",
        sectionLabel: "Quizzes",
      });
      announcePage("Quizzes", course.title);

      const topicTitleById = new Map(topicsRes.items.map((t) => [t.id, t.title]));
      const readyMaterials = matsPage.items.filter((m) => m.status === "ready");
      clearEl(root);

      root.appendChild(
        el(
          "div",
          { className: "page-header" },
          el(
            "div",
            {},
            el("h1", { className: "page-title" }, "Quizzes"),
            el("p", { className: "page-subtitle" }, `Generate and take practice quizzes grounded in ${course.title} materials.`),
          ),
        ),
      );

      if (readyMaterials.length === 0) {
        root.appendChild(
          el(
            "div",
            { className: "empty-state" },
            el("p", {}, "No ready materials yet. Upload a PDF before generating a quiz."),
            el("a", { href: `#/courses/${courseId}/materials`, className: "btn btn--primary btn--sm" }, "Go to Materials"),
          ),
        );
        return;
      }

      const readyTopicIds = new Set(readyMaterials.map((m) => m.topic_id));
      const visibleTopics = filterDisplayTopics(topicsRes.items, readyTopicIds);
      const isTopicReady = (t) => Boolean(t.has_ready_content) || readyTopicIds.has(t.id);
      const topicSelect = el(
        "select",
        { id: "qz-topic", name: "topic_id", className: "select" },
        el("option", { value: "" }, "All topics"),
        ...visibleTopics.map((t) =>
          el(
            "option",
            { value: t.id, disabled: !isTopicReady(t) },
            isTopicReady(t) ? t.title : `${t.title} (no ready materials)`,
          ),
        ),
      );
      const materialSelect = el(
        "select",
        { id: "qz-material", name: "material_id", className: "select" },
        el("option", { value: "" }, "All ready materials"),
        ...readyMaterials.map((m) => el("option", { value: m.id }, m.title)),
      );
      topicSelect.addEventListener("change", () => {
        const chosenTopic = topicSelect.value;
        const scopedMats = chosenTopic
          ? readyMaterials.filter(
              (m) =>
                m.topic_id === chosenTopic ||
                (Array.isArray(m.classification_summary?.topic_ids) &&
                  m.classification_summary.topic_ids.includes(chosenTopic)),
            )
          : readyMaterials;
        clearEl(materialSelect);
        materialSelect.appendChild(el("option", { value: "" }, "All ready materials"));
        for (const m of scopedMats) {
          materialSelect.appendChild(el("option", { value: m.id }, m.title));
        }
      });
      const countInput = el("input", {
        id: "qz-count",
        type: "number",
        className: "input",
        min: 1,
        max: 20,
        value: 5,
      });
      const diffSelect = el(
        "select",
        { id: "qz-diff", name: "difficulty", className: "select" },
        el("option", { value: "mixed" }, "Mixed"),
        el("option", { value: "easy" }, "Easy"),
        el("option", { value: "medium" }, "Medium"),
        el("option", { value: "hard" }, "Hard"),
      );
      const titleInput = el("input", {
        id: "qz-title",
        className: "input",
        maxLength: 200,
        placeholder: "Optional title",
      });
      const generalCheck = el("input", {
        id: "qz-general-knowledge",
        type: "checkbox",
        checked: false,
      });
      const generalToggle = el(
        "label",
        { className: "sp-toggle", title: "When off, questions come strictly from your uploaded materials. When on, general knowledge may fill coverage gaps only." },
        generalCheck,
        el("span", {}, "Allow general knowledge fallback (coverage gaps only)"),
      );
      const genBtn = el("button", { type: "submit", className: "btn btn--primary" }, "Generate quiz");

      root.appendChild(
        el(
          "form",
          {
            className: "card upload-panel",
            onSubmit: async (evt) => {
              evt.preventDefault();
              setSubmitting(genBtn, true, "Generating…");
              try {
                await api.createQuiz(courseId, {
                  topic_id: topicSelect.value || null,
                  material_ids: materialSelect.value ? [materialSelect.value] : [],
                  num_questions: Number(countInput.value) || 5,
                  difficulty: diffSelect.value,
                  title: titleInput.value.trim() || null,
                  allow_general_knowledge: generalCheck.checked,
                });
                showToast("Quiz generation started.", "success");
                await loadAndRender();
              } catch (err) {
                showToast(err.message, "error", err.requestId);
                setSubmitting(genBtn, false);
              }
            },
          },
          el(
            "div",
            { className: "upload-form-row" },
            createField({ id: "qz-topic", label: "Topic scope", control: topicSelect }),
            createField({ id: "qz-material", label: "Material scope", control: materialSelect }),
            createField({ id: "qz-count", label: "Questions (1–20)", control: countInput }),
            createField({ id: "qz-diff", label: "Difficulty", control: diffSelect }),
            createField({ id: "qz-title", label: "Title (optional)", control: titleInput }),
            el("div", { className: "form-field" }, genBtn),
          ),
          el("div", { className: "mt-2" }, generalToggle),
        ),
      );

      if (quizzesPage.items.length === 0) {
        root.appendChild(el("div", { className: "empty-state" }, "No quizzes yet. Generate your first quiz above."));
        return;
      }

      const list = el("div", { className: "material-list" });
      let hasGenerating = false;

      for (const qz of quizzesPage.items) {
        if (qz.status === "generating") hasGenerating = true;
        const actions = el("div", { className: "page-actions" });

        if (qz.status === "ready") {
          const takeBtn = el(
            "button",
            {
              type: "button",
              className: "btn btn--primary btn--sm",
              onClick: async () => {
                setSubmitting(takeBtn, true, "Starting…");
                try {
                  const detail = await api.getQuiz(qz.id);
                  const attempts = await api.listAttempts(qz.id);
                  const open = attempts.items.find((a) => a.status === "in_progress");
                  const attempt = open || (await api.startAttempt(qz.id));
                  cleanup();
                  renderAttemptView(root, courseId, detail, attempt, topicTitleById, readyMaterials, () =>
                    renderQuizzesPage(root, courseId),
                  );
                } catch (err) {
                  showToast(err.message, "error", err.requestId);
                  setSubmitting(takeBtn, false);
                }
              },
            },
            "Take quiz",
          );
          actions.appendChild(takeBtn);

          const lastBtn = el(
            "button",
            {
              type: "button",
              className: "btn btn--sm",
              onClick: async () => {
                try {
                  const attempts = await api.listAttempts(qz.id);
                  const sub = attempts.items.find((a) => a.status === "submitted");
                  if (!sub) {
                    showToast("No submitted attempt for this quiz yet.", "info");
                    return;
                  }
                  const res = await api.getAttempt(sub.id);
                  cleanup();
                  await renderResultView(root, courseId, res, topicTitleById, readyMaterials, () =>
                    renderQuizzesPage(root, courseId),
                  );
                } catch (err) {
                  showToast(err.message, "error", err.requestId);
                }
              },
            },
            "Last result",
          );
          actions.appendChild(lastBtn);
        }

        actions.appendChild(
          el(
            "button",
            {
              type: "button",
              className: "btn btn--danger btn--sm",
              onClick: () => openDeleteQuizModal(qz, loadAndRender),
            },
            "Delete",
          ),
        );

        list.appendChild(
          el(
            "div",
            { className: "material-row" },
            el(
              "div",
              {},
              el("strong", {}, qz.title),
              el(
                "div",
                { className: "course-card__meta" },
                el("span", { className: quizStatusBadge(qz.status) }, qz.status),
                el("span", { className: "badge" }, qz.difficulty),
                el("span", {}, `${qz.requested_count} questions`),
                qz.topic_id ? el("span", { className: "badge" }, topicTitleById.get(qz.topic_id) || "Topic") : null,
                qz.error_message ? el("span", { className: "badge badge--danger" }, qz.error_message) : null,
              ),
            ),
            actions,
          ),
        );
      }

      root.appendChild(list);

      if (hasGenerating && !disposed) {
        pollTimer = window.setTimeout(loadAndRender, 2000);
      }
    } catch (err) {
      if (disposed) return;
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

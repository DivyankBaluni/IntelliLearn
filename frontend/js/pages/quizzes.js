import { api } from "../api.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, renderShell } from "../shell.js";
import { createField, setSubmitting } from "../ui/form.js";
import { closeModal, openModal } from "../ui/modal.js";
import { showToast } from "../ui/toast.js";

function quizStatusBadge(status) {
  if (status === "ready") return "badge badge--success";
  if (status === "failed") return "badge badge--danger";
  return "badge badge--warn";
}

function openDeleteQuizModal(quiz, onDeleted) {
  const btn = el("button", { type: "button", className: "btn btn--danger" }, "Delete quiz");
  btn.addEventListener("click", async () => {
    setSubmitting(btn, true, "Deleting…");
    try {
      await api.deleteQuiz(quiz.id);
      closeModal();
      showToast("Quiz deleted.", "success");
      await onDeleted();
    } catch (err) {
      showToast(err.message, "error", err.requestId);
      setSubmitting(btn, false);
    }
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

function renderResultView(root, result, topicTitleById, onBack) {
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
      ),
    );
  });
  root.appendChild(list);
}

function renderAttemptView(root, quizDetail, attempt, topicTitleById, onBack) {
  clearEl(root);
  const selectedByQid = new Map();
  const startedMs = Date.now();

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
        const elapsed = Math.max(0, Math.round((Date.now() - startedMs) / 1000));
        const answers = [];
        for (const q of quizDetail.questions) {
          if (selectedByQid.has(q.id)) {
            answers.push({
              question_id: q.id,
              selected_index: selectedByQid.get(q.id),
              time_taken_seconds: elapsed,
            });
          }
        }
        try {
          const result = await api.submitAttempt(attempt.id, { answers });
          showToast(`Submitted! Score: ${result.score}/${result.max_score}`, "success");
          renderResultView(root, result, topicTitleById, onBack);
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
        onChange: () => selectedByQid.set(q.id, optIdx),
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

      const topicSelect = el(
        "select",
        { id: "qz-topic", className: "select" },
        el("option", { value: "" }, "All topics"),
        ...topicsRes.items.map((t) => el("option", { value: t.id }, t.title)),
      );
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
        { id: "qz-diff", className: "select" },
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
                  num_questions: Number(countInput.value) || 5,
                  difficulty: diffSelect.value,
                  title: titleInput.value.trim() || null,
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
            createField({ id: "qz-count", label: "Questions (1–20)", control: countInput }),
            createField({ id: "qz-diff", label: "Difficulty", control: diffSelect }),
            createField({ id: "qz-title", label: "Title (optional)", control: titleInput }),
            el("div", { className: "form-field" }, genBtn),
          ),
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
                  renderAttemptView(root, detail, attempt, topicTitleById, () => renderQuizzesPage(root, courseId));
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
                  renderResultView(root, res, topicTitleById, () => renderQuizzesPage(root, courseId));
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

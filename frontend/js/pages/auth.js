import { api } from "../api.js";
import { productMark } from "../icons.js";
import { clearEl, el } from "../sanitize.js";
import { announcePage, closeDrawer, refreshSidebarData } from "../shell.js";
import { clearSessionState, consumePostLoginRedirect, getState, setSessionHint, setState } from "../state.js";
import { showToast } from "../ui/toast.js";

function parseHashQuery() {
  const hash = window.location.hash || "";
  const idx = hash.indexOf("?");
  if (idx === -1) return new URLSearchParams();
  return new URLSearchParams(hash.slice(idx + 1));
}

function renderAuthShell(root, title, subtitle, contentNodes, footerLinks) {
  closeDrawer();
  const shell = document.getElementById("app-shell");
  if (shell) shell.classList.add("is-auth-screen");
  const sidebar = document.getElementById("app-sidebar");
  if (sidebar) {
    sidebar.hidden = true;
    clearEl(sidebar);
  }
  const topbar = document.getElementById("app-topbar");
  if (topbar) {
    topbar.hidden = true;
    clearEl(topbar);
  }
  const statusBanner = document.getElementById("global-status-banner");
  if (statusBanner) {
    statusBanner.hidden = true;
    clearEl(statusBanner);
  }
  announcePage(title);
  clearEl(root);

  const { backendReachable, backendError } = getState();
  const connectionBanner =
    !backendReachable && backendError
      ? el("div", { className: "auth-error", role: "alert" }, backendError)
      : null;

  const card = el(
    "section",
    { className: "auth-card" },
    el(
      "div",
      { className: "auth-card__brand" },
      productMark(24),
      el("span", { className: "auth-card__wordmark" }, "IntelliLearn"),
    ),
    el("h1", { className: "auth-card__title" }, title),
    subtitle ? el("p", { className: "auth-card__subtitle" }, subtitle) : null,
    connectionBanner,
    ...contentNodes,
    footerLinks.length > 0
      ? el("div", { className: "auth-card__footer" }, ...footerLinks)
      : null,
  );

  root.appendChild(el("div", { className: "auth-shell" }, card));
}

export function renderUnsupportedOriginPage(root, reason) {
  const host = typeof window !== "undefined" && window.location.hostname ? window.location.hostname : "127.0.0.1";
  const uatUrl = `http://${host}:8010/#/login`;
  const hasBanner = !getState().backendReachable && Boolean(getState().backendError);
  renderAuthShell(
    root,
    "Unsupported Preview Origin",
    "This page must be opened through the authenticated IntelliLearn server.",
    [
      hasBanner ? null : el("div", { className: "auth-error", role: "alert" }, reason),
      el("a", { href: uatUrl, className: "btn btn--primary auth-submit" }, `Open IntelliLearn (${uatUrl})`),
    ].filter(Boolean),
    [],
  );
}

export function renderLoginPage(root) {
  const { allowRegistration } = getState();
  const errorBox = el("div", { className: "auth-error", role: "alert", hidden: true });
  const emailInput = el("input", {
    id: "auth-login-email",
    name: "email",
    type: "email",
    className: "input",
    autocomplete: "email",
    required: true,
    placeholder: "student@university.edu",
  });
  const passwordInput = el("input", {
    id: "auth-login-password",
    name: "password",
    type: "password",
    className: "input",
    autocomplete: "current-password",
    required: true,
    placeholder: "Enter your passphrase",
  });
  const submitBtn = el("button", { type: "submit", className: "btn btn--primary auth-submit" }, "Sign in");

  const form = el(
    "form",
    {
      className: "auth-form",
      onSubmit: async (evt) => {
        evt.preventDefault();
        errorBox.hidden = true;
        submitBtn.disabled = true;
        try {
          const session = await api.login({
            email: emailInput.value.trim(),
            password: passwordInput.value,
          });
          const prevUserId = getState().lastSignedInUserId;
          const redirectTarget = consumePostLoginRedirect();
          clearSessionState();
          setSessionHint(true);
          setState({
            accessToken: session.access_token,
            user: session.user,
            lastSignedInUserId: session.user.id,
            signedOutInTab: false,
            backendReachable: true,
            backendError: null,
          });
          const shell = document.getElementById("app-shell");
          if (shell) shell.classList.remove("is-auth-screen");
          await refreshSidebarData();
          showToast(`Welcome back, ${session.user.display_name}.`, "success");
          const allowRedirect = redirectTarget && (!prevUserId || prevUserId === session.user.id);
          window.location.hash = allowRedirect ? `#${redirectTarget}` : "#/courses";
        } catch (err) {
          clearEl(errorBox);
          errorBox.appendChild(document.createTextNode(err.message || "Unable to sign in."));
          if (err?.code === "email_not_verified") {
            errorBox.appendChild(document.createTextNode(" "));
            const targetEmail = encodeURIComponent(emailInput.value.trim());
            errorBox.appendChild(
              el("a", { href: `#/verify-email?email=${targetEmail}`, className: "auth-link" }, "Verify or resend email"),
            );
          }
          errorBox.hidden = false;
        } finally {
          submitBtn.disabled = false;
        }
      },
    },
    errorBox,
    el("label", { className: "field-label", for: "auth-login-email" }, "Email"),
    emailInput,
    el("label", { className: "field-label", for: "auth-login-password" }, "Password"),
    passwordInput,
    submitBtn,
  );

  const links = [
    el("a", { href: "#/forgot-password", className: "auth-link" }, "Forgot password?"),
    el("a", { href: "#/verify-email", className: "auth-link" }, "Verify email"),
  ];
  if (allowRegistration) {
    links.unshift(el("a", { href: "#/register", className: "auth-link" }, "Create account"));
  }

  renderAuthShell(
    root,
    "Sign in to IntelliLearn",
    "Access your subjects, study materials, and personal timetable.",
    [form],
    links,
  );
}

function renderLocalOutboxHelper(container, targetEmail = "", onSelectToken = null, options = {}) {
  if (getState().emailDeliveryMode !== "local_outbox") {
    return;
  }
  const {
    actionRoute = "verify-email",
    actionLabel = "Verify account now",
    matchReset = false,
  } = options || {};
  clearEl(container);
  container.hidden = false;
  container.appendChild(el("strong", {}, "Local development outbox (SMTP not configured)"));
  container.appendChild(
    el(
      "p",
      { className: "sp-source-item__meta" },
      "No emails are sent to Gmail in local dev/test mode. Auth messages are captured here and in data/tmp/dev_outbox.txt.",
    ),
  );
  const itemsWrap = el("div", { className: "stack-sm mt-2" }, el("span", { className: "sp-source-item__meta" }, "Loading outbox…"));
  container.appendChild(itemsWrap);

  api
    .getDevOutbox(targetEmail)
    .then((res) => {
      clearEl(itemsWrap);
      const allItems = (res?.items || []).filter((it) => it.token);
      const isResetItem = (it) =>
        String(it?.verification_link || "").includes("reset-password") ||
        String(it?.subject || "").toLowerCase().includes("reset");
      const items = matchReset ? allItems.filter(isResetItem) : allItems;
      if (items.length === 0) {
        itemsWrap.appendChild(
          el("p", { className: "sp-source-item__meta" }, "No captured token yet. Submit the form above to generate one."),
        );
        return;
      }
      const latest = items[0];
      const isReset = actionRoute === "reset-password" || isResetItem(latest);
      const targetHash = isReset
        ? `#/reset-password?token=${encodeURIComponent(latest.token)}`
        : `#/verify-email?token=${encodeURIComponent(latest.token)}`;
      const btnText = isReset && actionRoute === "reset-password" ? actionLabel : isReset ? "Reset password now" : actionLabel;
      const tokenCode = el("code", { className: "outbox-token-code" }, latest.token);
      const copyBtn = el(
        "button",
        {
          type: "button",
          className: "btn btn--sm",
          onClick: async () => {
            try {
              if (navigator.clipboard?.writeText) {
                await navigator.clipboard.writeText(latest.token);
              }
              showToast("Token copied.", "success");
            } catch {
              showToast("Select and copy the token code directly.", "info");
            }
          },
        },
        "Copy token",
      );
      const openLinkBtn = onSelectToken
        ? el(
            "button",
            {
              type: "button",
              className: "btn btn--primary btn--sm",
              onClick: () => onSelectToken(latest.token),
            },
            "Use token now",
          )
        : el(
            "a",
            {
              href: targetHash,
              className: "btn btn--primary btn--sm",
            },
            btnText,
          );
      itemsWrap.appendChild(
        el(
          "div",
          { className: "stack-sm" },
          el("div", { className: "sp-source-item__meta" }, `Captured for: ${latest.to_email}`),
          tokenCode,
          el("div", { className: "page-actions" }, openLinkBtn, copyBtn),
        ),
      );
    })
    .catch(() => {
      clearEl(itemsWrap);
      itemsWrap.appendChild(el("p", { className: "sp-source-item__meta" }, "Check data/tmp/dev_outbox.txt for the latest verification link."));
    });
}

export function renderRegisterPage(root) {
  const { emailDeliveryMode, emailVerificationRequired } = getState();
  const errorBox = el("div", { className: "auth-error", role: "alert", hidden: true });
  const successBox = el("div", { className: "auth-success", role: "status", hidden: true });
  const outboxBox = el("div", { className: "card card--info auth-outbox-box", hidden: true });
  const devNotice =
    emailVerificationRequired && emailDeliveryMode === "local_outbox"
      ? el(
          "div",
          { className: "card card--info" },
          el("strong", {}, "Local test mode"),
          el(
            "p",
            { className: "sp-source-item__meta" },
            "SMTP is not configured locally, so verification links are stored in the Local Verification Outbox and data/tmp/dev_outbox.txt rather than sent to Gmail.",
          ),
        )
      : null;
  const nameInput = el("input", {
    id: "auth-reg-name",
    name: "display_name",
    type: "text",
    className: "input",
    autocomplete: "name",
    required: true,
    placeholder: "Your name",
  });
  const emailInput = el("input", {
    id: "auth-reg-email",
    name: "email",
    type: "email",
    className: "input",
    autocomplete: "email",
    required: true,
    placeholder: "student@university.edu",
  });
  const passwordInput = el("input", {
    id: "auth-reg-password",
    name: "password",
    type: "password",
    className: "input",
    autocomplete: "new-password",
    minLength: 12,
    required: true,
    placeholder: "At least 12 characters",
  });
  const submitBtn = el("button", { type: "submit", className: "btn btn--primary auth-submit" }, "Create account");

  const form = el(
    "form",
    {
      className: "auth-form",
      onSubmit: async (evt) => {
        evt.preventDefault();
        errorBox.hidden = true;
        successBox.hidden = true;
        submitBtn.disabled = true;
        try {
          const res = await api.register({
            display_name: nameInput.value.trim(),
            email: emailInput.value.trim(),
            password: passwordInput.value,
          });
          setState({ backendReachable: true, backendError: null });
          clearEl(successBox);
          successBox.appendChild(document.createTextNode(res.message));
          if (res.verification_required) {
            successBox.appendChild(document.createTextNode(" "));
            successBox.appendChild(
              el(
                "a",
                {
                  href: `#/verify-email?email=${encodeURIComponent(emailInput.value.trim())}`,
                  className: "auth-link",
                },
                "Open verification page",
              ),
            );
            if (res.email_delivery_mode === "local_outbox") {
              renderLocalOutboxHelper(outboxBox, emailInput.value.trim());
            }
          }
          successBox.hidden = false;
          if (!res.verification_required) {
            setTimeout(() => {
              window.location.hash = "#/login";
            }, 900);
          }
        } catch (err) {
          errorBox.textContent = err.message || "Registration failed.";
          errorBox.hidden = false;
        } finally {
          submitBtn.disabled = false;
        }
      },
    },
    devNotice,
    errorBox,
    successBox,
    outboxBox,
    el("label", { className: "field-label", for: "auth-reg-name" }, "Display name"),
    nameInput,
    el("label", { className: "field-label", for: "auth-reg-email" }, "Email"),
    emailInput,
    el("label", { className: "field-label", for: "auth-reg-password" }, "Password (12+ characters)"),
    passwordInput,
    submitBtn,
  );

  renderAuthShell(
    root,
    "Create your account",
    "Your subjects, notes, quizzes, and timetable stay private to your account.",
    [form],
    [
      el("a", { href: "#/login", className: "auth-link" }, "Already have an account? Sign in"),
      el("a", { href: "#/verify-email", className: "auth-link" }, "Verify email token"),
    ],
  );
}

export function renderVerifyEmailPage(root) {
  const params = parseHashQuery();
  const initialToken = (params.get("token") || "").trim();
  const initialEmail = (params.get("email") || "").trim();
  const { emailDeliveryMode } = getState();
  const errorBox = el("div", { className: "auth-error", role: "alert", hidden: true });
  const successBox = el("div", { className: "auth-success", role: "status", hidden: true });
  const outboxBox = el("div", { className: "card card--info auth-outbox-box", hidden: true });
  const tokenInput = el("input", {
    id: "auth-verify-token",
    name: "token",
    type: "text",
    className: "input",
    autocomplete: "one-time-code",
    value: initialToken,
    required: true,
    placeholder: "Paste verification token",
  });
  const verifyBtn = el("button", { type: "submit", className: "btn btn--primary auth-submit" }, "Verify email");

  const runVerification = async (rawToken) => {
    const clean = String(rawToken || "").trim();
    if (!clean) return;
    errorBox.hidden = true;
    successBox.hidden = true;
    verifyBtn.disabled = true;
    try {
      const res = await api.verifyEmail(clean);
      clearEl(successBox);
      successBox.appendChild(document.createTextNode(`${res.message} `));
      successBox.appendChild(el("a", { href: "#/login", className: "auth-link" }, "Go to Sign in"));
      successBox.hidden = false;
      outboxBox.hidden = true;
    } catch (err) {
      errorBox.textContent = err.message || "Verification token is invalid or expired. Request a new link below.";
      errorBox.hidden = false;
    } finally {
      verifyBtn.disabled = false;
    }
  };

  const form = el(
    "form",
    {
      className: "auth-form",
      onSubmit: async (evt) => {
        evt.preventDefault();
        await runVerification(tokenInput.value);
      },
    },
    errorBox,
    successBox,
    el("label", { className: "field-label", for: "auth-verify-token" }, "Verification token"),
    tokenInput,
    verifyBtn,
  );

  const resendEmail = el("input", {
    id: "auth-resend-email",
    name: "email",
    type: "email",
    className: "input",
    autocomplete: "email",
    value: initialEmail,
    required: true,
    placeholder: "Email to resend verification",
  });
  const resendBtn = el("button", { type: "submit", className: "btn btn--secondary btn--sm" }, "Resend verification");
  const inspectOutboxBtn =
    emailDeliveryMode === "local_outbox"
      ? el(
          "button",
          {
            type: "button",
            className: "btn btn--sm",
            onClick: () =>
              renderLocalOutboxHelper(outboxBox, resendEmail.value.trim(), (tok) => {
                tokenInput.value = tok;
                runVerification(tok);
              }),
          },
          "Check local outbox",
        )
      : null;

  const resendForm = el(
    "form",
    {
      className: "auth-form auth-form--compact",
      onSubmit: async (evt) => {
        evt.preventDefault();
        resendBtn.disabled = true;
        try {
          const res = await api.resendVerification(resendEmail.value.trim());
          showToast(res.message, "info");
          if (emailDeliveryMode === "local_outbox") {
            renderLocalOutboxHelper(outboxBox, resendEmail.value.trim(), (tok) => {
              tokenInput.value = tok;
              runVerification(tok);
            });
          }
        } catch (err) {
          showToast(err.message || "Could not resend.", "error");
        } finally {
          resendBtn.disabled = false;
        }
      },
    },
    el("label", { className: "field-label", for: "auth-resend-email" }, "Need a new verification link?"),
    resendEmail,
    el("div", { className: "page-actions" }, resendBtn, inspectOutboxBtn),
  );

  const subtitle =
    emailDeliveryMode === "local_outbox"
      ? "Local test mode: use your captured verification link/token from the local outbox or data/tmp/dev_outbox.txt."
      : "Enter the verification token sent to your email address.";

  renderAuthShell(
    root,
    "Verify your email",
    subtitle,
    [form, outboxBox, resendForm],
    [el("a", { href: "#/login", className: "auth-link" }, "Back to Sign in")],
  );

  if (initialToken) {
    runVerification(initialToken);
  } else if (emailDeliveryMode === "local_outbox" && initialEmail) {
    renderLocalOutboxHelper(outboxBox, initialEmail, (tok) => {
      tokenInput.value = tok;
      runVerification(tok);
    });
  }
}

export function renderForgotPasswordPage(root) {
  const { emailDeliveryMode } = getState();
  const statusBox = el("div", { className: "auth-success", role: "status", hidden: true });
  const outboxBox = el("div", { className: "card card--info auth-outbox-box", hidden: true });
  const emailInput = el("input", {
    id: "auth-forgot-email",
    name: "email",
    type: "email",
    className: "input",
    autocomplete: "email",
    required: true,
    placeholder: "student@university.edu",
  });
  const submitBtn = el("button", { type: "submit", className: "btn btn--primary auth-submit" }, "Send reset link");

  const form = el(
    "form",
    {
      className: "auth-form",
      onSubmit: async (evt) => {
        evt.preventDefault();
        submitBtn.disabled = true;
        try {
          const email = emailInput.value.trim();
          const res = await api.forgotPassword(email);
          statusBox.textContent = res.message;
          statusBox.hidden = false;
          if (emailDeliveryMode === "local_outbox") {
            renderLocalOutboxHelper(outboxBox, email, null, {
              actionRoute: "reset-password",
              actionLabel: "Reset password now",
              matchReset: true,
            });
          }
        } catch (err) {
          showToast(err.message || "Request failed.", "error");
        } finally {
          submitBtn.disabled = false;
        }
      },
    },
    statusBox,
    outboxBox,
    el("label", { className: "field-label", for: "auth-forgot-email" }, "Email"),
    emailInput,
    submitBtn,
  );

  renderAuthShell(
    root,
    "Reset your password",
    "Enter your account email and we will send a password reset token.",
    [form],
    [
      el("a", { href: "#/reset-password", className: "auth-link" }, "Already have a reset token?"),
      el("a", { href: "#/login", className: "auth-link" }, "Back to Sign in"),
    ],
  );
}

export function renderResetPasswordPage(root) {
  const params = parseHashQuery();
  const errorBox = el("div", { className: "auth-error", role: "alert", hidden: true });
  const successBox = el("div", { className: "auth-success", role: "status", hidden: true });
  const tokenInput = el("input", {
    id: "auth-reset-token",
    name: "token",
    type: "text",
    className: "input",
    autocomplete: "one-time-code",
    value: params.get("token") || "",
    required: true,
    placeholder: "Paste reset token",
  });
  const pwInput = el("input", {
    id: "auth-reset-pw",
    name: "new_password",
    type: "password",
    className: "input",
    autocomplete: "new-password",
    minLength: 12,
    required: true,
    placeholder: "New passphrase (12+ characters)",
  });
  const submitBtn = el("button", { type: "submit", className: "btn btn--primary auth-submit" }, "Update password");

  const form = el(
    "form",
    {
      className: "auth-form",
      onSubmit: async (evt) => {
        evt.preventDefault();
        errorBox.hidden = true;
        successBox.hidden = true;
        submitBtn.disabled = true;
        try {
          const res = await api.resetPassword(tokenInput.value.trim(), pwInput.value);
          successBox.textContent = res.message;
          successBox.hidden = false;
        } catch (err) {
          errorBox.textContent = err.message || "Password reset failed.";
          errorBox.hidden = false;
        } finally {
          submitBtn.disabled = false;
        }
      },
    },
    errorBox,
    successBox,
    el("label", { className: "field-label", for: "auth-reset-token" }, "Reset token"),
    tokenInput,
    el("label", { className: "field-label", for: "auth-reset-pw" }, "New password"),
    pwInput,
    submitBtn,
  );

  renderAuthShell(
    root,
    "Choose a new password",
    "All existing sessions will be signed out after updating your password.",
    [form],
    [el("a", { href: "#/login", className: "auth-link" }, "Back to Sign in")],
  );
}

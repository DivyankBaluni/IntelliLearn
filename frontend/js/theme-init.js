(function () {
  try {
    var mode = localStorage.getItem("intellilearn.theme");
    if (mode === "light" || mode === "dark") {
      document.documentElement.setAttribute("data-theme", mode);
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
  } catch (_err) {
    /* localStorage unavailable; CSS prefers-color-scheme remains active */
  }
})();

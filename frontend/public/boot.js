(function () {
  function showBootError(message) {
    var hint = document.getElementById("boot-hint");
    if (hint) hint.textContent = message;
    var detail = document.getElementById("boot-error");
    if (detail) {
      detail.hidden = false;
      detail.textContent =
        "Android/WebView: " + navigator.userAgent + "\n" + message;
    }
  }
  window.addEventListener("error", function (event) {
    if (document.documentElement.dataset.ready !== "true") {
      var source = event.filename ? "\n" + event.filename + ":" + event.lineno + ":" + event.colno : "";
      var stack = event.error && event.error.stack ? "\n" + event.error.stack : "";
      showBootError("Error al iniciar: " + (event.message || "no se pudo cargar la app.") + source + stack);
    }
  });
  window.addEventListener("unhandledrejection", function (event) {
    if (document.documentElement.dataset.ready !== "true") {
      var reason = event.reason;
      showBootError("Error al iniciar: " + (reason && reason.message ? reason.message : String(reason)));
    }
  });
  window.setTimeout(function () {
    if (document.documentElement.dataset.ready !== "true") {
      showBootError("La app está tardando. Actualiza Android System WebView o reinstala GRIID.");
    }
  }, 20000);
})();

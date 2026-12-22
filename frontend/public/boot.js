(function () {
  var started = Date.now();
  var LOG_KEY = "griid_boot_errors";

  function persist(message) {
    try {
      var line = new Date().toISOString() + " " + message + "\n";
      var previous = localStorage.getItem(LOG_KEY) || "";
      localStorage.setItem(LOG_KEY, (previous + line).slice(-12000));
    } catch (ignored) {
      /* storage may be unavailable */
    }
  }

  function showBootError(message) {
    document.documentElement.dataset.bootError = "true";
    document.documentElement.dataset.ready = "false";
    persist(message);
    var hint = document.getElementById("boot-hint");
    if (hint) {
      hint.textContent =
        "No pudimos abrir GRIID. Revisa tu conexión y toca Reintentar.";
    }
    var retry = document.getElementById("boot-retry");
    if (retry) retry.setAttribute("data-show", "true");
    var diagnostic = document.getElementById("boot-diagnostic");
    if (diagnostic) diagnostic.setAttribute("data-show", "true");
    // El detalle técnico se guarda para safe.html; nunca se pinta encima de la app.
    var detail = document.getElementById("boot-error");
    if (detail) {
      detail.hidden = true;
      detail.textContent =
        "Android/WebView: " + navigator.userAgent + "\n" + message;
    }
  }

  function report(message) {
    if (document.documentElement.dataset.ready === "true") {
      persist(message);
      return;
    }
    if (Date.now() - started < 30000) showBootError(message);
    else persist(message);
  }

  if (window.console && typeof console.error === "function") {
    var originalConsoleError = console.error;
    console.error = function () {
      var parts = [];
      for (var i = 0; i < arguments.length; i += 1) {
        var value = arguments[i];
        parts.push(value && value.stack ? value.stack : String(value));
      }
      persist("[console.error] " + parts.join(" "));
      return originalConsoleError.apply(console, arguments);
    };
  }

  window.addEventListener("error", function (event) {
    var source = event.filename ? "\n" + event.filename + ":" + event.lineno + ":" + event.colno : "";
    var stack = event.error && event.error.stack ? "\n" + event.error.stack : "";
    report("Error al iniciar: " + (event.message || "no se pudo cargar la app.") + source + stack);
  });
  window.addEventListener("unhandledrejection", function (event) {
    var reason = event.reason;
    report("Error al iniciar: " + (reason && reason.message ? reason.message : String(reason)));
  });
  window.setTimeout(function () {
    if (document.documentElement.dataset.ready !== "true") {
      showBootError("La app está tardando más de lo normal. Toca Diagnóstico del WebView para ver el detalle.");
    }
  }, 20000);
})();

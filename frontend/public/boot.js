(function () {
  function showBootError(message) {
    var hint = document.getElementById("boot-hint");
    if (hint) hint.textContent = message;
  }
  window.addEventListener("error", function (event) {
    if (document.documentElement.dataset.ready !== "true") {
      showBootError("Error al iniciar: " + (event.message || "no se pudo cargar la app."));
    }
  });
  window.setTimeout(function () {
    if (document.documentElement.dataset.ready !== "true") {
      showBootError("La app está tardando. Actualiza Android System WebView o reinstala GRIID.");
    }
  }, 12000);
})();

// Fikstür sayfası: gol kutularındaki +/− butonları ve "Kaydedilmedi" uyarısı.
// Kütüphane yok. JS kapalıysa butonlar hidden kalır, form normal çalışır.
(function () {
  var MIN = 0;
  var MAX = 20;

  document.querySelectorAll("[data-predict]").forEach(function (card) {
    var foot = card.querySelector("[data-status]");
    var submit = card.querySelector('button[type="submit"]');

    function markDirty(input) {
      card.classList.add("is-dirty");
      input.classList.remove("is-saved");
      if (foot) {
        foot.className = "missing";
        foot.setAttribute("data-status", "");
        foot.textContent = "Kaydedilmedi";
      }
      if (submit) submit.textContent = "Kaydet";
    }

    card.querySelectorAll(".stepper").forEach(function (stepper) {
      var input = stepper.querySelector(".goal-input");

      stepper.querySelectorAll(".step-btn").forEach(function (btn) {
        btn.hidden = false;
        btn.addEventListener("click", function () {
          var step = Number(btn.getAttribute("data-step"));
          var current = parseInt(input.value, 10);
          // Boş ya da geçersiz kutuda + 1, − 0 yapar.
          var next = isNaN(current) ? (step > 0 ? 1 : 0) : current + step;
          input.value = Math.min(MAX, Math.max(MIN, next));
          markDirty(input);
        });
      });

      input.addEventListener("input", function () { markDirty(input); });
    });
  });
})();

// Fikstür sayfası: gol kutularındaki +/− butonları, "kaydedilmedi" işaretleri ve
// toplu kaydetme çubuğu. Kütüphane yok. JS kapalıysa butonlar hidden kalır,
// "Tümünü kaydet" hep görünür ve form normal çalışır.
(function () {
  var MIN = 0;
  var MAX = 20;
  var form = document.getElementById("predict-form");
  if (!form) return;

  var cards = Array.prototype.slice.call(form.querySelectorAll("[data-predict]"));
  var bar = form.querySelector("[data-savebar]");
  var count = form.querySelector("[data-count]");
  var barButton = bar && bar.querySelector('button[type="submit"]');
  var submitting = false;

  // Her kutunun sayfa açılışındaki (sunucudaki) değeri: input.defaultValue.
  function isChanged(input) {
    return input.value.trim() !== input.defaultValue;
  }

  function refresh() {
    var dirtyCards = 0;
    cards.forEach(function (card) {
      var inputs = card.querySelectorAll(".goal-input");
      var dirty = false;
      inputs.forEach(function (input) {
        var changed = isChanged(input);
        input.classList.toggle("is-changed", changed);
        dirty = dirty || changed;
      });
      card.classList.toggle("is-dirty", dirty);

      var foot = card.querySelector("[data-status]");
      if (foot) {
        if (!foot.hasAttribute("data-original")) foot.setAttribute("data-original", foot.innerHTML);
        if (dirty) foot.textContent = "Kaydedilmedi";
        else foot.innerHTML = foot.getAttribute("data-original");
      }
      if (dirty) dirtyCards += 1;
    });

    if (bar) {
      bar.classList.toggle("is-idle", dirtyCards === 0);
      barButton.disabled = dirtyCards === 0;
      count.textContent = dirtyCards === 0 ? "Değişiklik yok" : dirtyCards + " değişiklik kaydedilmedi";
    }
    return dirtyCards;
  }

  cards.forEach(function (card) {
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
          refresh();
        });
      });

      input.addEventListener("input", refresh);
    });
  });

  form.addEventListener("submit", function () { submitting = true; });

  // Kaydetmeden çıkılırsa tarayıcı kendi uyarısını gösterir.
  window.addEventListener("beforeunload", function (event) {
    if (!submitting && refresh() > 0) {
      event.preventDefault();
      event.returnValue = "";
    }
  });

  refresh();
})();

// Fikstür sayfası: gol kutularındaki +/− butonları, "kaydedilmedi" işaretleri ve
// toplu kaydetme çubuğu, dakikalık geri sayım ve maç başlayınca sayfa yenileme. Kütüphane yok. JS kapalıysa butonlar hidden kalır,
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
  var stale = false; // bir maç başladı ama kaydedilmemiş değişiklik var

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
      if (stale) count.textContent = "Bir maç başladı, sayfayı yenile";
    }
    tick();
    return dirtyCards;
  }

  // Geri sayım: clock.remaining ile aynı biçim ("2 gün 3 sa", "2 sa 14 dk", "9 dk").
  function remaining(ms) {
    var minutes = Math.max(0, Math.floor(ms / 60000));
    var days = Math.floor(minutes / 1440);
    var hours = Math.floor((minutes % 1440) / 60);
    var mins = minutes % 60;
    if (days) return days + " gün " + hours + " sa";
    if (hours) return hours + " sa " + mins + " dk";
    return mins + " dk";
  }

  // Başlama saati data-kickoff'ta (UTC ISO). Yazıları günceller; başlamış maç var mı döner.
  function tick() {
    var started = false;
    form.querySelectorAll("[data-kickoff]").forEach(function (el) {
      var ms = new Date(el.getAttribute("data-kickoff")).getTime() - Date.now();
      if (isNaN(ms)) return;
      el.textContent = remaining(ms);
      if (ms <= 0) started = true;
    });
    return started;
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

  // Her dakika: yazıları yenile. Bir maç başladıysa kaydedilmemiş değişiklik yoksa sayfayı yenile,
  // varsa değişiklikler kaybolmasın diye sadece kaydetme çubuğunda uyar.
  setInterval(function () {
    if (!tick()) return;
    if (refresh() === 0) {
      window.location.reload();
    } else {
      stale = true;
      refresh();
    }
  }, 60000);
})();

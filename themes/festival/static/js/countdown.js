(function () {
  "use strict";

  document
    .querySelectorAll("[data-countdown]")
    .forEach(function (root) {
      const target = new Date(root.dataset.countdownTarget || "");
      const label = root.querySelector(".festival-countdown-label");
      const grid = root.querySelector("[data-countdown-grid]");
      const fallback = root.querySelector("[data-countdown-fallback]");
      const message = root.querySelector("[data-countdown-message]");

      const values = {
        days: root.querySelector('[data-countdown-value="days"]'),
        hours: root.querySelector('[data-countdown-value="hours"]'),
        minutes: root.querySelector('[data-countdown-value="minutes"]'),
        seconds: root.querySelector('[data-countdown-value="seconds"]'),
      };

      const missingElement =
        !grid ||
        !fallback ||
        !message ||
        Object.values(values).some(function (element) {
          return !element;
        });

      if (Number.isNaN(target.getTime()) || missingElement) {
        return;
      }

      let timer = null;

      function pad(value) {
        return String(value).padStart(2, "0");
      }

      function finish() {
        grid.hidden = true;

        if (label) {
          label.hidden = true;
        }

        message.textContent = "King’s Week has begun.";
        message.hidden = false;

        if (timer !== null) {
          window.clearInterval(timer);
          timer = null;
        }
      }

      function updateCountdown() {
        const remainingMilliseconds = target.getTime() - Date.now();

        if (remainingMilliseconds <= 0) {
          finish();
          return;
        }

        const totalSeconds = Math.floor(remainingMilliseconds / 1000);

        const days = Math.floor(totalSeconds / 86400);
        const hours = Math.floor((totalSeconds % 86400) / 3600);
        const minutes = Math.floor((totalSeconds % 3600) / 60);
        const seconds = totalSeconds % 60;

        values.days.textContent = pad(days);
        values.hours.textContent = pad(hours);
        values.minutes.textContent = pad(minutes);
        values.seconds.textContent = pad(seconds);
      }

      grid.hidden = false;
      fallback.hidden = true;

      updateCountdown();

      if (target.getTime() > Date.now()) {
        timer = window.setInterval(updateCountdown, 1000);
      }
    });
})();

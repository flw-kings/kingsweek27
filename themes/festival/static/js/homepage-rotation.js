(function () {
  "use strict";

  const motionPreference = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  );

  function initialiseRotator(root) {
    const items = Array.from(
      root.querySelectorAll("[data-rotator-item]")
    );

    if (items.length < 2) {
      return;
    }

    const requestedInterval = Number(root.dataset.rotatorInterval);
    const interval =
      Number.isFinite(requestedInterval) && requestedInterval >= 5000
        ? requestedInterval
        : 7000;

    let current = 0;
    let timer = null;
    let pointerInside = false;

    function showItem(index) {
      current = (index + items.length) % items.length;

      items.forEach(function (item, itemIndex) {
        const active = itemIndex === current;

        item.classList.toggle("is-active", active);

        if (active) {
          item.removeAttribute("aria-hidden");
        } else {
          item.setAttribute("aria-hidden", "true");
        }
      });
    }

    function automaticRotationAllowed() {
      return (
        !motionPreference.matches &&
        !pointerInside &&
        !document.hidden
      );
    }

    function clearTimer() {
      if (timer !== null) {
        window.clearTimeout(timer);
        timer = null;
      }
    }

    function scheduleNextItem() {
      clearTimer();

      if (!automaticRotationAllowed()) {
        return;
      }

      timer = window.setTimeout(function () {
        showItem(current + 1);
        scheduleNextItem();
      }, interval);
    }

    root.addEventListener("mouseenter", function () {
      pointerInside = true;
      scheduleNextItem();
    });

    root.addEventListener("mouseleave", function () {
      pointerInside = false;
      scheduleNextItem();
    });

    document.addEventListener("visibilitychange", scheduleNextItem);

    if (typeof motionPreference.addEventListener === "function") {
      motionPreference.addEventListener(
        "change",
        scheduleNextItem
      );
    } else if (typeof motionPreference.addListener === "function") {
      // Support older Safari versions.
      motionPreference.addListener(scheduleNextItem);
    }

    // Replace the static fallback with the enhanced rotating view.
    root.classList.add("is-enhanced");

    items.forEach(function (item) {
      item.hidden = false;
    });

    showItem(0);
    scheduleNextItem();
  }

  document
    .querySelectorAll("[data-rotator]")
    .forEach(initialiseRotator);
})();

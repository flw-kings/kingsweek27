(function () {
  "use strict";

  function initialiseCompletedTag(tag) {
    const container = tag.closest("[data-event-tags]");
    const start = new Date(tag.dataset.eventStart || "");
    const endValue = tag.dataset.eventEnd || "";
    const end = endValue ? new Date(endValue) : null;

    // Leave the tag hidden if Hugo supplied an unusable date.
    if (
      Number.isNaN(start.getTime()) ||
      (end !== null && Number.isNaN(end.getTime()))
    ) {
      return;
    }

    // Prefer the end time. Without one, use the start time.
    const completionTime = end || start;

    function updateCompletedStatus() {
      const completed = Date.now() >= completionTime.getTime();

      tag.hidden = !completed;

      /*
       * When there is no NEW tag, the whole container starts hidden.
       * Reveal it only once the event is completed.
       */
      if (
        container &&
        !container.querySelector(".event-tag--new")
      ) {
        container.hidden = !completed;
      }
    }

    updateCompletedStatus();

    // Also update while somebody leaves the page open.
    window.setInterval(updateCompletedStatus, 60000);
  }

  document
    .querySelectorAll("[data-event-completed]")
    .forEach(initialiseCompletedTag);
})();

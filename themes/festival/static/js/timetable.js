(function () {
  "use strict";

  const opensAt = 8 * 60;
  const closesAt = 24 * 60;
  const visibleMinutes = closesAt - opensAt;

  // Events without an end time receive a marker, not an asserted duration.
  const noEndMarkerMinutes = 30;

  function localMinutes(isoString) {
    const match = (isoString || "").match(/T(\d{2}):(\d{2})/);

    if (!match) {
      return null;
    }

    return Number(match[1]) * 60 + Number(match[2]);
  }

  let enhancedDays = 0;

  document
    .querySelectorAll("[data-timetable-day]")
    .forEach(function (day) {
      const rows = Array.from(
        day.querySelectorAll("[data-timetable-event]")
      );

      if (rows.length === 0) {
        return;
      }

      const layout = [];

      /*
       * Calculate everything before changing the DOM. If any event cannot
       * be represented safely, leave the whole day in its list layout.
       */
      for (const row of rows) {
        const start = localMinutes(row.dataset.start);
        let end = row.dataset.end
          ? localMinutes(row.dataset.end)
          : null;

        if (
          start === null ||
          (row.dataset.end && end === null)
        ) {
          return;
        }

        // Support an event whose end falls after midnight.
        if (end !== null && end <= start) {
          end += 24 * 60;
        }

        const effectiveEnd =
          end === null ? start + noEndMarkerMinutes : end;

        // The event does not intersect the visual 08:00–24:00 window.
        if (start >= closesAt || effectiveEnd <= opensAt) {
          return;
        }

        const clippedStart = Math.max(start, opensAt);
        const clippedEnd = Math.min(effectiveEnd, closesAt);
        const offset = clippedStart - opensAt;

        // Very short events still need a visible and clickable bar.
        const duration = Math.max(5, clippedEnd - clippedStart);
        const width = Math.min(duration, visibleMinutes - offset);

        if (offset < 0 || offset >= visibleMinutes || width <= 0) {
          return;
        }

        layout.push({
          row: row,
          left: (offset / visibleMinutes) * 100,
          width: (width / visibleMinutes) * 100,
        });
      }

      layout.forEach(function (item) {
        item.row.style.setProperty(
          "--event-left",
          item.left + "%"
        );
        item.row.style.setProperty(
          "--event-width",
          item.width + "%"
        );
      });

      day.classList.add("is-enhanced");
      enhancedDays += 1;
    });

  if (enhancedDays > 0) {
    document
      .querySelectorAll("[data-timetable-help]")
      .forEach(function (element) {
        element.hidden = false;
      });
  }
})();

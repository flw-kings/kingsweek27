(function () {
  "use strict";

  const panel = document.getElementById("event-filter-panel");
  const form = document.getElementById("event-filters");
  const grid = document.getElementById("event-results");
  const queryInput = document.getElementById("event-query");
  const venueSelect = document.getElementById("event-venue");
  const categorySelect = document.getElementById("event-category");
  const dateInput = document.getElementById("event-date");
  const clearButton = document.getElementById("clear-event-filters");
  const status = document.getElementById("event-filter-status");
  const emptyMessage = document.getElementById("event-filter-empty");

  if (
    !panel ||
    !form ||
    !grid ||
    !queryInput ||
    !venueSelect ||
    !categorySelect ||
    !dateInput ||
    !clearButton ||
    !status ||
    !emptyMessage
  ) {
    return;
  }

  function normalise(value) {
    return value
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim();
  }

  const cards = Array.from(grid.querySelectorAll(".event-card")).map(
    function (element) {
      return {
        element: element,
        searchText: normalise(element.textContent || ""),
        venue: element.dataset.venue || "",
        categories: (element.dataset.categories || "")
          .split("|")
          .filter(Boolean),
        startDate: element.dataset.startDate || "",
      };
    }
  );

  if (cards.length === 0) {
    return;
  }

  function applyFilters() {
    const queryTokens = normalise(queryInput.value)
      .split(/\s+/)
      .filter(Boolean);
    const selectedVenue = venueSelect.value;
    const selectedCategory = categorySelect.value;
    const selectedDate = dateInput.value;

    let visibleCount = 0;

    cards.forEach(function (card) {
      const matchesQuery = queryTokens.every(function (token) {
        return card.searchText.includes(token);
      });

      const matchesVenue =
        selectedVenue === "" || card.venue === selectedVenue;

      const matchesCategory =
        selectedCategory === "" ||
        card.categories.includes(selectedCategory);

      const matchesDate =
        selectedDate === "" || card.startDate === selectedDate;

      const visible =
        matchesQuery &&
        matchesVenue &&
        matchesCategory &&
        matchesDate;

      card.element.hidden = !visible;

      if (visible) {
        visibleCount += 1;
      }
    });

    const eventWord = cards.length === 1 ? "event" : "events";
    status.textContent =
      "Showing " +
      visibleCount +
      " of " +
      cards.length +
      " " +
      eventWord +
      ".";

    emptyMessage.hidden = visibleCount !== 0;
  }

  queryInput.addEventListener("input", applyFilters);
  venueSelect.addEventListener("change", applyFilters);
  categorySelect.addEventListener("change", applyFilters);
  dateInput.addEventListener("change", applyFilters);

  form.addEventListener("submit", function (event) {
    event.preventDefault();
  });

  clearButton.addEventListener("click", function () {
    form.reset();
    applyFilters();
  });

  applyFilters();

  // Reveal the controls only after the script has initialised successfully.
  panel.hidden = false;
})();

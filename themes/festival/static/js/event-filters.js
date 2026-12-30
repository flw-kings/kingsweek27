(function () {
  "use strict";

  function normalise(value) {
    return value
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim();
  }

  function initialiseFilters(root) {
    const panel = root.querySelector("[data-filter-panel]");
    const form = root.querySelector("[data-filter-form]");
    const queryInput = root.querySelector("[data-filter-query]");
    const daySelect = root.querySelector("[data-filter-day]");
    const venueSelect = root.querySelector("[data-filter-venue]");
    const categorySelect = root.querySelector("[data-filter-category]");
    const clearButton = root.querySelector("[data-filter-clear]");
    const status = root.querySelector("[data-filter-status]");
    const emptyMessage = root.querySelector("[data-filter-empty]");

    if (
      !panel ||
      !form ||
      !queryInput ||
      !daySelect ||
      !venueSelect ||
      !categorySelect ||
      !clearButton ||
      !status ||
      !emptyMessage
    ) {
      return;
    }

    const items = Array.from(
  root.querySelectorAll("[data-filter-item]")
).map(function (element) {
  return {
    element: element,
    group: element.closest("[data-filter-group]"),
    searchText: normalise(
      (element.dataset.search || "") + " " + (element.textContent || "")
    ),
    venue: element.dataset.venue || "",
    categories: (element.dataset.categories || "")
      .split("|")
      .filter(Boolean),
    startDate: element.dataset.startDate || "",
    visible: true,
  };
});


    if (items.length === 0) {
      return;
    }

    const groups = Array.from(
      root.querySelectorAll("[data-filter-group]")
    );

    const results = Array.from(
      root.querySelectorAll("[data-filter-results]")
    );

    function applyFilters() {
      const queryTokens = normalise(queryInput.value)
        .split(/\s+/)
        .filter(Boolean);
      const selectedDay = daySelect.value;
      const selectedVenue = venueSelect.value;
      const selectedCategory = categorySelect.value;

      let visibleCount = 0;

      items.forEach(function (item) {
        const matchesQuery = queryTokens.every(function (token) {
          return item.searchText.includes(token);
        });

        const matchesDay =
          selectedDay === "" || item.startDate === selectedDay;

        const matchesVenue =
          selectedVenue === "" || item.venue === selectedVenue;

        const matchesCategory =
          selectedCategory === "" ||
          item.categories.includes(selectedCategory);

        const visible =
          matchesQuery &&
          matchesDay &&
          matchesVenue &&
          matchesCategory;

        item.visible = visible;
        item.element.hidden = !visible;

        if (visible) {
          visibleCount += 1;
        }
      });

      groups.forEach(function (group) {
        const hasVisibleItems = items.some(function (item) {
          return item.group === group && item.visible;
        });

        group.hidden = !hasVisibleItems;
      });

      results.forEach(function (result) {
        result.hidden = visibleCount === 0;
      });

      const eventWord = items.length === 1 ? "event" : "events";

      status.textContent =
        "Showing " +
        visibleCount +
        " of " +
        items.length +
        " " +
        eventWord +
        ".";

      emptyMessage.hidden = visibleCount !== 0;
    }

    queryInput.addEventListener("input", applyFilters);
    daySelect.addEventListener("change", applyFilters);
    venueSelect.addEventListener("change", applyFilters);
    categorySelect.addEventListener("change", applyFilters);

    form.addEventListener("submit", function (event) {
      event.preventDefault();
    });

    clearButton.addEventListener("click", function () {
      form.reset();
      applyFilters();
    });

    applyFilters();

    // Reveal controls only after successful initialisation.
    panel.hidden = false;
  }

  document
    .querySelectorAll("[data-filter-root]")
    .forEach(initialiseFilters);
})();

document.addEventListener("DOMContentLoaded", function () {

    const button = document.getElementById("vallab-toggle-values");
    const extraRows = document.getElementById("vallab-extra-values");
    const hint = document.getElementById("vallab-values-hint");

    if (!button || !extraRows || !hint) {
        return;
    }

    const label = button.querySelector("span");
    const icon = button.querySelector("i");
    const total = button.dataset.total;

    button.addEventListener("click", function () {

        const expanded =
            button.getAttribute("aria-expanded") === "true";

        const showAll = !expanded;

        extraRows.classList.toggle("d-none", !showAll);

        button.setAttribute("aria-expanded", String(showAll));

        label.textContent = showAll
            ? "Weniger anzeigen"
            : `Alle ${total} anzeigen`;

        icon.classList.toggle("fa-chevron-down", !showAll);
        icon.classList.toggle("fa-chevron-up", showAll);

        hint.textContent = showAll
            ? `Alle ${total} Wertelabels angezeigt`
            : `20 von ${total} Wertelabels angezeigt`;

    });

});
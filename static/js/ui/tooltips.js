
document.addEventListener("DOMContentLoaded", () => {

    document.querySelectorAll(
        '[data-bs-toggle="tooltip"], [data-clipboard-tooltip]'
    ).forEach(el => {

        const tooltip = bootstrap.Tooltip.getOrCreateInstance(
            el,
            {
                delay: { show: 500, hide: 100 }
            }
        );

        // Tooltip beim Öffnen eines Modals ausblenden
        if (el.dataset.bsToggle === "modal") {

            el.addEventListener("click", () => {
                tooltip.hide();
            });
        }
    });
});

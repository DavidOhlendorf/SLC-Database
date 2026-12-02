document.addEventListener("DOMContentLoaded", function () {

    const modal = document.getElementById("vallabSearchModal");

    if (!modal) return;

    const get = id => document.getElementById(id);
    const card = get("vallab-card");

    // Suchfeld und Ergebnisliste
    const searchInput = get("vallab-search-input");
    const searchStatus = get("vallab-search-status");
    const results = get("vallab-search-results");

    // Seitennavigation
    const pagination = get("vallab-search-pagination");
    const prevButton = get("vallab-search-prev");
    const nextButton = get("vallab-search-next");
    const pageInfo = get("vallab-search-page-info");

    // Detailbereich
    const placeholder = get("vallab-search-placeholder");
    const detail = get("vallab-search-detail");

    const detailName = get("vallab-search-detail-name");
    const detailMeta = get("vallab-search-detail-meta");
    const detailLocked = get("vallab-search-detail-locked");

    // Wertelabel
    const valueCount = get("vallab-search-value-count");
    const valuesBody = get("vallab-search-values");
    const valuesHint = get("vallab-search-values-hint");
    const showAllButton = get("vallab-search-show-all");

    // Verwendung
    const usageCount = get("vallab-search-usage-count");
    const usedBy = get("vallab-search-used-by");
    const usageHint = get("vallab-search-usage-hint");

    // Aktionsbuttons
    const selectButton = get("vallab-search-select-btn");
    const templateButton = get("vallab-search-template-btn");

    // AJAX-URLs
    const searchUrl = modal.dataset.searchUrl;
    const detailUrl = modal.dataset.detailUrl;

    // Aktueller Zustand
    let currentPage = 1;
    let selectedContainer = null;
    let selectedId = null;

    let searchTimer = null;
    let searchController = null;
    let detailController = null;


    // ========================================
    // 1. Hilfsfunktionen
    // ========================================

    function setVisible(element, visible) {

        element.classList.toggle("d-none", !visible);
    }


    function getDetailUrl(id, full = false) {

        const url = new URL(
            detailUrl.replace("/0/detail/", `/${id}/detail/`),
            window.location.origin
        );

        if (full) {
            url.searchParams.set("full", "1");
        }

        return url;
    }


    async function fetchJson(url, signal) {

        const response = await fetch(url, {
            signal: signal,
            headers: {
                "Accept": "application/json"
            }
        });

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }

        return await response.json();
    }


    // ========================================
    // 2. Detailbereich zurücksetzen
    // ========================================

    function showPlaceholder(message) {

        placeholder.querySelector("p").textContent = message;

        setVisible(placeholder, true);
        setVisible(detail, false);
    }


    function resetSelection() {

        if (detailController) {
            detailController.abort();
            detailController = null;
        }

        selectedContainer = null;
        selectedId = null;

        selectButton.disabled = true;
        templateButton.disabled = true;

        results.querySelectorAll("button").forEach(button => {

            button.classList.remove("active");
            button.setAttribute("aria-pressed", "false");

        });

        showPlaceholder(
            "Wähle einen Container aus der Trefferliste, " +
            "um seine Wertelabel und seine Verwendung anzusehen."
        );
    }


    // ========================================
    // 3. Suchergebnisse abrufen
    // ========================================

    async function searchContainers(page = 1) {

        clearTimeout(searchTimer);

        if (searchController) {
            searchController.abort();
        }

        resetSelection();

        const controller = new AbortController();
        searchController = controller;

        const query = searchInput.value.trim();

        const url = new URL(
            searchUrl,
            window.location.origin
        );

        url.searchParams.set("q", query);
        url.searchParams.set("page", page);

        searchStatus.textContent = "Container werden gesucht …";

        results.replaceChildren();

        setVisible(pagination, false);

        try {

            const data = await fetchJson(
                url,
                controller.signal
            );

            if (searchController !== controller) return;

            currentPage = data.page;

            renderResults(data);

        } catch (error) {

            if (
                error.name === "AbortError" ||
                searchController !== controller
            ) return;

            searchStatus.textContent =
                "Die Containersuche konnte nicht geladen werden.";

            console.error(error);
        }
    }


    // ========================================
    // 4. Suchergebnisse darstellen
    // ========================================

    function renderResults(data) {

        results.replaceChildren();

        searchStatus.textContent =
            `${data.count} Container gefunden`;

        if (data.count === 0) {

            searchStatus.textContent =
                "Keine passenden Container gefunden.";

            setVisible(pagination, false);

            return;
        }

        const fragment = document.createDocumentFragment();

        data.results.forEach(container => {

            const button = document.createElement("button");

            button.type = "button";
            button.className =
                "list-group-item list-group-item-action";

            button.setAttribute("aria-pressed", "false");

            // Containername
            const heading = document.createElement("div");

            heading.className =
                "d-flex align-items-center gap-2";

            const name = document.createElement("span");

            name.className = "fw-semibold text-break";
            name.textContent = container.vallabname;

            heading.appendChild(name);

            // Sperrsymbol
            if (container.locked) {

                const lock = document.createElement("i");

                lock.className = "fa-solid fa-lock small";
                lock.title = "Gesperrter Container";
                lock.setAttribute("aria-hidden", "true");

                heading.appendChild(lock);

                button.setAttribute(
                    "aria-label",
                    `${container.vallabname}, gesperrter Container`
                );
            }

            // Zusatzinformationen
            const meta = document.createElement("div");

            meta.className = "small opacity-75 mt-1";

            meta.textContent =
                `${container.value_count} Werte · ` +
                `${container.usage_count} Variablen`;

            button.append(heading, meta);

            button.addEventListener("click", function () {

                loadContainer(container.id, button);

            });

            fragment.appendChild(button);

        });

        results.appendChild(fragment);

        results.scrollTop = 0;

        // Seitennavigation
        pageInfo.textContent =
            `Seite ${data.page} von ${data.num_pages}`;

        prevButton.disabled = !data.has_previous;
        nextButton.disabled = !data.has_next;

        setVisible(pagination, data.num_pages > 1);
    }


    // ========================================
    // 5. Containerinformationen abrufen
    // ========================================

    async function loadContainer(id, button) {

        resetSelection();

        selectedId = id;

        button.classList.add("active");
        button.setAttribute("aria-pressed", "true");

        showPlaceholder(
            "Containerinformationen werden geladen …"
        );

        const controller = new AbortController();

        detailController = controller;

        try {

            const data = await fetchJson(
                getDetailUrl(id),
                controller.signal
            );

            if (
                detailController !== controller ||
                selectedId !== id
            ) return;

            selectedContainer = data;

            renderDetail(data);

        } catch (error) {

            if (
                error.name === "AbortError" ||
                detailController !== controller
            ) return;

            resetSelection();

            showPlaceholder(
                "Die Containerinformationen konnten " +
                "nicht geladen werden."
            );

            console.error(error);
        }
    }


    // ========================================
    // 6. Containerinformationen darstellen
    // ========================================

    function renderDetail(container) {

        detailName.textContent = container.vallabname;

        detailMeta.textContent =
            `${container.value_count} Werte · ` +
            `${container.usage_count} Variablen`;

        valueCount.textContent = container.value_count;

        usageCount.textContent = container.usage_count;

        setVisible(detailLocked, container.locked);

        renderValues(container);
        renderUsage(container);

        setVisible(placeholder, false);
        setVisible(detail, true);

        selectButton.disabled = false;
        templateButton.disabled = false;
    }


    // ========================================
    // 7. Wertelabel darstellen
    // ========================================

    function renderValues(container) {

        valuesBody.replaceChildren();

        const fragment = document.createDocumentFragment();

        container.values.forEach(entry => {

            const row = document.createElement("tr");

            const valueCell = document.createElement("td");
            const textCell = document.createElement("td");

            valueCell.textContent = entry.value;
            textCell.textContent = entry.text;

            row.append(valueCell, textCell);

            fragment.appendChild(row);

        });

        if (container.values.length === 0) {

            const row = document.createElement("tr");
            const cell = document.createElement("td");

            cell.colSpan = 2;
            cell.className = "small text-muted";

            cell.textContent =
                "Dieser Container enthält keine Wertelabel.";

            row.appendChild(cell);

            fragment.appendChild(row);
        }

        valuesBody.appendChild(fragment);

        valuesHint.textContent =
            `Vorschau: ${container.values.length} ` +
            `von ${container.value_count} Werten`;

        setVisible(
            valuesHint,
            container.values_truncated
        );

        setVisible(
            showAllButton,
            container.values_truncated
        );

        showAllButton.disabled = false;
    }


    // ========================================
    // 8. Verwendung darstellen
    // ========================================

    function renderUsage(container) {

        usedBy.replaceChildren();

        const fragment = document.createDocumentFragment();

        container.used_by.forEach(variable => {

            const item = document.createElement("div");

            item.className = "border-bottom py-2";

            const name = document.createElement("div");

            name.className = "fw-semibold";
            name.textContent = variable.varname;

            item.appendChild(name);

            if (variable.varlab) {

                const label = document.createElement("div");

                label.className = "text-muted";
                label.textContent = variable.varlab;

                item.appendChild(label);
            }

            fragment.appendChild(item);

        });

        if (container.used_by.length === 0) {

            const message = document.createElement("div");

            message.className = "text-muted";

            message.textContent =
                "Dieser Container ist keiner Variable zugeordnet.";

            fragment.appendChild(message);
        }

        usedBy.appendChild(fragment);

        usageHint.textContent =
            `${container.used_by.length} von ` +
            `${container.usage_count} Variablen angezeigt`;

        setVisible(
            usageHint,
            container.usage_truncated
        );
    }


    // ========================================
    // 9. Vollständige Wertelabel abrufen
    // ========================================

    async function loadAllValues(showInPreview = true) {

        if (!selectedContainer) return null;

        // Sind bereits alle Werte vorhanden,
        // ist keine weitere Anfrage erforderlich
        if (!selectedContainer.values_truncated) {
            return selectedContainer;
        }

        const id = selectedContainer.id;

        if (detailController) {
            detailController.abort();
        }

        const controller = new AbortController();

        detailController = controller;

        showAllButton.disabled = true;
        selectButton.disabled = true;
        templateButton.disabled = true;

        valuesHint.textContent =
            "Vollständige Wertelabel werden geladen …";

        try {

            const data = await fetchJson(
                getDetailUrl(id, true),
                controller.signal
            );

            if (
                detailController !== controller ||
                selectedId !== id
            ) return null;

            if (showInPreview) {

                selectedContainer = data;

                renderDetail(data);
            }

            return data;

        } catch (error) {

            if (
                error.name === "AbortError" ||
                detailController !== controller
            ) return null;

            valuesHint.textContent =
                "Die vollständigen Wertelabel konnten " +
                "nicht geladen werden.";

            console.error(error);

            return null;

        } finally {

            // Buttons nur dann erneut aktivieren,
            // wenn dieselbe Auswahl noch besteht
            if (
                detailController === controller &&
                selectedId === id
            ) {

                showAllButton.disabled = false;
                selectButton.disabled = false;
                templateButton.disabled = false;
            }
        }
    }


    // ========================================
    // 10. Event-Listener
    // ========================================

    // Modal öffnen
    modal.addEventListener("shown.bs.modal", function () {

        searchInput.value = "";

        searchInput.focus();

        searchContainers(1);

    });


    // Modal schließen
    modal.addEventListener("hide.bs.modal", function () {

        clearTimeout(searchTimer);

        if (searchController) {

            searchController.abort();
            searchController = null;

        }

        resetSelection();

    });


    // Live-Suche mit Debouncing
    searchInput.addEventListener("input", function () {

        clearTimeout(searchTimer);

        if (searchController) {

            searchController.abort();
            searchController = null;

        }

        resetSelection();

        results.replaceChildren();

        setVisible(pagination, false);

        searchStatus.textContent = "Container werden gesucht …";

        searchTimer = setTimeout(function () {

            searchContainers(1);

        }, 300);

    });


    // Vorherige Ergebnisseite
    prevButton.addEventListener("click", function () {

        if (currentPage > 1) {

            searchContainers(currentPage - 1);

        }
    });


    // Nächste Ergebnisseite
    nextButton.addEventListener("click", function () {

        searchContainers(currentPage + 1);

    });


    showAllButton.addEventListener("click", function () {

        loadAllValues(true);

    });

    // Bestehenden Container auswählen
    selectButton.addEventListener("click", function () {

        if (!selectedContainer) return;

        card.dispatchEvent(
            new CustomEvent("vallab:select", {
                detail: selectedContainer
            })
        );

        bootstrap.Modal.getInstance(modal).hide();

    });

    // Bestehenden Container als Vorlage verwenden
    templateButton.addEventListener("click", async function () {

        if (!selectedContainer) return;

        const id = selectedContainer.id;

        // Vollständige Wertelabel abrufen,
        // ohne sie im Suchdialog darstellen zu müssen
        const container = await loadAllValues(false);

        if (
            !container ||
            selectedId !== id ||
            container.values_truncated
        ) return;

        card.dispatchEvent(
            new CustomEvent("vallab:template", {
                detail: container
            })
        );

        bootstrap.Modal.getInstance(modal).hide();

    });

});
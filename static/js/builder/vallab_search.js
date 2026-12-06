document.addEventListener("DOMContentLoaded", function () {

    const browser = document.getElementById("vallab-browser");

    if (!browser) return;

    const modal = document.getElementById("vallabSearchModal");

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

    // Zusätzliche Funktionen der Übersichtsseite
    const lockFilter = get("vallab-filter-locked");
    const usageFilter = get("vallab-filter-usage");

    const copyButton = get("vallab-search-copy-btn");

    const showAllUsageButton = get(
        "vallab-search-show-all-usage"
    );

    const variableUrl = browser.dataset.variableUrl;

    // AJAX-URLs
    const searchUrl = browser.dataset.searchUrl;
    const detailUrl = browser.dataset.detailUrl;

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


    function getDetailUrl(
        id,
        full = false,
        fullUsage = false
    ) {

        const url = new URL(
            detailUrl.replace(
                "/0/detail/",
                `/${id}/detail/`
            ),
            window.location.origin
        );

        if (full) {

            url.searchParams.set("full", "1");

        }

        if (fullUsage) {

            url.searchParams.set("full_usage", "1");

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

    // Auswahlaktionen aktivieren/deaktivieren
    function setSelectionActionsDisabled(disabled) {

        if (selectButton) {
            selectButton.disabled = disabled;
        }

        if (templateButton) {
            templateButton.disabled = disabled;
        }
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

        setSelectionActionsDisabled(true);

        results.querySelectorAll("button").forEach(button => {

            button.classList.remove("active");
            button.setAttribute("aria-pressed", "false");

        });

        showPlaceholder(
            "Wähle einen Container aus der Trefferliste, " +
            "um seine Wertelabel und seine Verwendung anzusehen."
        );

        browser.dispatchEvent(
            new Event("vallab:selection-change")
        );
    }


    // ========================================
    // 3. Suchergebnisse abrufen
    // ========================================

    async function searchContainers(page = 1, preferredId = null) {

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

        if (lockFilter && lockFilter.value) {

            url.searchParams.set(
                "locked",
                lockFilter.value
            );

        }

        if (usageFilter && usageFilter.value) {

            url.searchParams.set(
                "usage",
                usageFilter.value
            );

        }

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

            // Optional einen bestimmten Container
            // nach dem Suchvorgang auswählen
            if (preferredId !== null) {

                const button = results.querySelector(
                    `[data-container-id="${preferredId}"]`
                );

                await loadContainer(
                    preferredId,
                    button
                );

            }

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
            button.dataset.containerId = container.id;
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

        if (button) {

            button.classList.add("active");
            button.setAttribute("aria-pressed", "true");

        }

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

        setSelectionActionsDisabled(false);

        browser.dispatchEvent(
            new Event("vallab:selection-change")
        );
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

        if (copyButton) {

            copyButton.disabled =
                container.values_truncated ||
                container.values.length === 0;

            if (container.values_truncated) {

                valuesHint.textContent +=
                    " – Zum Kopieren zunächst alle Werte anzeigen.";

            }

        }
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

            const name = document.createElement(
                variableUrl ? "a" : "div"
            );

            name.className = "fw-semibold";
            name.textContent = variable.varname;

            if (variableUrl) {

                name.href = variableUrl.replace(
                    /\/0\/$/,
                    `/${variable.id}/`
                );
                
                name.classList.add("tone-link");

            }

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

        if (showAllUsageButton) {

            setVisible(
                showAllUsageButton,
                container.usage_truncated
            );

            showAllUsageButton.disabled = false;

        }
    }


    // ========================================
    // 9. Vollständige Wertelabel abrufen
    // ========================================

    async function loadFullDetail({
        values = false,
        usage = false,
        showInPreview = true,
        forceRefresh = false
    } = {}) {

        if (!selectedContainer) return null;

        // Prüfen, ob überhaupt weitere Daten
        // geladen werden müssen
        const needsValues =
            values && selectedContainer.values_truncated;

        const needsUsage =
            usage && selectedContainer.usage_truncated;

        if (!forceRefresh && !needsValues && !needsUsage) {

            return selectedContainer;

        }

        const id = selectedContainer.id;

        // Bereits vollständig geladene Daten
        // auch bei weiteren Anfragen erhalten
        const fullValues =
            values || !selectedContainer.values_truncated;

        const fullUsage =
            usage || !selectedContainer.usage_truncated;


        if (detailController) {

            detailController.abort();

        }

        const controller = new AbortController();

        detailController = controller;


        // Aktionen während des Abrufs deaktivieren
        showAllButton.disabled = true;

        setSelectionActionsDisabled(true);

        if (showAllUsageButton) {

            showAllUsageButton.disabled = true;

        }

        if (copyButton) {

            copyButton.disabled = true;

        }


        if (needsValues) {

            valuesHint.textContent =
                "Vollständige Wertelabel werden geladen …";

        }

        if (needsUsage) {

            usageHint.textContent =
                "Vollständige Verwendungsliste wird geladen …";

        }


        try {

            const data = await fetchJson(
                getDetailUrl(
                    id,
                    fullValues,
                    fullUsage
                ),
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


            if (needsValues) {

                valuesHint.textContent =
                    "Die vollständigen Wertelabel konnten " +
                    "nicht geladen werden.";

            }

            if (needsUsage) {

                usageHint.textContent =
                    "Die vollständige Verwendungsliste konnte " +
                    "nicht geladen werden.";

            }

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

                setSelectionActionsDisabled(false);

                if (showAllUsageButton) {

                    showAllUsageButton.disabled = false;

                }

                if (copyButton) {

                    copyButton.disabled =
                        !selectedContainer ||
                        selectedContainer.values_truncated ||
                        selectedContainer.values.length === 0;

                }

            }

        }
    }


    // Schnittstelle für das Auswahlmodal
    // und den Wertelabel-Nachladebutton beibehalten
    async function loadAllValues(
        showInPreview = true,
        forceRefresh = false
    ) {

        return loadFullDetail({
            values: true,
            showInPreview: showInPreview,
            forceRefresh: forceRefresh
        });

    }


    // ========================================
    // 10. Event-Listener
    // ========================================

    // Initialisierung im Modal
    if (modal) {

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

    }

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

    // Vollständige Verwendungsliste nachladen
    if (showAllUsageButton) {

        showAllUsageButton.addEventListener("click", function () {

            loadFullDetail({
                usage: true
            });

        });

    }

    // Aktionen im Auswahlmodal
    if (modal && card && selectButton && templateButton) {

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

    }


    // Schnittstelle für die eigenständige
    // Labelcontainerverwaltung
    if (!modal) {

        browser.vallabBrowser = {

            getSelectedContainer: () => selectedContainer,

            loadAllValues,

            refreshAfterSave: function (container) {

                searchInput.value = container.vallabname;

                // Filter zurücksetzen, damit der gespeicherte
                // Container nicht ausgefiltert wird
                if (lockFilter) {

                    lockFilter.value = "";

                }

                if (usageFilter) {

                    usageFilter.value = "";

                }

                return searchContainers(
                    1,
                    container.id
                );

            },

            refreshAfterDelete: function () {

                return searchContainers(currentPage);

            }

        };


        searchContainers(1);

    }

    // Filteränderungen
    if (lockFilter) {

        lockFilter.addEventListener("change", function () {

            searchContainers(1);

        });

    }

    if (usageFilter) {

        usageFilter.addEventListener("change", function () {

            searchContainers(1);

        });

    }

    // Wertelabel in die Zwischenablage kopieren
    if (copyButton) {

        SLCClipboardTable.bindCopyButton(
            copyButton,
            function () {

                if (
                    !selectedContainer ||
                    selectedContainer.values_truncated
                ) return [];

                return selectedContainer.values.map(
                    entry => [
                        entry.value,
                        entry.text
                    ]
                );

            }
        );

    }

});
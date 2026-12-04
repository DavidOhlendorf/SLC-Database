document.addEventListener("DOMContentLoaded", function () {

    const card = document.getElementById("vallab-card");

    if (!card) return;

    const get = id => document.getElementById(id);

    // Anzeige und Editor
    const display = get("vallab-display");
    const editor = get("vallab-editor");
    const editorTitle = get("vallab-editor-title");
    const editorInfo = get("vallab-editor-info");
    const editorFields = get("vallab-editor-fields");

    // Vorschau eines ausgewählten Containers
    const selectionPreview = get("vallab-selection-preview");
    const selectionName = get("vallab-selection-name");
    const selectionMeta = get("vallab-selection-meta");
    const selectionValues = get("vallab-selection-values");
    const selectionHint = get("vallab-selection-hint");


    // Sichtbare Eingabefelder
    const nameInput = get("vallab-name-input");
    const rowsBody = get("vallab-editor-rows");
    const rowTemplate = get("vallab-row-template");
    const rowCount = get("vallab-row-count");
    const copyEditorBtn = get("vallab-copy-editor-btn");
    const pasteEditorBtn = get("vallab-paste-editor-btn");

    // Versteckte Django-Formularfelder
    const actionField = get("id_vallab_action");
    const nameField = get("id_vallab_name");
    const valuesField = get("id_vallab_values");
    const sourceIdField = get("id_vallab_source_id");
    const sourceUpdatedAtField = get("id_vallab_source_updated_at");
    const targetIdField = get("id_vallab_target_id");

    // Seitennavigation
    const pagination = get("vallab-pagination");
    const pageInfo = get("vallab-page-info");
    const prevPage = get("vallab-prev-page");
    const nextPage = get("vallab-next-page");

    // Daten des ursprünglichen Containers
    const sourceName = editor.dataset.sourceName;
    const isLocked = editor.dataset.locked === "true";

    const sourceValues = JSON.parse(
        get("vallab-source-values").textContent
    );

    // Aktueller Bearbeitungszustand
    const PAGE_SIZE = 50;

    let mode = "keep";
    let rows = [];
    let currentPage = 0;
    let restoreFailed = false;


    // ========================================
    // 1. Django-Formularfelder aktualisieren
    // ========================================

    function syncFields() {

        actionField.value = mode;

        // Eine Ziel-ID wird ausschließlich bei der
        // Auswahl eines bestehenden Containers benötigt
        if (mode !== "select") {
            targetIdField.value = "";
        }

        if (["keep", "unlink", "select"].includes(mode)) {

            nameField.value = "";
            valuesField.value = "";

            return;
        }

        nameField.value = nameInput.value;

        const values = rows.map((row, index) => {

            const rawValue = row.value.trim();
            const numericValue = Number(rawValue);

            const validInteger =
                /^[+-]?\d+$/.test(rawValue) &&
                Number.isSafeInteger(numericValue);

            return {
                value: validInteger ? numericValue : rawValue,
                order: index + 1,
                text: row.text
            };
        });

        valuesField.value = JSON.stringify(values);
    }


    // ========================================
    // 2. Tabellenzeilen darstellen
    // ========================================

    function renderRows() {

        rowsBody.replaceChildren();

        const pageCount = Math.max(
            1,
            Math.ceil(rows.length / PAGE_SIZE)
        );

        currentPage = Math.max(
            0,
            Math.min(currentPage, pageCount - 1)
        );

        const start = currentPage * PAGE_SIZE;
        const end = Math.min(start + PAGE_SIZE, rows.length);

        for (let index = start; index < end; index++) {

            const row = rowTemplate.content
                .firstElementChild.cloneNode(true);

            const valueInput = row.querySelector(".vallab-value");
            const textInput = row.querySelector(".vallab-text");
            const removeButton = row.querySelector(".vallab-remove");

            valueInput.value = rows[index].value;
            textInput.value = rows[index].text;

            valueInput.addEventListener("input", function () {
                rows[index].value = this.value;
                syncFields();
            });

            textInput.addEventListener("input", function () {
                rows[index].text = this.value;
                syncFields();
            });

            removeButton.addEventListener("click", function () {
                rows.splice(index, 1);
                renderRows();
            });

            rowsBody.appendChild(row);
        }

        rowCount.textContent = rows.length;
        copyEditorBtn.disabled = rows.length === 0;
        pasteEditorBtn.disabled = restoreFailed || (mode === "edit" && isLocked);

        pagination.classList.toggle(
            "d-none",
            pageCount <= 1
        );

        pageInfo.textContent =
            `${start + 1}–${end} von ${rows.length}`;

        prevPage.disabled = currentPage === 0;
        nextPage.disabled = currentPage >= pageCount - 1;

        syncFields();
    }


    // ========================================
    // 3. Editor öffnen
    // ========================================

    // ggf. Quell-Felder zurücksetzen
    function resetSourceFields() {

        sourceIdField.value =
            editor.dataset.sourceId || "";

        sourceUpdatedAtField.value =
            editor.dataset.sourceUpdatedAt || "";
    }


    function openEditor(action, draft = null, templateContainer = null) {

        if (action === "edit" && isLocked && draft === null) {
            return;
        }

        // Nur bei einer bewusst neu begonnenen Bearbeitung
        // den aktuellen Ausgangsstand übernehmen
        if (draft === null) {
            resetSourceFields();
        }

        restoreFailed = false;

        mode = action;
        currentPage = 0;
        selectionPreview.classList.add("d-none");

        editorFields.classList.toggle(
            "d-none",
            action === "unlink"
        );

        // Bestehende Werte als unabhängige Kopie übernehmen
        rows = sourceValues.map(row => ({
            value: String(row.value),
            text: row.text
        }));

        switch (action) {

            case "create":

                editorTitle.textContent =
                    "Neuen Container erstellen";

                editorInfo.textContent =
                    "Ein neuer Werte-Container wird angelegt.";

                nameInput.value = "";
                rows = [];

                // Optional einen bestehenden Container
                // als Vorlage verwenden
                if (templateContainer !== null) {

                    editorTitle.textContent =
                        "Neuen Container aus Vorlage erstellen";

                    editorInfo.textContent =
                        "Vorlage: " + templateContainer.vallabname +
                        ". Der ursprüngliche Container " +
                        "bleibt unverändert.";

                    nameInput.value =
                        templateContainer.vallabname.slice(0, 249)
                        + "_kopie";

                    rows = templateContainer.values.map(row => ({
                        value: String(row.value),
                        text: row.text
                    }));
                }

                break;


            case "edit":

                editorTitle.textContent =
                    "Container bearbeiten";

                editorInfo.textContent =
                    "Änderungen betreffen alle Variablen, " +
                    "die diesen Container verwenden.";

                nameInput.value = sourceName;

                break;


            case "duplicate":

                editorTitle.textContent =
                    "Container duplizieren";

                editorInfo.textContent =
                    "Vorlage: " + sourceName +
                    ". Der ursprüngliche Container " +
                    "bleibt unverändert.";

                nameInput.value =
                    sourceName.slice(0, 249) + "_kopie";

                break;


            case "unlink":

                editorTitle.textContent =
                    "Containerzuordnung lösen";

                editorInfo.textContent =
                    "Die Zuordnung dieser Variable zum " +
                    "Werte-Container wird entfernt. " +
                    "Der Container selbst bleibt erhalten.";

                nameInput.value = "";
                rows = [];

                break;
        }

        // Bereits eingegebene Formulardaten wiederherstellen
        if (draft !== null && action !== "unlink") {

            nameInput.value = draft.name;
            rows = draft.rows;

            editorInfo.textContent =
                "Deine bisherigen Eingaben wurden wiederhergestellt. " +
                "Bitte prüfe die angezeigten Fehlermeldungen.";

            if (action === "edit" && isLocked) {

                editorInfo.textContent +=
                    " Der Container ist inzwischen gesperrt. " +
                    "Eine direkte Speicherung ist nicht mehr möglich.";
            }
        }

        display.classList.add("d-none");
        editor.classList.remove("d-none");

        renderRows();
    }

    // Bestehenden Container zur Zuordnung vormerken
    function openSelection(container, restored = false) {

        if (!restored) {
            resetSourceFields();
        }

        mode = "select";
        rows = [];
        currentPage = 0;
        restoreFailed = false;

        nameInput.value = "";

        editorTitle.textContent =
            "Containerzuordnung ändern";

        editorInfo.textContent =
            "Der ausgewählte Werte-Container wird " +
            "dieser Variable zugeordnet. " +
            "Der Container selbst bleibt unverändert.";

        // Sichtbare Bereiche umschalten
        display.classList.add("d-none");
        editor.classList.remove("d-none");

        editorFields.classList.add("d-none");
        selectionPreview.classList.remove("d-none");

        // Fehler bei der Wiederherstellung abfangen
        if (!container) {

            restoreFailed = true;

            editorInfo.textContent =
                "Der ausgewählte Container konnte nicht " +
                "wiederhergestellt werden. Bitte brich die " +
                "Containerbearbeitung ab und wähle erneut.";

            selectionPreview.classList.add("d-none");

            return;
        }

        // Zielcontainer vormerken
        targetIdField.value = container.id;

        selectionName.textContent = container.vallabname;

        // Sperrsymbol ergänzen
        if (container.locked) {

            const lock = document.createElement("i");

            lock.className =
                "fa-solid fa-lock text-muted ms-2";

            lock.title = "Gesperrter Container";

            selectionName.appendChild(lock);
        }

        selectionMeta.textContent =
            `${container.value_count} Werte · ` +
            `von ${container.usage_count} Variable(n) verwendet`;

        // Vorschau auf maximal 10 Werte begrenzen
        selectionValues.replaceChildren();

        const preview = container.values.slice(0, 10);

        preview.forEach(entry => {

            const row = document.createElement("tr");

            const valueCell = document.createElement("td");
            const textCell = document.createElement("td");

            valueCell.textContent = entry.value;
            textCell.textContent = entry.text;

            row.append(valueCell, textCell);

            selectionValues.appendChild(row);
        });

        if (preview.length === 0) {

            selectionHint.textContent =
                "Dieser Container enthält keine Wertelabel.";

        } else if (container.value_count > preview.length) {

            selectionHint.textContent =
                `Vorschau: ${preview.length} von ` +
                `${container.value_count} Werten`;

        } else {

            selectionHint.textContent = "";
        }

        if (restored) {

            editorInfo.textContent +=
                " Deine bisherige Auswahl wurde wiederhergestellt.";
        }

        syncFields();
    }


    // ========================================
    // 4. Containerbearbeitung abbrechen
    // ========================================

    function closeEditor() {

        mode = "keep";
        rows = [];
        currentPage = 0;
        restoreFailed = false;

        nameInput.value = "";
        rowsBody.replaceChildren();
        selectionPreview.classList.add("d-none");
        selectionValues.replaceChildren();

        editor.classList.add("d-none");
        display.classList.remove("d-none");

        resetSourceFields();
        syncFields();
    }


    // ========================================
    // 5a. Aktionsbuttons aktivieren
    // ========================================

    function connectButton(id, action, enabled = true) {

        const button = get(id);

        if (!button) return;

        button.disabled = !enabled;

        if (enabled) {
            button.addEventListener("click", function () {
                openEditor(action);
            });
        }
    }

    connectButton("vallab-create-btn", "create");
    connectButton("vallab-edit-btn", "edit", !isLocked);
    connectButton("vallab-duplicate-btn", "duplicate");
    connectButton("vallab-unlink-btn", "unlink");


    
    // ========================================
    // 5b. Eingefügte Wertelabel analysieren
    // ========================================

    function analyzePastedValues(
        data,
        pasteMode,
        columnCount
    ) {

        const importedRows = [];
        const warnings = [];
        const errors = [];

        const seenValues = new Set();


        // ====================================
        // Spalten automatisch zuordnen
        // ====================================

        let valueIndex = 0;
        const labelIndex = columnCount - 1;

        if (columnCount === 3) {

            const firstIsNumeric =
                SLCClipboardTable.isNumericColumn(data, 0);

            const secondIsNumeric =
                SLCClipboardTable.isNumericColumn(data, 1);

            // Erste Spalte nur dann verwenden,
            // wenn ausschließlich diese numerisch ist
            valueIndex =
                firstIsNumeric && !secondIsNumeric
                    ? 0
                    : 1;

        } else if (columnCount === 4) {

            // Bei vollständigen Antwortoptionen
            // immer die beiden rechten Spalten verwenden
            valueIndex = 2;
        }


        // ====================================
        // Werte auf mögliche Probleme prüfen
        // ====================================

        function checkValue(rawValue, description) {

            const value = rawValue.trim();

            if (
                !/^[+-]?\d+$/.test(value) ||
                !Number.isSafeInteger(Number(value))
            ) {

                warnings.push(
                    `${description}: ` +
                    "Der Wert muss eine ganze Zahl sein."
                );

                return;
            }

            const numericValue = Number(value);

            if (seenValues.has(numericValue)) {

                warnings.push(
                    `${description}: ` +
                    `Der Wert ${numericValue} kommt mehrfach vor.`
                );
            }

            seenValues.add(numericValue);
        }


        // Beim Anhängen bestehende Werte berücksichtigen
        if (pasteMode === "append" && data.length) {

            rows.forEach((row, index) => {

                checkValue(
                    row.value,
                    `Bestehender Eintrag ${index + 1}`
                );
            });
        }


        // ====================================
        // Eingefügte Zeilen verarbeiten
        // ====================================

        data.forEach((entry, index) => {

            let value = entry[valueIndex];
            let label = entry[labelIndex];


            // Einzeilige Eingabefelder berücksichtigen
            if (/[\r\n\u0000]/.test(value + label)) {

                warnings.push(
                    `Eintrag ${index + 1}: ` +
                    "Zeilenumbrüche oder Nullzeichen " +
                    "werden durch Leerzeichen ersetzt."
                );

                value = value.replace(/[\r\n\u0000]+/g, " ");
                label = label.replace(/[\r\n\u0000]+/g, " ");
            }


            // Wert prüfen, aber auch bei Warnungen übernehmen
            checkValue(
                value,
                `Eintrag ${index + 1}`
            );


            importedRows.push([
                value,
                label
            ]);
        });


        return {
            rows: importedRows,
            warnings: warnings,
            errors: errors
        };
    }


    

    // ========================================
    // 6. Weitere Bedienelemente
    // ========================================


    // Aktuelle Wertelabel in die Zwischenablage kopieren
    SLCClipboardTable.bindCopyButton(
        copyEditorBtn,
        () => rows.map(row => [
            row.value,
            row.text
        ])
    );


    // Wertelabel aus der Zwischenablage übernehmen
    SLCClipboardTable.bindPasteModal(
        get("clipboardPasteModal"),
        {

            analyze: analyzePastedValues,

            apply: function (data, pasteMode) {

                // Nur bei aktiver Containerbearbeitung übernehmen
                if (
                    restoreFailed ||
                    !["create", "edit", "duplicate"].includes(mode) ||
                    (mode === "edit" && isLocked)
                ) {

                    throw new Error(
                        "Der Container kann nicht bearbeitet werden."
                    );
                }

                const newRows = data.map(entry => ({

                    value: entry[0],
                    text: entry[1]

                }));

                if (pasteMode === "replace") {

                    rows = newRows;
                    currentPage = 0;

                } else {

                    // Zur Seite des ersten neuen Wertes wechseln
                    currentPage = Math.floor(
                        rows.length / PAGE_SIZE
                    );

                    rows = rows.concat(newRows);
                }

                renderRows();
            }
        }
    );




    get("vallab-cancel-btn").addEventListener(
        "click",
        closeEditor
    );

    nameInput.addEventListener("input", syncFields);

    get("vallab-add-row").addEventListener("click", function () {

        rows.push({
            value: "",
            text: ""
        });

        // Zur neu hinzugefügten Zeile wechseln
        currentPage = Math.floor(
            (rows.length - 1) / PAGE_SIZE
        );

        renderRows();

        rowsBody.lastElementChild
            ?.querySelector(".vallab-value")
            ?.focus();
    });

    prevPage.addEventListener("click", function () {
        currentPage--;
        renderRows();
    });

    nextPage.addEventListener("click", function () {
        currentPage++;
        renderRows();
    });

    // ========================================
    // 7. Formulardaten wiederherstellen
    // ========================================

    function restoreDraft() {

        const action = actionField.value || "keep";

        // Auswahl eines bestehenden Containers wiederherstellen
        if (action === "select") {

            const container = JSON.parse(
                get("vallab-target-preview").textContent
            );

            openSelection(container, true);

            return;
        }

        // Nur bei einer laufenden Containeraktion
        // ist eine Wiederherstellung erforderlich
        if (!["create", "edit", "duplicate", "unlink"].includes(action)) {
            return;
        }

        // Beim Lösen einer Zuordnung gibt es
        // keine Wertelabel wiederherzustellen
        if (action === "unlink") {

            openEditor("unlink", {
                name: "",
                rows: []
            });

            return;
        }

        try {

            const values = JSON.parse(valuesField.value);

            // Prüfen, ob die Daten im Editor darstellbar sind
            if (
                !Array.isArray(values) ||
                !values.every(row =>
                    row &&
                    typeof row === "object" &&
                    ["number", "string"].includes(typeof row.value) &&
                    typeof row.text === "string"
                )
            ) {
                throw new Error("Ungültige Wertelabelliste");
            }

            const draft = {

                name: nameField.value,

                rows: values.map(row => ({
                    value: String(row.value),
                    text: row.text
                }))
            };

            openEditor(action, draft);

        } catch (error) {

            console.error(
                "Wertelabel konnten nicht wiederhergestellt werden:",
                error
            );

            restoreFailed = true;
            mode = action;

            editorTitle.textContent =
                "Wiederherstellung fehlgeschlagen";

            editorInfo.textContent =
                "Die bisherigen Wertelabel konnten nicht " +
                "wiederhergestellt werden. Bitte brich die " +
                "Containerbearbeitung ab und beginne erneut.";

            editorFields.classList.add("d-none");
            display.classList.add("d-none");
            editor.classList.remove("d-none");
        }
    }
    


    // ========================================
    // 8. Formular absenden
    // ========================================

    const form = card.closest("form");

    form.addEventListener("submit", function (event) {

        if (restoreFailed) {

            event.preventDefault();

            alert(
                "Bitte brich zunächst die fehlerhafte " +
                "Containerbearbeitung ab."
            );

            return;
        }

        // Sicherheitshalber den letzten Stand
        // der Eingaben an Django übergeben
        syncFields();
    });

    // ========================================
    // Kommunikation mit der Containersuche
    // ========================================

    // Bestehenden Container auswählen
    card.addEventListener("vallab:select", function (event) {

        openSelection(event.detail);

    });

    // Bestehenden Container als Vorlage verwenden
    card.addEventListener("vallab:template", function (event) {

        openEditor("create", null, event.detail);

    });

    // ========================================
    // 9. Initialisierung
    // ========================================

    restoreDraft();

});
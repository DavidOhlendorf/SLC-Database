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

    // Versteckte Django-Formularfelder
    const actionField = get("id_vallab_action");
    const nameField = get("id_vallab_name");
    const valuesField = get("id_vallab_values");
    const sourceIdField = get("id_vallab_source_id");
    const sourceUpdatedAtField = get("id_vallab_source_updated_at");
    const targetIdField = get("id_vallab_target_id");

    // Daten des ursprünglichen Containers
    const sourceName = editor.dataset.sourceName;
    const isLocked = editor.dataset.locked === "true";

    const sourceValues = JSON.parse(
        get("vallab-source-values").textContent
    );

    // Aktueller Bearbeitungszustand
    let mode = "keep";
    let restoreFailed = false;


    // Gemeinsame Wertelabel-Eingabekomponente
    const fields = SLCValLabFields.create({

        onChange: syncFields,

        canPaste: () => (

            !restoreFailed &&

            ["create", "edit", "duplicate"].includes(mode) &&

            !(mode === "edit" && isLocked)

        )

    });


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


        nameField.value = fields.getName();

        valuesField.value = JSON.stringify(
            fields.getValues()
        );

    }


    // ========================================
    // 2. Editor öffnen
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
        selectionPreview.classList.add("d-none");

        editorFields.classList.toggle(
            "d-none",
            action === "unlink"
        );

        // Ausgangsdaten für den neuen Bearbeitungsentwurf
        let rows = sourceValues.map(row => ({
            value: String(row.value),
            text: row.text
        }));

        switch (action) {

            case "create":

                editorTitle.textContent =
                    "Neuen Container erstellen";

                editorInfo.textContent =
                    "Ein neuer Werte-Container wird angelegt.";

                fields.setName("");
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

                    fields.setName(
                        templateContainer.vallabname.slice(0, 249)
                        + "_kopie"
                    );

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

                fields.setName(sourceName);

                break;


            case "duplicate":

                editorTitle.textContent =
                    "Container duplizieren";

                editorInfo.textContent =
                    "Vorlage: " + sourceName +
                    ". Der ursprüngliche Container " +
                    "bleibt unverändert.";

                fields.setName(
                    sourceName.slice(0, 249) + "_kopie"
                );

                break;


            case "unlink":

                editorTitle.textContent =
                    "Containerzuordnung lösen";

                editorInfo.textContent =
                    "Die Zuordnung dieser Variable zum " +
                    "Werte-Container wird entfernt. " +
                    "Der Container selbst bleibt erhalten.";

                fields.setName("");
                rows = [];

                break;
        }

        // Bereits eingegebene Formulardaten wiederherstellen
        if (draft !== null && action !== "unlink") {

            fields.setName(draft.name);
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

        fields.setRows(rows);
    }

    // Bestehenden Container zur Zuordnung vormerken
    function openSelection(container, restored = false) {

        if (!restored) {
            resetSourceFields();
        }

        mode = "select";
        restoreFailed = false;

        fields.setName("");
        fields.setRows([], false);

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
    // 3. Containerbearbeitung abbrechen
    // ========================================

    function closeEditor() {

        mode = "keep";
        restoreFailed = false;


        fields.setName("");
        fields.setRows([], false);


        selectionPreview.classList.add("d-none");
        selectionValues.replaceChildren();


        editor.classList.add("d-none");
        display.classList.remove("d-none");


        resetSourceFields();

        syncFields();

    }


    // ========================================
    // 4. Aktionsbuttons aktivieren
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
    // 5. Weitere Bedienelemente
    // ========================================


    get("vallab-cancel-btn").addEventListener(
        "click",
        closeEditor
    );


    // ========================================
    // 6. Formulardaten wiederherstellen
    // ========================================

    function restoreDraft() {

        const action = actionField.value || "keep";

        // Auswahl eines bestehenden Containers wiederherstellen
        if (action === "select") {

            let container = null;

            try {

                const source = get("vallab-target-preview");

                if (source) {

                    container = JSON.parse(source.textContent);

                }

            } catch (error) {

                console.error(
                    "Containerauswahl konnte nicht wiederhergestellt werden:",
                    error
                );

            }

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
    // 7. Formular absenden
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
    // 8. Initialisierung
    // ========================================

    restoreDraft();

});
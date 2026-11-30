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

    // Sichtbare Eingabefelder
    const nameInput = get("vallab-name-input");
    const rowsBody = get("vallab-editor-rows");
    const rowTemplate = get("vallab-row-template");
    const rowCount = get("vallab-row-count");

    // Versteckte Django-Formularfelder
    const actionField = get("id_vallab_action");
    const nameField = get("id_vallab_name");
    const valuesField = get("id_vallab_values");
    const sourceIdField = get("id_vallab_source_id");
    const sourceUpdatedAtField = get("id_vallab_source_updated_at");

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

        if (mode === "keep" || mode === "unlink") {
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


    function openEditor(action, draft = null) {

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

        editor.classList.add("d-none");
        display.classList.remove("d-none");

        resetSourceFields();
        syncFields();
    }


    // ========================================
    // 5. Aktionsbuttons aktivieren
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
    // 6. Weitere Bedienelemente
    // ========================================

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
    // 9. Initialisierung
    // ========================================

    restoreDraft();

});
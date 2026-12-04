
// static/js/builder/answeroptions_formset.js
// JavaScript für dynamisches Hinzufügen/Löschen von Antwortoptionen im Formset

function nextUidNumber(prefix, tbody) {
  const re = new RegExp("^" + prefix + "(\\d+)$", "i");
  const used = new Set();

  tbody.querySelectorAll("tr").forEach((row) => {
    // Zeilen, die (per JS) gelöscht wurden, ignorieren
    if (row.classList.contains("d-none")) return;

    // Zeilen, die per DELETE markiert sind, ignorieren
    const del = row.querySelector(`input[name$="-DELETE"]`);
    if (del && del.checked) return;

    const uidInput = row.querySelector(`input[name$="-uid"]`);
    if (!uidInput) return;

    const v = (uidInput.value || "").trim();
    const m = v.match(re);
    if (m) used.add(parseInt(m[1], 10));
  });

  // kleinste freie Nummer suchen: 1,2,3,...
  let n = 1;
  while (used.has(n)) n++;
  return n;
}



document.addEventListener("DOMContentLoaded", () => {
    const prefix = "ao";

    const addBtn = document.getElementById("ao-add-row");
    const copyBtn = document.getElementById("ao-copy-btn");
    const tbody = document.getElementById("ao-tbody");
    const tpl = document.getElementById("ao-empty-form-template");

    const totalFormsInput = document.getElementById(`id_${prefix}-TOTAL_FORMS`);


    // Aktuelle, nicht gelöschte Antwortoptionen auslesen
    function getActiveRows() {

        return Array.from(
            tbody.querySelectorAll("tr.ao-row")
        ).filter(row => {

            const deleted = row.querySelector(
                'input[name$="-DELETE"]'
            );

            return !row.classList.contains("d-none") &&
                !deleted?.checked;
        });
    }


    // Inhalte der aktuellen Antwortoptionen auslesen
    function getAnswerOptionData() {

        const fields = [
            "uid",
            "variable",
            "value",
            "label"
        ];

        return getActiveRows().map(row => {

            return fields.map(field => {

                const input = row.querySelector(
                    `input[name$="-${field}"]`
                );

                return input?.value ?? "";
            });

        }).filter(row =>

            // Vollständig leere Zeilen ignorieren
            row.some(cell => cell.trim() !== "")

        );
    }


    // Verfügbarkeit des Kopierbuttons aktualisieren
    function updateCopyButton() {

        copyBtn.disabled =
            getAnswerOptionData().length === 0;
    }




    function setDelete(row, refresh = true) {

        const delInput = row.querySelector(
            `input[name^="${prefix}-"][name$="-DELETE"]`
        );

        if (delInput) delInput.checked = true;

        row.classList.add("d-none");

        if (refresh) {
            updateCopyButton();
        }
    }



    // Delete (Event Delegation)
    tbody.addEventListener("click", (e) => {
        const btn = e.target.closest(".ao-delete-row");
        if (!btn) return;

        const row = btn.closest("tr");
        if (!row) return;

        setDelete(row);
    });


    // Neue Formularzeile erstellen
    function createRow() {

        const idx = parseInt(totalFormsInput.value, 10);

        const html = tpl.innerHTML.replaceAll(
            "__prefix__",
            String(idx)
        );

        tbody.insertAdjacentHTML("beforeend", html);

        totalFormsInput.value = String(idx + 1);

        return tbody.lastElementChild;
    }


    // Einzelne Antwortoption manuell hinzufügen
    addBtn.addEventListener("click", function () {

        const newRow = createRow();

        const uidInput = newRow.querySelector(
            'input[name$="-uid"]'
        );

        if (uidInput && !uidInput.value.trim()) {

            const n = nextUidNumber(prefix, tbody);

            uidInput.value = `${prefix}${n}`;

            uidInput.dispatchEvent(
                new Event("input", { bubbles: true })
            );
        }

        updateCopyButton();
    });




    // ========================================
    // Eingefügte Antwortoptionen analysieren
    // ========================================

    function analyzePastedAnswerOptions(
        data,
        pasteMode,
        columnCount
    ) {

        const importedRows = [];
        const warnings = [];
        const errors = [];

        const seenUids = new Set();


        // Beim Anhängen bereits vergebene IDs berücksichtigen
        if (pasteMode === "append") {

            getAnswerOptionData().forEach(row => {

                const uid = row[0].trim().toLowerCase();

                if (uid) {
                    seenUids.add(uid);
                }
            });
        }


        // Nächste freie ID automatisch erzeugen
        let nextNumber = 1;

        function generateUid() {

            while (
                seenUids.has(`${prefix}${nextNumber}`)
            ) {
                nextNumber++;
            }

            return `${prefix}${nextNumber++}`;
        }


        // Numerische Spalten erkennen
        const firstIsNumeric =
            SLCClipboardTable.isNumericColumn(data, 0);

        const secondIsNumeric =
            SLCClipboardTable.isNumericColumn(data, 1);


        // Spalten zuordnen
        data.forEach((entry, index) => {

            let uid = "";
            let variable = "";
            let value = "";
            let label = "";


            switch (columnCount) {

                case 2:

                    label = entry[1];

                    if (firstIsNumeric) {

                        uid = generateUid();
                        value = entry[0];

                    } else {

                        uid = entry[0];
                    }

                    break;


                case 3:

                    uid = entry[0];
                    label = entry[2];

                    if (secondIsNumeric) {

                        value = entry[1];

                    } else {

                        variable = entry[1];
                    }

                    break;


                case 4:

                    [uid, variable, value, label] = entry;

                    break;
            }


            // Einzeilige Eingabefelder berücksichtigen
            const fields = [uid, variable, value, label];

            if (fields.some(field => /[\r\n]/.test(field))) {

                warnings.push(
                    `Eintrag ${index + 1}: ` +
                    "Zeilenumbrüche werden durch Leerzeichen ersetzt."
                );
            }

            [uid, variable, value, label] = fields.map(
                field => field.replace(/[\r\n]+/g, " ")
            );


            // Hinweise zu fehlenden Pflichtfeldern
            if (!uid.trim()) {

                warnings.push(
                    `Eintrag ${index + 1}: Die ID fehlt.`
                );
            }

            if (!label.trim()) {

                warnings.push(
                    `Eintrag ${index + 1}: Der Antworttext fehlt.`
                );
            }


            // Doppelte IDs erkennen
            const uidKey = uid.trim().toLowerCase();

            if (uidKey) {

                if (seenUids.has(uidKey)) {

                    warnings.push(
                        `Eintrag ${index + 1}: ` +
                        `Die ID "${uid}" kommt mehrfach vor.`
                    );
                }

                seenUids.add(uidKey);
            }


            // Auch korrekturbedürftige Einträge übernehmen
            importedRows.push([
                uid,
                variable,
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
    // Eingefügte Antwortoptionen übernehmen
    // ========================================

    function applyPastedAnswerOptions(data, pasteMode) {

        const fields = [
            "uid",
            "variable",
            "value",
            "label"
        ];


        // Formularzeile mit neuen Inhalten befüllen
        function fillRow(row, entry) {

            fields.forEach((field, index) => {

                const input = row.querySelector(
                    `input[name$="-${field}"]`
                );

                input.value = entry[index];
            });


            // Zeile gegebenenfalls wieder aktivieren
            const delInput = row.querySelector(
                'input[name$="-DELETE"]'
            );

            if (delInput) {
                delInput.checked = false;
            }

            row.classList.remove("d-none");
        }


        if (pasteMode === "replace") {

            // Alle vorhandenen Formularzeilen berücksichtigen
            const existingRows = Array.from(
                tbody.querySelectorAll("tr.ao-row")
            );


            // Vorhandene Zeilen wiederverwenden
            data.forEach((entry, index) => {

                const row = existingRows[index] ||
                    createRow();

                fillRow(row, entry);
            });


            // Nicht mehr benötigte Zeilen löschen
            existingRows.slice(data.length).forEach(row => {

                setDelete(row, false);
            });

        } else {

            // Neue Einträge an bestehende anhängen
            data.forEach(entry => {

                const row = createRow();

                fillRow(row, entry);
            });
        }


        updateCopyButton();
    }


    

    // Antwortoptionen in die Zwischenablage kopieren
    SLCClipboardTable.bindCopyButton(
        copyBtn,
        function () {

            const rows = getAnswerOptionData();

            return SLCClipboardTable.omitEmptyColumns(
                rows,
                [1, 2]
            );
        }
    );


    // Bei Änderungen der Eingabefelder aktualisieren
    tbody.addEventListener("input", updateCopyButton);


    // Initialen Zustand des Buttons setzen
    updateCopyButton();


    // Antwortoptionen aus der Zwischenablage einfügen
    SLCClipboardTable.bindPasteModal(
        document.getElementById("clipboardPasteModal"),
        {
            analyze: analyzePastedAnswerOptions,
            apply: applyPastedAnswerOptions
        }
    );



});

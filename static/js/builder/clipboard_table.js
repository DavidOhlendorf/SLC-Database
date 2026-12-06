
window.SLCClipboardTable = (() => {

    // ========================================
    // 1. Tabelle in TSV umwandeln
    // ========================================

    function toTSV(rows) {

        return rows.map(row => row.map(cell => {

            const text = String(cell ?? "");

            // Sonderzeichen korrekt maskieren
            if (/[\t\r\n"]/.test(text)) {
                return '"' + text.replaceAll('"', '""') + '"';
            }

            return text;

        }).join("\t")).join("\r\n");
    }


    // ========================================
    // 2. TSV in Tabelle umwandeln
    // ========================================

    function fromTSV(text) {

        const input = text.replace(/\r\n?/g, "\n");

        const rows = [];

        let row = [];
        let cell = "";
        let inQuotes = false;
        let closedQuote = false;

        function finishCell() {
            row.push(cell);
            cell = "";
            closedQuote = false;
        }

        function finishRow() {

            finishCell();

            // Vollständig leere Zeilen ignorieren
            if (row.length !== 1 || row[0] !== "") {
                rows.push(row);
            }

            row = [];
        }

        for (let i = 0; i < input.length; i++) {

            const char = input[i];

            // Inhalt innerhalb von Anführungszeichen
            if (inQuotes) {

                if (char === '"') {

                    if (input[i + 1] === '"') {
                        cell += '"';
                        i++;
                    } else {
                        inQuotes = false;
                        closedQuote = true;
                    }

                } else {
                    cell += char;
                }

                continue;
            }

            if (char === "\t") {

                finishCell();

            } else if (char === "\n") {

                finishRow();

            } else if (closedQuote) {

                throw new Error(
                    "Ungültiger Text nach einem Anführungszeichen."
                );

            } else if (char === '"' && cell === "") {

                inQuotes = true;

            } else {

                cell += char;
            }
        }

        if (inQuotes) {
            throw new Error(
                "Ein Anführungszeichen wurde nicht geschlossen."
            );
        }

        finishRow();

        return rows;
    }


    // ========================================
    // 3. Tabelle in Zwischenablage kopieren
    // ========================================

    async function copy(rows) {

        if (!navigator.clipboard?.writeText) {

            throw new Error(
                "Die Zwischenablage ist nicht verfügbar."
            );
        }

        await navigator.clipboard.writeText(toTSV(rows));
    }



    // ========================================
    // 4. Kopierbutton mit Datenquelle verbinden
    // ========================================


    function bindCopyButton(button, getRows) {

        if (!button) return;

        const label = button.querySelector(
            "[data-clipboard-label]"
        );

        const icon = button.querySelector("i");

        const originalLabel = label.textContent.trim();
        const originalIcon = icon.className;

        let resetTimer;


        // Rückmeldung am Button anzeigen
        function setFeedback(message, iconClass) {

            label.textContent = message;
            icon.className = iconClass;

            const tooltip =
                bootstrap.Tooltip.getInstance(button);

            if (tooltip) {

                tooltip.setContent({
                    ".tooltip-inner": message
                });
            }
        }


        button.addEventListener("click", async function () {

            clearTimeout(resetTimer);

            try {

                const rows = getRows();

                if (!rows.length) {

                    setFeedback(
                        "Keine Werte vorhanden",
                        "fa-solid fa-triangle-exclamation text-warning"
                    );

                } else {

                    await copy(rows);

                    setFeedback(
                        "Kopiert!",
                        "fa-solid fa-check text-success"
                    );
                }

            } catch (error) {

                console.error("Kopieren fehlgeschlagen:", error);

                setFeedback(
                    "Kopieren fehlgeschlagen",
                    "fa-solid fa-triangle-exclamation text-danger"
                );
            }


            // Ursprünglichen Zustand wiederherstellen
            clearTimeout(resetTimer);

            resetTimer = setTimeout(() => {

                setFeedback(
                    originalLabel,
                    originalIcon
                );

            }, 2500);
        });
    }



    // ========================================
    // 5. Statische Datenquellen verbinden
    // ========================================

    document.addEventListener("DOMContentLoaded", function () {

        document.querySelectorAll(
            "[data-clipboard-source]"
        ).forEach(button => {

            bindCopyButton(button, function () {

                const source = document.getElementById(
                    button.dataset.clipboardSource
                );

                const columns =
                    button.dataset.clipboardColumns.split(",");

                const data = JSON.parse(source.textContent);


                const rows = data.map(row =>
                    columns.map(column => row[column])
                );

                // Spezielle Spaltenbehandlung für Antwortoptionen
                if (button.hasAttribute(
                    "data-clipboard-answer-options"
                )) {

                    return compactAnswerOptions(rows);

                }

                const optionalColumns = (
                    button.dataset.clipboardOptionalColumns || ""
                ).split(",");

                const optionalIndices = columns
                    .map((column, index) =>
                        optionalColumns.includes(column)
                            ? index
                            : -1
                    )
                    .filter(index => index !== -1);

                return omitEmptyColumns(
                    rows,
                    optionalIndices
                );

            });
        });
    });


    // ========================================
    // 6. Einfügemodal mit Editor verbinden
    // ========================================

    function bindPasteModal(modal, options) {

        if (!modal) return;

        const get = id => modal.querySelector("#" + id);

        const input = get("clipboard-paste-input");
        const preview = get("clipboard-paste-preview");
        const status = get("clipboard-paste-status");
        const replace = get("clipboard-paste-replace");
        const append = get("clipboard-paste-append");
        const hint = get("clipboard-paste-hint");
        const confirm = get("clipboard-paste-confirm");

        const PREVIEW_LIMIT = 10;


        // Vorschau und Validierung aktualisieren
        function refresh() {

            const mode = append.checked
                ? "append"
                : "replace";

            preview.replaceChildren();

            confirm.disabled = true;
            confirm.textContent = "Übernehmen";

            status.className = "small text-muted mb-3";

            hint.textContent = mode === "replace"
                ? "Die bisherigen Einträge werden ersetzt."
                : "Die bisherigen Einträge bleiben erhalten.";


            let result;

            try {

                const table = preparePasteTable(
                    fromTSV(input.value)
                );

                result = options.analyze(
                    table.rows,
                    mode,
                    table.columnCount
                );

            } catch (error) {

                status.className = "small text-danger mb-3";
                status.textContent = error.message;

                return null;
            }



            // Vorschau auf die ersten 10 Einträge begrenzen
            result.rows.slice(0, PREVIEW_LIMIT).forEach(entry => {

                const row = document.createElement("tr");

                entry.forEach(value => {

                    const cell = document.createElement("td");
                    cell.textContent = value;
                    row.appendChild(cell);

                });

                preview.appendChild(row);
            });


            // Validierungsfehler anzeigen
            if (result.errors.length) {

                status.className = "small text-danger mb-3";

                const messages = result.errors.slice(0, 5);

                if (result.errors.length > 5) {

                    messages.push(
                        `… und ${result.errors.length - 5} weitere Fehler.`
                    );
                }

                status.textContent = messages.join("\n");

                return null;
            }


            // Noch keine Daten eingegeben
            if (!result.rows.length) {

                status.textContent =
                    "Noch keine Einträge eingefügt.";

                return null;
            }



            // Erkannte Einträge und mögliche Warnungen
            const warnings = result.warnings || [];

            status.className = warnings.length
                ? "small text-warning-emphasis mb-3"
                : "small text-success mb-3";

            status.textContent =
                `${result.rows.length} Einträge erkannt.`;

            if (result.rows.length > PREVIEW_LIMIT) {

                status.textContent +=
                    ` Vorschau: ${PREVIEW_LIMIT} von ` +
                    `${result.rows.length} Einträgen.`;
            }

            // Warnungen anzeigen, aber Übernahme erlauben
            if (warnings.length) {

                const messages = warnings.slice(0, 5);

                if (warnings.length > 5) {

                    messages.push(
                        `… und ${warnings.length - 5} weitere Hinweise.`
                    );
                }

                status.textContent +=
                    "\n\nBitte prüfe folgende Hinweise:\n" +
                    messages.join("\n");

                status.textContent +=
                    "\nDie Einträge können nach der Übernahme " +
                    "im Editor korrigiert werden.";
            }



            confirm.textContent =
                `${result.rows.length} Einträge übernehmen`;

            confirm.disabled = false;

            return {
                rows: result.rows,
                mode: mode
            };
        }


        // Bei jedem Öffnen mit leerer Eingabe beginnen
        modal.addEventListener("show.bs.modal", function () {

            input.value = "";
            replace.checked = true;
            append.checked = false;

            refresh();
        });

        modal.addEventListener("shown.bs.modal", function () {

            input.focus();
        });


        // Live-Vorschau
        input.addEventListener("input", refresh);

        replace.addEventListener("change", refresh);
        append.addEventListener("change", refresh);


        // Einträge an den Editor übergeben
        confirm.addEventListener("click", function () {

            // Sicherheitshalber erneut validieren
            const result = refresh();

            if (!result) return;

            try {

                options.apply(result.rows, result.mode);

                bootstrap.Modal.getInstance(modal).hide();

            } catch (error) {

                status.className = "small text-danger mb-3";
                status.textContent = error.message;
                confirm.disabled = true;
            }
        });
    }


    // ========================================
    // 7. Leere optionale Spalten entfernen
    // ========================================

    function omitEmptyColumns(rows, optionalColumns = []) {

        if (!rows.length) return [];

        const keepColumns = rows[0].map((cell, index) => {

            // Pflichtspalten immer beibehalten
            if (!optionalColumns.includes(index)) {
                return true;
            }

            // Optionale Spalten nur bei vorhandenen
            // Inhalten beibehalten
            return rows.some(row =>
                String(row[index] ?? "").trim() !== ""
            );
        });

        return rows.map(row =>
            row.filter((cell, index) => keepColumns[index])
        );
    }

    // ========================================
    // Spaltenstruktur von Antwortoptionen
    // nur bei eindeutiger Zuordnung reduzieren
    // ========================================

    function compactAnswerOptions(rows) {

        if (!rows.length) return [];

        // Einheitliche String-Darstellung
        const normalized = rows.map(row =>
            row.map(cell => String(cell ?? ""))
        );

        const hasVariable = normalized.some(
            row => row[1].trim() !== ""
        );

        const hasValue = normalized.some(
            row => row[2].trim() !== ""
        );


        // Beide optionalen Spalten enthalten Informationen
        if (hasVariable && hasValue) {

            return normalized;

        }


        // Vollständig leere optionale Spalten entfernen
        const compact = omitEmptyColumns(
            normalized,
            [1, 2]
        );


        // Zweispaltige Tabelle: UID und Label
        if (!hasVariable && !hasValue) {

            // Numerische UIDs würden beim Einfügen
            // fälschlicherweise als Werte interpretiert
            if (isNumericColumn(compact, 0)) {

                return normalized;

            }

            return compact;
        }


        // Dreispaltige Tabelle:
        // UID, Variable/Wert, Label
        const middleIsNumeric = isNumericColumn(
            compact,
            1
        );


        // Numerische mittlere Spalten werden beim
        // Einfügen als Werte interpretiert
        if (hasValue && middleIsNumeric) {

            return compact;

        }


        // Nichtnumerische mittlere Spalten werden
        // als Variablennamen interpretiert
        if (hasVariable && !middleIsNumeric) {

            return compact;

        }


        // Mehrdeutige Spaltenstruktur:
        // alle vier Spalten beibehalten
        return normalized;

    }



    // ========================================
    // 8. Eingefügte Tabellen vorbereiten
    // ========================================

    function preparePasteTable(data) {

        // Vollständig leere Zeilen entfernen
        const rows = data.filter(row =>
            row.some(cell => cell.trim() !== "")
        );

        if (!rows.length) {

            return {
                rows: [],
                columnCount: 0
            };
        }

        // Spaltenanzahl anhand der ersten Zeile bestimmen
        const columnCount = rows[0].length;

        if (columnCount < 2 || columnCount > 4) {

            throw new Error(
                "Es werden zwei bis vier Spalten erwartet."
            );
        }

        // Einheitliche Tabellenstruktur sicherstellen
        rows.forEach((row, index) => {

            if (row.length !== columnCount) {

                throw new Error(
                    `Eintrag ${index + 1}: ` +
                    `${row.length} statt ${columnCount} Spalten.`
                );
            }
        });

        return {
            rows: rows,
            columnCount: columnCount
        };
    }


    // ========================================
    // 9. Numerische Spalten erkennen
    // ========================================

    function isNumericColumn(rows, columnIndex) {

        const values = rows
            .map(row => (row[columnIndex] ?? "").trim())
            .filter(value => value !== "");

        // Mindestens ein Wert muss vorhanden sein
        if (!values.length) {
            return false;
        }

        // Alle vorhandenen Werte müssen numerisch sein
        return values.every(value =>
            /^[+-]?\d+(?:[.,]\d+)?$/.test(value)
        );
    }





    // Öffentlich verfügbare Funktionen
    
    return {
        toTSV,
        fromTSV,
        copy,
        bindCopyButton,
        bindPasteModal,
        omitEmptyColumns,
        compactAnswerOptions,
        isNumericColumn,
        preparePasteTable

    };

})();

window.SLCValLabFields = (() => {

    function create({
        onChange = () => {},
        canPaste = () => true
    } = {}) {

        const get = id => document.getElementById(id);

        // Eingabefelder und Tabelle
        const nameInput = get("vallab-name-input");
        const rowsBody = get("vallab-editor-rows");
        const rowTemplate = get("vallab-row-template");
        const rowCount = get("vallab-row-count");

        // Zwischenablage
        const copyButton = get("vallab-copy-editor-btn");
        const pasteButton = get("vallab-paste-editor-btn");

        // Seitennavigation
        const pagination = get("vallab-pagination");
        const pageInfo = get("vallab-page-info");
        const prevPage = get("vallab-prev-page");
        const nextPage = get("vallab-next-page");

        const PAGE_SIZE = 50;

        let rows = [];
        let currentPage = 0;


        // ========================================
        // 1. Wertelabel für Django aufbereiten
        // ========================================

        function getValues() {

            return rows.map((row, index) => {

                const rawValue = row.value.trim();
                const numericValue = Number(rawValue);

                const validInteger =
                    /^[+-]?\d+$/.test(rawValue) &&
                    Number.isSafeInteger(numericValue);

                return {
                    value: validInteger
                        ? numericValue
                        : rawValue,

                    order: index + 1,
                    text: row.text
                };

            });

        }


        // ========================================
        // 2. Tabellenzeilen darstellen
        // ========================================

        function renderRows(notify = true) {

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

            const end = Math.min(
                start + PAGE_SIZE,
                rows.length
            );


            for (let index = start; index < end; index++) {

                const row = rowTemplate.content
                    .firstElementChild.cloneNode(true);

                const valueInput =
                    row.querySelector(".vallab-value");

                const textInput =
                    row.querySelector(".vallab-text");

                const removeButton =
                    row.querySelector(".vallab-remove");


                valueInput.value = rows[index].value;
                textInput.value = rows[index].text;


                valueInput.addEventListener(
                    "input",
                    function () {

                        rows[index].value = this.value;

                        onChange();

                    }
                );


                textInput.addEventListener(
                    "input",
                    function () {

                        rows[index].text = this.value;

                        onChange();

                    }
                );


                removeButton.addEventListener(
                    "click",
                    function () {

                        rows.splice(index, 1);

                        renderRows();

                    }
                );


                rowsBody.appendChild(row);
            }


            rowCount.textContent = rows.length;

            copyButton.disabled = rows.length === 0;
            pasteButton.disabled = !canPaste();


            pagination.classList.toggle(
                "d-none",
                pageCount <= 1
            );

            pageInfo.textContent = rows.length
                ? `${start + 1}–${end} von ${rows.length}`
                : "0 Werte";

            prevPage.disabled = currentPage === 0;
            nextPage.disabled = currentPage >= pageCount - 1;


            if (notify) {

                onChange();

            }

        }


        // ========================================
        // 3. Wertelabel von außen übernehmen
        // ========================================

        function setRows(entries, notify = true) {

            rows = entries.map(row => ({

                value: String(row.value),
                text: row.text

            }));

            currentPage = 0;

            renderRows(notify);

        }


        function getName() {

            return nameInput.value;

        }


        function setName(name) {

            nameInput.value = name;

        }


        // ========================================
        // 4. Eingefügte Wertelabel analysieren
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
        // 5. Zwischenablage
        // ========================================

        SLCClipboardTable.bindCopyButton(
            copyButton,
            () => rows.map(row => [
                row.value,
                row.text
            ])
        );


        SLCClipboardTable.bindPasteModal(
            get("clipboardPasteModal"),
            {

                analyze: analyzePastedValues,

                apply: function (data, pasteMode) {

                    if (!canPaste()) {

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

                        currentPage = Math.floor(
                            rows.length / PAGE_SIZE
                        );

                        rows = rows.concat(newRows);

                    }

                    renderRows();

                }

            }
        );


        // ========================================
        // 6. Weitere Bedienelemente
        // ========================================

        nameInput.addEventListener(
            "input",
            onChange
        );


        get("vallab-add-row").addEventListener(
            "click",
            function () {

                rows.push({
                    value: "",
                    text: ""
                });

                currentPage = Math.floor(
                    (rows.length - 1) / PAGE_SIZE
                );

                renderRows();

                rowsBody.lastElementChild
                    ?.querySelector(".vallab-value")
                    ?.focus();

            }
        );


        prevPage.addEventListener("click", function () {

            currentPage--;

            renderRows();

        });


        nextPage.addEventListener("click", function () {

            currentPage++;

            renderRows();

        });


        // ========================================
        // 7. Öffentliche Schnittstelle
        // ========================================

        return {
            getName,
            setName,
            getValues,
            setRows
        };

    }

    return {
        create
    };

})();
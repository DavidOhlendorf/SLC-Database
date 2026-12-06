document.addEventListener("DOMContentLoaded", function () {

    const get = id => document.getElementById(id);

    const editor = get("vallab-management-editor");

    if (!editor) return;


    // Gemeinsame Containersuche
    const browser = get("vallab-browser");
    const browserAPI = browser.vallabBrowser;

    const preview = get("vallab-browser-preview");


    // Aktionsbuttons
    const newButton = get("vallab-new-btn");

    const editButton = get(
        "vallab-management-edit-btn"
    );

    const duplicateButton = get(
        "vallab-management-duplicate-btn"
    );

    const deleteButton = get(
    "vallab-management-delete-btn"
    );


    // Löschmodal
    const deleteModalElement = get("vallabDeleteModal");
    const deleteForm = get("vallab-delete-form");

    const deleteName = get("vallab-delete-name");
    const deleteUsage = get("vallab-delete-usage");
    const deleteErrors = get("vallab-delete-errors");

    const deleteConfirmButton = get(
        "vallab-delete-confirm-btn"
    );


    // Editor und Formular
    const title = get("vallab-management-title");
    const info = get("vallab-management-info");
    const errors = get("vallab-management-errors");

    const message = get("vallab-management-message");

    const form = get("vallab-management-form");
    const fieldset = get("vallab-management-fieldset");

    const saveButton = get("vallab-management-save-btn");

    const cancelButton = get(
        "vallab-management-cancel-btn"
    );


    // Aktueller Bearbeitungszustand
    let mode = null;
    let sourceContainer = null;

    let opening = false;
    let saving = false;

    let deleting = false;
    let deleteTarget = null;


    // Gemeinsame Wertelabel-Eingabekomponente
    const fields = SLCValLabFields.create({

        canPaste: () => (
            mode !== null && !saving
        )

    });


    // ========================================
    // 1. Aktionsbuttons aktualisieren
    // ========================================

    function updateActions() {

        const container =
            browserAPI.getSelectedContainer();

        const busy =
           opening || saving || deleting || mode !== null;

        newButton.disabled = busy;

        editButton.disabled =
            busy || !container || container.locked;

        duplicateButton.disabled =
            busy || !container;

        deleteButton.disabled =
            busy || !container || container.locked;

    }


    // ========================================
    // 2. Suche vorübergehend deaktivieren
    // ========================================

    function setBrowserDisabled(disabled) {

        const elements = [

            get("vallab-search-input"),
            get("vallab-filter-locked"),
            get("vallab-filter-usage"),
            get("vallab-search-results"),
            get("vallab-search-pagination"),

            preview

        ];


        elements.forEach(element => {

            if (element) {

                element.inert = disabled;

            }

        });

    }


    // ========================================
    // 3. Meldungen und Fehler darstellen
    // ========================================

    function showMessage(text = "", success = true) {

        message.textContent = text;

        message.classList.toggle(
            "d-none",
            !text
        );

        message.classList.toggle(
            "alert-success",
            success
        );

        message.classList.toggle(
            "alert-danger",
            !success
        );

    }


    function showErrors(messages = []) {

        errors.replaceChildren();

        errors.classList.toggle(
            "d-none",
            messages.length === 0
        );

        if (!messages.length) return;


        const list = document.createElement("ul");

        list.className = "mb-0 ps-3";


        messages.forEach(text => {

            const item = document.createElement("li");

            item.textContent = text;

            list.appendChild(item);

        });


        errors.appendChild(list);

    }


    // ========================================
    // 4. Editor öffnen
    // ========================================

    function openEditor(action, container = null) {

        mode = action;
        sourceContainer = container;

        showErrors();
        showMessage();


        let name = "";

        let values = container
            ? container.values
            : [];


        switch (action) {

            case "create":

                title.textContent =
                    "Neuen Container erstellen";

                info.textContent =
                    "Der neue Werte-Container wird " +
                    "zunächst ohne Variablenzuordnung angelegt.";

                break;


            case "edit":

                title.textContent =
                    "Container bearbeiten";

                info.textContent =
                    "Änderungen betreffen alle Variablen, " +
                    "die diesen Container verwenden.";

                name = container.vallabname;

                break;


            case "duplicate":

                title.textContent =
                    "Container duplizieren";

                info.textContent =
                    "Vorlage: " + container.vallabname +
                    ". Der ursprüngliche Container " +
                    "bleibt unverändert.";

                name =
                    container.vallabname.slice(0, 249)
                    + "_kopie";

                break;

        }


        fields.setName(name);
        fields.setRows(values, false);


        setBrowserDisabled(true);

        preview.classList.add("d-none");
        editor.classList.remove("d-none");


        updateActions();

        get("vallab-name-input").focus();

    }


    // ========================================
    // 5. Bestehenden Container öffnen
    // ========================================

    async function openExisting(action) {

        if (opening || saving || mode !== null) return;


        const selected =
            browserAPI.getSelectedContainer();


        if (!selected) return;

        if (action === "edit" && selected.locked) return;


        opening = true;

        showMessage();

        setBrowserDisabled(true);

        updateActions();


        try {

            // Aktuellen und vollständigen Containerstand abrufen
            const container =
                await browserAPI.loadAllValues(true, true);


            if (
                !container ||
                container.id !== selected.id ||
                container.values_truncated
            ) {

                showMessage(
                    "Die vollständigen Wertelabel konnten " +
                    "nicht geladen werden.",
                    false
                );

                return;

            }


            // Sperrstatus nach dem Abruf erneut prüfen
            if (action === "edit" && container.locked) {

                showMessage(
                    "Dieser Container ist inzwischen gesperrt.",
                    false
                );

                return;

            }


            openEditor(action, container);


        } catch (error) {

            console.error(error);

            showMessage(
                "Der Container konnte nicht geöffnet werden.",
                false
            );


        } finally {

            opening = false;

            setBrowserDisabled(mode !== null);

            updateActions();

        }

    }


    // ========================================
    // 6. Editor schließen
    // ========================================

    function closeEditor() {

        if (saving) return;


        mode = null;
        sourceContainer = null;


        fields.setName("");
        fields.setRows([], false);


        showErrors();


        editor.classList.add("d-none");
        preview.classList.remove("d-none");


        setBrowserDisabled(false);

        updateActions();

    }


    // ========================================
    // 7. Speicherzustand aktualisieren
    // ========================================

    function setSaving(active) {

        saving = active;

        fieldset.disabled = active;
        saveButton.disabled = active;
        cancelButton.disabled = active;

        updateActions();

    }


    // ========================================
    // 8. Container speichern
    // ========================================

    async function saveContainer(event) {

        event.preventDefault();

        if (!mode || saving) return;


        showErrors();


        const data = new FormData(form);

        data.set(
            "vallabname",
            fields.getName()
        );

        data.set(
            "values",
            JSON.stringify(fields.getValues())
        );


        let url = form.dataset.createUrl;


        if (mode === "edit") {

            url = form.dataset.editUrl.replace(
                "/0/edit/",
                `/${sourceContainer.id}/edit/`
            );

            data.set(
                "updated_at",
                sourceContainer.updated_at
            );

        }


        setSaving(true);

        let savedContainer = null;


        try {

            const response = await fetch(url, {

                method: "POST",

                headers: {
                    "Accept": "application/json"
                },

                body: data

            });


            const contentType =
                response.headers.get("content-type") || "";


            const result = contentType.includes("application/json")
                ? await response.json()
                : null;


            if (!response.ok || !result?.ok) {

                const messages = Object.values(
                    result?.errors || {}
                ).flat();


                if (messages.length) {

                    showErrors(messages);

                } else if (response.status === 403) {

                    showErrors([
                        "Die Speicherung ist nicht erlaubt. " +
                        "Bitte prüfe deine Anmeldung " +
                        "und Berechtigungen."
                    ]);

                } else {

                    showErrors([
                        "Die Speicherung konnte nicht bestätigt " +
                        "werden. Bitte prüfe den Containerbestand " +
                        "vor einem erneuten Versuch."
                    ]);

                }

                return;

            }


            savedContainer = result;


        } catch (error) {

            console.error(error);

            showErrors([
                "Die Speicherung konnte nicht bestätigt werden. " +
                "Bitte prüfe deine Verbindung und den " +
                "Containerbestand."
            ]);

            return;


        } finally {

            setSaving(false);

        }


        // Erfolgreiche Speicherung
        closeEditor();

        showMessage(
            savedContainer.message ||
            "Werte-Container gespeichert."
        );


        // Suche aktualisieren und gespeicherten
        // Container erneut auswählen
        browserAPI.refreshAfterSave(
            savedContainer
        );

    }

    // ========================================
    // 9. Container löschen
    // ========================================

    function showDeleteErrors(messages = []) {

        deleteErrors.textContent =
            messages.join("\n");

        deleteErrors.classList.toggle(
            "d-none",
            messages.length === 0
        );

    }


    // Bestätigungsdialog öffnen
    function openDeleteModal() {

        if (
            opening ||
            saving ||
            deleting ||
            mode !== null
        ) return;


        const container =
            browserAPI.getSelectedContainer();

        if (!container || container.locked) return;


        // Stand zum Zeitpunkt der Bestätigung merken
        deleteTarget = {

            id: container.id,

            vallabname: container.vallabname,

            updated_at: container.updated_at,

            usage_count: container.usage_count

        };


        showMessage();
        showDeleteErrors();


        deleteName.textContent =
            deleteTarget.vallabname;


        const isUsed =
            deleteTarget.usage_count > 0;


        deleteUsage.classList.toggle(
            "alert-warning",
            isUsed
        );

        deleteUsage.classList.toggle(
            "alert-secondary",
            !isUsed
        );


        if (isUsed) {

            deleteUsage.textContent =
                `Dieser Container wird von ` +
                `${deleteTarget.usage_count} Variable(n) verwendet. ` +
                `Beim Löschen werden deren Wertelabelzuordnungen ` +
                `entfernt. Die Variablen selbst bleiben erhalten.`;

        } else {

            deleteUsage.textContent =
                "Dieser Container wird aktuell von " +
                "keiner Variable verwendet.";

        }


        bootstrap.Modal.getOrCreateInstance(
            deleteModalElement
        ).show();

    }


    // Löschvorgang starten oder beenden
    function setDeleting(active) {

        deleting = active;

        deleteConfirmButton.disabled = active;


        // Während der Anfrage darf das Modal
        // nicht geschlossen werden
        deleteModalElement.querySelectorAll(
            "[data-bs-dismiss='modal']"
        ).forEach(button => {

            button.disabled = active;

        });


        updateActions();

    }


    // Container endgültig löschen
    async function deleteContainer(event) {

        event.preventDefault();

        if (!deleteTarget || deleting) return;


        showDeleteErrors();


        const data = new FormData(deleteForm);

        data.set(
            "updated_at",
            deleteTarget.updated_at
        );

        data.set(
            "usage_count",
            deleteTarget.usage_count
        );


        const url = deleteForm.dataset.deleteUrl.replace(
            "/0/delete/",
            `/${deleteTarget.id}/delete/`
        );


        setDeleting(true);

        let result;


        try {

            const response = await fetch(url, {

                method: "POST",

                headers: {
                    "Accept": "application/json"
                },

                body: data

            });


            const contentType =
                response.headers.get("content-type") || "";


            result = contentType.includes("application/json")
                ? await response.json()
                : null;


            if (!response.ok || !result?.ok) {

                const messages = Object.values(
                    result?.errors || {}
                ).flat();


                if (messages.length) {

                    showDeleteErrors(messages);

                } else if (response.status === 403) {

                    showDeleteErrors([
                        "Du bist nicht berechtigt, " +
                        "diesen Container zu löschen."
                    ]);

                } else {

                    showDeleteErrors([
                        "Die Löschung konnte nicht bestätigt werden. " +
                        "Bitte prüfe den Containerbestand."
                    ]);

                }

                return;

            }


        } catch (error) {

            console.error(error);

            showDeleteErrors([
                "Die Löschung konnte nicht bestätigt werden. " +
                "Bitte prüfe deine Verbindung und den Containerbestand."
            ]);

            return;


        } finally {

            setDeleting(false);

        }


        // Erfolgreiche Löschung
        bootstrap.Modal.getInstance(
            deleteModalElement
        ).hide();


        deleteTarget = null;


        showMessage(
            result.message ||
            "Werte-Container gelöscht."
        );


        // Aktuelle Ergebnisliste neu laden
        browserAPI.refreshAfterDelete();

    }



    // ========================================
    // 10. Event-Listener
    // ========================================

    newButton.addEventListener("click", function () {

        openEditor("create");

    });


    editButton.addEventListener("click", function () {

        openExisting("edit");

    });


    duplicateButton.addEventListener("click", function () {

        openExisting("duplicate");

    });


    cancelButton.addEventListener(
        "click",
        closeEditor
    );


    form.addEventListener(
        "submit",
        saveContainer
    );


    browser.addEventListener(
        "vallab:selection-change",
        updateActions
    );

    // Löschdialog öffnen
    deleteButton.addEventListener(
        "click",
        openDeleteModal
    );


    // Löschung bestätigen
    deleteForm.addEventListener(
        "submit",
        deleteContainer
    );


    // Schließen während einer laufenden
    // Löschanfrage verhindern
    deleteModalElement.addEventListener(
        "hide.bs.modal",
        function (event) {

            if (deleting) {

                event.preventDefault();

            }

        }
    );


    // Beim Schließen den vorgemerkten
    // Löschvorgang verwerfen
    deleteModalElement.addEventListener(
        "hidden.bs.modal",
        function () {

            deleteTarget = null;

            showDeleteErrors();

        }
    );


    // ========================================
    // 11. Initialisierung
    // ========================================

    updateActions();

});
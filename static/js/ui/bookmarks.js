document.addEventListener("DOMContentLoaded", () => {

    const modal = document.getElementById("bookmarkModal");

    if (!modal) return;

    const container = modal.querySelector("#bookmarkListContainer");
    const errorBox = modal.querySelector("#bookmarkError");
    const createForm = modal.querySelector("#bookmarkCreateForm");
    const nameInput = modal.querySelector("#bookmarkListName");

    const csrfToken = createForm.querySelector(
        "[name=csrfmiddlewaretoken]"
    ).value;

    let activeButton = null;
    let busy = false;


    // Fehlermeldungen anzeigen
    function showError(message) {
        errorBox.textContent = message;
        errorBox.classList.remove("d-none");
    }

    function clearError() {
        errorBox.textContent = "";
        errorBox.classList.add("d-none");
    }


    // Bedienelemente während einer Anfrage sperren
    function setBusy(value) {

        busy = value;

        modal.querySelectorAll(
            '#bookmarkListContainer input, ' +
            '#bookmarkCreateForm input, ' +
            '#bookmarkCreateForm button'
        ).forEach(element => {
            element.disabled = value;
        });

    }


    // Lesezeichen-Icon aktualisieren
    function updateButton(saved) {
        if (!activeButton) return;

        const url = activeButton.dataset.bookmarkUrl;

        document.querySelectorAll("[data-bookmark-url]").forEach(button => {
            if (button.dataset.bookmarkUrl !== url) return;

            const icon = button.querySelector(".fa-bookmark");

            if (!icon) return;

            icon.classList.toggle("fa-solid", saved);
            icon.classList.toggle("fa-regular", !saved);
        });
    }


    // Merklisten im Modal darstellen
    function renderLists(lists) {

        container.replaceChildren();

        if (!lists.length) {

            const empty = document.createElement("div");

            empty.className = "text-muted small py-2";
            empty.textContent = "Du hast noch keine Merklisten.";

            container.appendChild(empty);
            return;

        }

        lists.forEach(item => {

            const label = document.createElement("label");

            label.className = (
                "list-group-item list-group-item-action " +
                "d-flex align-items-center gap-2"
            );

            const checkbox = document.createElement("input");

            checkbox.type = "checkbox";
            checkbox.className = "form-check-input m-0 flex-shrink-0";
            checkbox.checked = item.selected;

            const name = document.createElement("span");
            name.className = "text-break";
            name.textContent = item.name;

            checkbox.addEventListener("change", async () => {

                const success = await requestMembership({
                    action: checkbox.checked ? "add" : "remove",
                    list_id: item.id,
                });

                if (!success) {
                    checkbox.checked = item.selected;
                }

            });

            label.append(checkbox, name);
            container.appendChild(label);

        });

    }


    // Zuordnungen laden oder ändern
    async function requestMembership(data = null) {

        if (!activeButton || busy) return false;

        clearError();
        setBusy(true);

        try {

            const options = {
                method: data ? "POST" : "GET",
                headers: {
                    "Accept": "application/json",
                },
                cache: "no-store",
            };

            if (data) {

                options.body = new URLSearchParams({
                    ...data,
                    csrfmiddlewaretoken: csrfToken,
                });

            }

            const response = await fetch(
                activeButton.dataset.bookmarkUrl,
                options
            );

            if (response.redirected) {
                throw new Error(
                    "Deine Sitzung ist möglicherweise abgelaufen. " +
                    "Bitte lade die Seite neu."
                );
            }

            const result = await response.json().catch(() => null);

            if (!response.ok || !result) {
                throw new Error(
                    result?.error ||
                    "Die Merkliste konnte nicht geladen oder geändert werden."
                );
            }

            renderLists(result.lists);
            updateButton(result.saved);

            return true;

        } catch (error) {

            if (!data) {
                container.replaceChildren();
            }

            showError(error.message);
            return false;


        } finally {

            setBusy(false);

        }

    }


    // Modal öffnen und Listen laden
    modal.addEventListener("show.bs.modal", event => {

        if (busy || !event.relatedTarget?.dataset.bookmarkUrl) {
            event.preventDefault();
            return;
        }

        activeButton = event.relatedTarget;

        createForm.reset();
        container.textContent = "Merklisten werden geladen …";

        requestMembership();

    });


    // Neue Merkliste erstellen
    createForm.addEventListener("submit", async event => {

        event.preventDefault();

        const success = await requestMembership({
            action: "create",
            name: nameInput.value.trim(),
        });

        if (success) {
            nameInput.value = "";
        }

    });

});
document.addEventListener("DOMContentLoaded", function () {

    const surveySelect = document.getElementById("id_survey");
    const waveSelect = document.getElementById("id_wave");
    const exportTypeSelect = document.getElementById("id_export_type");
    const exportButton = document.getElementById("exportButton");
    const bookmarkSelect = document.getElementById("id_bookmark");

    // Export persönlicher Merklisten
    if (bookmarkSelect && exportTypeSelect && exportButton) {

        function updateBookmarkExport() {
            exportButton.disabled = !bookmarkSelect.value;
        }

        bookmarkSelect.addEventListener(
            "change",
            updateBookmarkExport
        );

        updateBookmarkExport();

        return;
    }

    // Export von Befragungen
    if (
        !surveySelect ||
        !waveSelect ||
        !exportTypeSelect ||
        !exportButton
    ) {
        return;
    }

    // Alle ursprünglichen Befragtengruppen zwischenspeichern.
    const allWaveOptions = Array.from(waveSelect.options);

    const detailOption = exportTypeSelect.querySelector(
        'option[value="questions_detail"]'
    );

    function updateExportTypes() {

        const hasWave = Boolean(waveSelect.value);

        detailOption.disabled = !hasWave;

        if (!hasWave && exportTypeSelect.value === "questions_detail") {
            exportTypeSelect.value = "questions_compact";
        }

        const availableExportTypes = [
            "questions_compact",
            "questions_detail",
            "variables"
        ];

        exportButton.disabled = !surveySelect.value ||
            !availableExportTypes.includes(exportTypeSelect.value) ||
            (
                exportTypeSelect.value === "questions_detail" &&
                !hasWave
            );
    }

    function updateWaves() {

        const surveyId = surveySelect.value;
        const previousWaveId = waveSelect.value;

        // Nur Gruppen der ausgewählten Befragung übernehmen.
        const availableOptions = allWaveOptions.filter(option => {
            return option.value === "" ||
                   option.dataset.survey === surveyId;
        });

        waveSelect.replaceChildren(...availableOptions);

        waveSelect.disabled = !surveyId;

        // Bisherige Gruppenauswahl beibehalten, sofern zulässig.
        if (availableOptions.some(option => option.value === previousWaveId)) {
            waveSelect.value = previousWaveId;
        } else {
            waveSelect.value = "";
        }

        updateExportTypes();
    }

    surveySelect.addEventListener("change", updateWaves);
    waveSelect.addEventListener("change", updateExportTypes);
    exportTypeSelect.addEventListener("change", updateExportTypes);

    // Berücksichtigt auch die Vorauswahl über URL-Parameter.
    updateWaves();

});
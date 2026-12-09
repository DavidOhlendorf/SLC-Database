"""
Konfiguration der aktuellen Release-Ankündigung.
"""

CURRENT_RELEASE = {
    "version": "v1.4.0",
    "title": "Neue Version der SLC-Datenbank",
    "date": "Dezember 2026",

    "release_url": (
        "https://github.com/DavidOhlendorf/SLC-Database/releases/tag/v1.4.0"
    ),

    "highlights": [
        {
            "title": "Wertelabel bearbeiten",
            "description": (
                "Wertelabel können jetzt direkt in der Web-App erstellt "
                "und bearbeitet werden. Bestehende Wertelabelcontainer "
                "lassen sich durchsuchen, wiederverwenden, duplizieren "
                "und verwalten. Eine eigene Übersicht ist über den "
                "Menüpunkt „Variablen“ erreichbar."
            ),
        },
        {
            "title": "Antwortoptionen und Wertelabel kopieren",
            "description": (
                "Antwortoptionen und Wertelabel können jetzt "
                "über die Zwischenablage kopiert und bei der Bearbeitung "
                "eingefügt werden. Auch die Übernahme aus tabellarischen "
                "Daten, beispielsweise aus Excel, ist möglich."
            ),
        },
        {
            "title": "Navigation über Schlagworte",
            "description": (
                "Schlagworte sind jetzt in den Suchergebnissen und auf "
                "den Detailseiten anklickbar. Die Suche kann nach "
                "mehreren Schlagworten gleichzeitig gefiltert und "
                "mit einer Freitextsuche kombiniert werden."
            ),
        },
        {
            "title": "Core und Episodes",
            "description": (
                "Die Fragebogenteile Core und Episodes werden nun "
                "eigenständig in der Datenbank abgebildet. "
                "Die Befragungsansichten und der Fragebogeneditor "
                "wurden entsprechend angepasst."
            ),
        },
        {
            "title": "Abgleich mit Stata-Datensätzen",
            "description": (
                "Für Administrator*innen steht eine neue Routine zur "
                "Verfügung, mit der sich Variablennamen, Variablenlabels "
                "und Wertelabel zwischen der SLC-Datenbank und "
                "Stata-Datensätzen automatisiert abgleichen lassen."
            ),
        },
    ],
}
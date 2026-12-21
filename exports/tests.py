from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase, SimpleTestCase
from django.urls import reverse

from openpyxl import load_workbook

from bookmarks.models import BookmarkList
from pages.models import WavePage, WavePageWave, WavePageQuestion
from questions.models import Question
from variables.models import Variable, ValLab, QuestionVariableWave
from waves.models import Survey, Wave, WaveQuestion, WaveModule
from waves.choices import QuestionnairePart

from .variable_exports import format_value_labels


class ExportTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        # Benutzer und Berechtigungen
        User = get_user_model()

        cls.editor = User.objects.create_user(
            username="export_editor",
        )

        cls.regular_user = User.objects.create_user(
            username="regular_user",
        )

        permission = Permission.objects.get(
            content_type__app_label="accounts",
            codename="can_edit_slc",
        )

        cls.editor.user_permissions.add(permission)

        # Befragungen und Befragtengruppen
        cls.survey = Survey.objects.create(
            name="Testbefragung",
            year=2026,
        )

        cls.wave_a = Wave.objects.create(
            survey=cls.survey,
            cycle="A",
            instrument="CAWI",
        )

        cls.wave_b = Wave.objects.create(
            survey=cls.survey,
            cycle="B",
            instrument="PAPI",
        )

        cls.other_survey = Survey.objects.create(
            name="Andere Befragung",
            year=2024,
        )

        cls.other_wave = Wave.objects.create(
            survey=cls.other_survey,
            cycle="C",
            instrument="CAWI",
        )

        # Fragen
        cls.shared_question = Question.objects.create(
            questiontext="!!Gemeinsame!! Frage",
            question_type=Question.QuestionType.SINGLE_VERTICAL,
            answer_options=[
                {"uid": "ao1", "value": 0, "label": "Nein"},
                {"uid": "ao2", "value": 1, "label": "Ja"},
            ],
        )

        cls.question_a = Question.objects.create(
            questiontext="=1+1",
        )

        cls.question_b = Question.objects.create(
            questiontext="Nur Gruppe B",
        )

        cls.other_question = Question.objects.create(
            questiontext="Andere Befragung",
        )

        cls.shared_question.waves.add(
            cls.wave_a,
            cls.wave_b,
        )

        cls.question_a.waves.add(cls.wave_a)
        cls.question_b.waves.add(cls.wave_b)
        cls.other_question.waves.add(cls.other_wave)

        # Modul und Seiten
        cls.module_a = WaveModule.objects.create(
            wave=cls.wave_a,
            name="Testmodul",
            questionnaire_part=QuestionnairePart.CORE,
            sort_order=1,
        )

        cls.page_a = WavePage.objects.create(
            pagename="seite_a",
            questionnaire_part=QuestionnairePart.CORE,
        )

        cls.shared_page = WavePage.objects.create(
            pagename="gemeinsame_seite",
            questionnaire_part=QuestionnairePart.CORE,
        )

        WavePageWave.objects.create(
            page=cls.page_a,
            wave=cls.wave_a,
            module=cls.module_a,
            sort_order=1,
        )

        WavePageWave.objects.create(
            page=cls.shared_page,
            wave=cls.wave_a,
            module=cls.module_a,
            sort_order=2,
        )

        WavePageWave.objects.create(
            page=cls.shared_page,
            wave=cls.wave_b,
            sort_order=1,
        )

        # Die gleiche Frage befindet sich je nach Gruppe
        # auf unterschiedlichen Seiten.
        link_a = WavePageQuestion.objects.create(
            wave_page=cls.page_a,
            question=cls.shared_question,
        )
        link_a.waves.add(cls.wave_a)

        link_b = WavePageQuestion.objects.create(
            wave_page=cls.shared_page,
            question=cls.shared_question,
        )
        link_b.waves.add(cls.wave_b)

        # Wertelabels
        cls.vallab = ValLab.objects.create(
            vallabname="ja_nein",
            values=[
                {"value": 1, "text": "Ja", "order": 2},
                {"value": 0, "text": "Nein", "order": 1},
            ],
        )

        # Variablen
        cls.shared_variable = Variable.objects.create(
            varname="v_shared",
            varlab="Gemeinsame Variable",
            vallab=cls.vallab,
        )

        cls.shared_variable.waves.add(
            cls.wave_a,
            cls.wave_b,
        )

        cls.variable_b = Variable.objects.create(
            varname="v_b",
            varlab="Variable aus Gruppe B",
        )
        cls.variable_b.waves.add(cls.wave_b)

        cls.generated_variable = Variable.objects.create(
            varname="v_generated",
            varlab="Generierte Variable",
            gen=True,
        )
        cls.generated_variable.waves.add(cls.wave_a)

        QuestionVariableWave.objects.create(
            question=cls.shared_question,
            variable=cls.shared_variable,
            wave=cls.wave_a,
        )

        QuestionVariableWave.objects.create(
            question=cls.shared_question,
            variable=cls.shared_variable,
            wave=cls.wave_b,
        )

        QuestionVariableWave.objects.create(
            question=cls.shared_question,
            variable=cls.variable_b,
            wave=cls.wave_b,
        )

        # Merklisten
        cls.bookmark = BookmarkList.objects.create(
            user=cls.editor,
            name="Eigene Merkliste",
        )

        cls.bookmark.pages.add(cls.page_a)
        cls.bookmark.questions.add(cls.shared_question)
        cls.bookmark.variables.add(cls.shared_variable)

        cls.empty_bookmark = BookmarkList.objects.create(
            user=cls.editor,
            name="Leere Merkliste",
        )

        cls.foreign_bookmark = BookmarkList.objects.create(
            user=cls.regular_user,
            name="Fremde Merkliste",
        )

        cls.foreign_bookmark.questions.add(cls.question_b)

    def setUp(self):
        self.client.force_login(self.editor)
        self.url = reverse("exports:overview")

    # Hilfsfunktionen für die Excel-Prüfung

    def get_workbook(self, response):

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.streaming)

        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument"
            ".spreadsheetml.sheet",
        )

        content = b"".join(response.streaming_content)

        return load_workbook(BytesIO(content))

    def get_rows(self, worksheet):

        rows = list(
            worksheet.iter_rows(values_only=True)
        )

        headers = rows[0]

        return [
            dict(zip(headers, row))
            for row in rows[1:]
        ]


        # -----------------------------------------------------
    # Berechtigungen
    # -----------------------------------------------------

    def test_editor_can_open_export_center(self):

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

    def test_regular_user_cannot_access_exports(self):

        self.client.force_login(self.regular_user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            self.url,
            {
                "source": "survey",
                "survey": self.survey.pk,
                "export_type": "questions_compact",
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_anonymous_user_is_redirected(self):

        self.client.logout()

        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={self.url}",
            fetch_redirect_response=False,
        )

    def test_only_own_bookmarks_are_available(self):

        response = self.client.get(
            self.url,
            {"source": "bookmark"},
        )

        self.assertContains(response, self.bookmark.name)

        self.assertNotContains(
            response,
            self.foreign_bookmark.name,
        )

    def test_foreign_bookmark_cannot_be_exported(self):

        response = self.client.post(
            self.url,
            {
                "source": "bookmark",
                "bookmark": self.foreign_bookmark.pk,
                "export_type": "all",
            },
        )

        self.assertFalse(response.streaming)

        self.assertIn(
            "bookmark",
            response.context["form"].errors,
        )


        # -----------------------------------------------------
    # Kompakter Fragenexport
    # -----------------------------------------------------

    def test_compact_export_entire_survey(self):

        response = self.client.post(
            self.url,
            {
                "source": "survey",
                "survey": self.survey.pk,
                "export_type": "questions_compact",
            },
        )

        workbook = self.get_workbook(response)
        rows = self.get_rows(workbook["Fragen"])

        questions = {
            row["Fragen-ID"]: row
            for row in rows
        }

        self.assertEqual(len(rows), 3)

        self.assertEqual(
            set(questions),
            {
                self.shared_question.pk,
                self.question_a.pk,
                self.question_b.pk,
            },
        )

        self.assertEqual(
            questions[self.shared_question.pk]["Befragtengruppen"],
            "A (CAWI), B (PAPI)",
        )

        self.assertEqual(
            questions[self.shared_question.pk]["Fragetext"],
            "Gemeinsame Frage",
        )

    def test_compact_export_single_wave(self):

        response = self.client.post(
            self.url,
            {
                "source": "survey",
                "survey": self.survey.pk,
                "wave": self.wave_a.pk,
                "export_type": "questions_compact",
            },
        )

        workbook = self.get_workbook(response)
        rows = self.get_rows(workbook["Fragen"])

        self.assertEqual(
            {row["Fragen-ID"] for row in rows},
            {
                self.shared_question.pk,
                self.question_a.pk,
            },
        )

        self.assertTrue(
            all(
                row["Befragtengruppen"] == "A (CAWI)"
                for row in rows
            )
        )

    def test_exported_text_is_not_excel_formula(self):

        response = self.client.post(
            self.url,
            {
                "source": "survey",
                "survey": self.survey.pk,
                "wave": self.wave_a.pk,
                "export_type": "questions_compact",
            },
        )

        workbook = self.get_workbook(response)

        cells = [
            row[1]
            for row in workbook["Fragen"].iter_rows(min_row=2)
            if row[0].value == self.question_a.pk
        ]

        self.assertEqual(len(cells), 1)
        self.assertEqual(cells[0].value, "=1+1")
        self.assertEqual(cells[0].data_type, "s")

    # -----------------------------------------------------
    # Detaillierter Fragenexport
    # -----------------------------------------------------

    def test_detailed_export_uses_correct_wave_context(self):

        response = self.client.post(
            self.url,
            {
                "source": "survey",
                "survey": self.survey.pk,
                "wave": self.wave_a.pk,
                "export_type": "questions_detail",
            },
        )

        workbook = self.get_workbook(response)
        rows = self.get_rows(workbook["Fragen"])

        self.assertEqual(
            [row["Fragen-ID"] for row in rows],
            [
                self.shared_question.pk,
                self.question_a.pk,
            ],
        )

        question = rows[0]

        self.assertEqual(question["Seitenname"], "seite_a")
        self.assertEqual(question["Modul"], "Testmodul")
        self.assertEqual(question["Fragebogenteil"], "Core")
        self.assertEqual(question["Variablen"], "v_shared")

        self.assertEqual(
            question["Antwortoptionen"],
            "ao1: 0: Nein\nao2: 1: Ja",
        )

        # Frage ohne Seitenzuordnung bleibt erhalten.
        self.assertIsNone(rows[1]["Seitenname"])

    def test_detailed_export_requires_wave(self):

        response = self.client.post(
            self.url,
            {
                "source": "survey",
                "survey": self.survey.pk,
                "export_type": "questions_detail",
            },
        )

        self.assertFalse(response.streaming)

        self.assertIn(
            "wave",
            response.context["form"].errors,
        )

    def test_wave_must_belong_to_selected_survey(self):

        response = self.client.post(
            self.url,
            {
                "source": "survey",
                "survey": self.survey.pk,
                "wave": self.other_wave.pk,
                "export_type": "questions_compact",
            },
        )

        self.assertFalse(response.streaming)

        self.assertIn(
            "wave",
            response.context["form"].errors,
        )


    # -----------------------------------------------------
    # Variablenexport
    # -----------------------------------------------------

    def test_variable_export_entire_survey(self):

        response = self.client.post(
            self.url,
            {
                "source": "survey",
                "survey": self.survey.pk,
                "export_type": "variables",
            },
        )

        workbook = self.get_workbook(response)
        rows = self.get_rows(workbook["Variablen"])

        variables = {
            row["Variablenname"]: row
            for row in rows
        }

        self.assertEqual(len(rows), 3)

        self.assertEqual(
            set(variables),
            {"v_shared", "v_b", "v_generated"},
        )

        self.assertEqual(
            variables["v_shared"]["Befragtengruppen"],
            "A (CAWI), B (PAPI)",
        )

        self.assertEqual(
            variables["v_shared"]["Wertelabelcontainer"],
            "ja_nein",
        )

        self.assertEqual(
            variables["v_shared"]["Wertelabel"],
            "0: Nein\n1: Ja",
        )

    def test_variable_export_single_wave(self):

        response = self.client.post(
            self.url,
            {
                "source": "survey",
                "survey": self.survey.pk,
                "wave": self.wave_a.pk,
                "export_type": "variables",
            },
        )

        workbook = self.get_workbook(response)
        rows = self.get_rows(workbook["Variablen"])

        self.assertEqual(
            {row["Variablenname"] for row in rows},
            {"v_shared", "v_generated"},
        )



    # -----------------------------------------------------
    # Merklistenexport
    # -----------------------------------------------------

    def test_export_mixed_bookmark(self):

        response = self.client.post(
            self.url,
            {
                "source": "bookmark",
                "bookmark": self.bookmark.pk,
                "export_type": "all",
            },
        )

        workbook = self.get_workbook(response)

        self.assertEqual(
            workbook.sheetnames,
            ["Seiten", "Fragen", "Variablen"],
        )

        pages = self.get_rows(workbook["Seiten"])
        questions = self.get_rows(workbook["Fragen"])
        variables = self.get_rows(workbook["Variablen"])

        self.assertEqual(len(pages), 1)
        self.assertEqual(len(questions), 1)
        self.assertEqual(len(variables), 1)

        self.assertEqual(
            pages[0]["Seiten-ID"],
            self.page_a.pk,
        )

        self.assertEqual(
            questions[0]["Fragen-ID"],
            self.shared_question.pk,
        )

        self.assertEqual(
            variables[0]["Variablenname"],
            "v_shared",
        )

        self.assertEqual(
            questions[0]["Verwendung"],
            "Testbefragung – A (CAWI); "
            "Testbefragung – B (PAPI)",
        )

    def test_export_single_bookmark_type(self):

        for export_type, sheet_name in [
            ("pages", "Seiten"),
            ("questions", "Fragen"),
            ("variables", "Variablen"),
        ]:

            with self.subTest(export_type=export_type):

                response = self.client.post(
                    self.url,
                    {
                        "source": "bookmark",
                        "bookmark": self.bookmark.pk,
                        "export_type": export_type,
                    },
                )

                workbook = self.get_workbook(response)

                self.assertEqual(
                    workbook.sheetnames,
                    [sheet_name],
                )

    def test_empty_sheets_are_omitted(self):

        self.bookmark.pages.clear()
        self.bookmark.variables.clear()

        response = self.client.post(
            self.url,
            {
                "source": "bookmark",
                "bookmark": self.bookmark.pk,
                "export_type": "all",
            },
        )

        workbook = self.get_workbook(response)

        self.assertEqual(
            workbook.sheetnames,
            ["Fragen"],
        )

    def test_empty_bookmark_cannot_be_exported(self):

        response = self.client.post(
            self.url,
            {
                "source": "bookmark",
                "bookmark": self.empty_bookmark.pk,
                "export_type": "all",
            },
        )

        self.assertFalse(response.streaming)

        self.assertTrue(
            response.context["form"].non_field_errors()
        )



class ValueLabelExportTests(SimpleTestCase):

    def test_container_with_50_values_is_exported(self):

        vallab = ValLab(
            values=[
                {
                    "value": i,
                    "text": f"Label {i}",
                    "order": i,
                }
                for i in range(50)
            ],
        )

        result = format_value_labels(vallab)

        self.assertEqual(len(result.splitlines()), 50)

    def test_container_with_more_than_50_values_is_omitted(self):

        vallab = ValLab(
            values=[
                {
                    "value": i,
                    "text": f"Label {i}",
                    "order": i,
                }
                for i in range(51)
            ],
        )

        result = format_value_labels(vallab)

        self.assertIn("51 Wertelabel", result)
        self.assertIn("nicht dargestellt", result)
        self.assertNotIn("Label 0", result)
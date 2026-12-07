from django.test import TestCase

# Create your tests here.

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from questions.models import Keyword, Question
from pages.models import (
    WavePage,
    WavePageQuestion,
    WavePageWave,
)
from variables.models import Variable, QuestionVariableWave
from waves.models import Survey, Wave
from waves.choices import QuestionnairePart

from search.services.questions import search_questions
from search.services.pages import search_pages
from search.services.variables import (
    search_variables,
    build_variable_groups,
    attach_variable_keywords,
)


class KeywordNavigationTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        # Nutzer mit reinem Lesezugriff
        cls.user = get_user_model().objects.create_user(
            username="keyword_test_reader"
        )

        # Befragung mit zwei Wellen
        cls.survey = Survey.objects.create(
            name="Testbefragung",
            year=2025,
        )

        cls.wave_a = Wave.objects.create(
            survey=cls.survey,
            cycle="Welle A",
            instrument="CAWI",
        )

        cls.wave_b = Wave.objects.create(
            survey=cls.survey,
            cycle="Welle B",
            instrument="CAWI",
        )

        # Schlagwörter
        cls.keyword = Keyword.objects.create(
            name="Berufsorientierung"
        )

        cls.other_keyword = Keyword.objects.create(
            name="Studienwahl"
        )

        # Zwei unterschiedliche Fragen
        cls.question_a = Question.objects.create(
            questiontext="Wie sicher ist Ihre Berufswahl?"
        )

        cls.question_b = Question.objects.create(
            questiontext="Welches Studium planen Sie?"
        )

        cls.question_a.keywords.add(cls.keyword)
        cls.question_b.keywords.add(cls.other_keyword)

        cls.question_a.waves.add(cls.wave_a)
        cls.question_b.waves.add(cls.wave_b)

        # Dieselbe Seite in beiden Wellen
        cls.page = WavePage.objects.create(
            pagename="ber001",
            questionnaire_part=QuestionnairePart.CORE,
        )

        WavePageWave.objects.create(
            page=cls.page,
            wave=cls.wave_a,
        )

        WavePageWave.objects.create(
            page=cls.page,
            wave=cls.wave_b,
        )

        link_a = WavePageQuestion.objects.create(
            wave_page=cls.page,
            question=cls.question_a,
            sort_order=1,
        )
        link_a.waves.add(cls.wave_a)

        link_b = WavePageQuestion.objects.create(
            wave_page=cls.page,
            question=cls.question_b,
            sort_order=1,
        )
        link_b.waves.add(cls.wave_b)

        # Dieselbe Variable in beiden Wellen
        cls.variable = Variable.objects.create(
            varname="ber001",
            varlab="Berufswahl",
        )

        cls.variable.waves.add(
            cls.wave_a,
            cls.wave_b,
        )

        QuestionVariableWave.objects.create(
            question=cls.question_a,
            variable=cls.variable,
            wave=cls.wave_a,
        )

        QuestionVariableWave.objects.create(
            question=cls.question_b,
            variable=cls.variable,
            wave=cls.wave_b,
        )

    def setUp(self):
        self.client.force_login(self.user)
        self.search_url = reverse("search:search")


    def test_exact_keyword_search(self):
        for service, expected in (
            (search_questions, self.question_a),
            (search_pages, self.page),
            (search_variables, self.variable),
        ):
            with self.subTest(service=service.__name__):
                found, _ = service(
                    q="",
                    keyword_ids=[self.keyword.id],
                )

                self.assertEqual(
                    {obj.id for obj in found},
                    {expected.id},
                )


    def test_keyword_wave_filter(self):
        for service, expected in (
            (search_questions, self.question_a),
            (search_pages, self.page),
            (search_variables, self.variable),
        ):
            with self.subTest(service=service.__name__):
                found, _ = service(
                    q="",
                    keyword_ids=[self.keyword.id],
                    wave_ids=[self.wave_a.id],
                )

                self.assertEqual(
                    {obj.id for obj in found},
                    {expected.id},
                )

                found, _ = service(
                    q="",
                    keyword_ids=[self.keyword.id],
                    wave_ids=[self.wave_b.id],
                )

                self.assertEqual(found, [])


    def test_multiple_keywords(self):
        keyword_ids = [
            self.keyword.id,
            self.other_keyword.id,
        ]

        # Schlagwörter sind unterschiedlichen Fragen zugeordnet.
        for service in (
            search_questions,
            search_pages,
            search_variables,
        ):
            with self.subTest(service=service.__name__):
                found, _ = service(
                    q="",
                    keyword_ids=keyword_ids,
                )
                self.assertEqual(found, [])

        # Beide Schlagwörter sind derselben Frage zugeordnet.
        self.question_a.keywords.add(self.other_keyword)

        for service, expected in (
            (search_questions, self.question_a),
            (search_pages, self.page),
            (search_variables, self.variable),
        ):
            with self.subTest(service=service.__name__):
                found, _ = service(
                    q="",
                    keyword_ids=keyword_ids,
                )

                self.assertEqual(
                    {obj.id for obj in found},
                    {expected.id},
                )


    def test_keyword_with_free_text(self):
        found, _ = search_questions(
            q="Berufswahl",
            keyword_ids=[self.keyword.id],
        )

        self.assertEqual(
            {obj.id for obj in found},
            {self.question_a.id},
        )

        found, _ = search_questions(
            q="Studium",
            keyword_ids=[self.keyword.id],
        )

        self.assertEqual(found, [])


    def test_global_keyword_search(self):
        response = self.client.get(
            self.search_url,
            {"keywords": self.keyword.id},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["questions_count"], 1)
        self.assertEqual(response.context["pages_count"], 1)
        self.assertEqual(response.context["variables_count"], 1)


    def test_variable_keyword_facets(self):
        response = self.client.get(
            self.search_url,
            {
                "keywords": self.keyword.id,
                "type": "variables",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["variables_count"], 1)

        self.assertEqual(
            response.context["facet_counts"],
            {self.wave_a.id: 1},
        )


    def test_invalid_keyword_ids(self):
        for invalid_id in ("invalid", -1, 999999):
            with self.subTest(keyword_id=invalid_id):
                response = self.client.get(
                    self.search_url,
                    {"keywords": invalid_id},
                )

                self.assertEqual(response.status_code, 400)


    def test_variable_keyword_display(self):
        groups = build_variable_groups(
            matched_variables=[self.variable],
            score_map={self.variable.id: 1.0},
        )

        with self.assertNumQueries(1):
            attach_variable_keywords(groups)

        variable = groups[0]["primary_variable"]

        self.assertEqual(
            {
                keyword["id"]
                for keyword in variable.search_keywords
            },
            {
                self.keyword.id,
                self.other_keyword.id,
            },
        )

        attach_variable_keywords(
            groups,
            wave_ids=[self.wave_a.id],
        )

        self.assertEqual(
            {
                keyword["id"]
                for keyword in variable.search_keywords
            },
            {self.keyword.id},
        )
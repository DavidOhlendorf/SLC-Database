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
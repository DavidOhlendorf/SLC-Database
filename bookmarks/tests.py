from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db import IntegrityError, transaction
from django.test import TestCase, Client
from django.urls import reverse

from pages.models import WavePage
from questions.models import Question, QuestionVersionGroup
from variables.models import Variable
from waves.choices import QuestionnairePart
from waves.models import Wave

from .models import BookmarkList


from bookmarks.models import BookmarkList
from bookmarks.services import attach_bookmark_flags


class BookmarkListModelTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.user = User.objects.create_user(
            username="bookmark_user",
        )

        cls.other_user = User.objects.create_user(
            username="other_user",
        )

        cls.bookmark_list = BookmarkList.objects.create(
            user=cls.user,
            name="Meine Merkliste",
        )

        cls.page = WavePage.objects.create(
            pagename="test_page",
            questionnaire_part=QuestionnairePart.CORE,
        )

        cls.question = Question.objects.create(
            questiontext="Dies ist eine Testfrage.",
        )

        cls.variable = Variable.objects.create(
            varname="test_variable",
        )

    def test_create_empty_list(self):
        self.assertEqual(self.bookmark_list.user, self.user)
        self.assertEqual(self.bookmark_list.pages.count(), 0)
        self.assertEqual(self.bookmark_list.questions.count(), 0)
        self.assertEqual(self.bookmark_list.variables.count(), 0)

    def test_add_mixed_elements(self):
        self.bookmark_list.pages.add(self.page)
        self.bookmark_list.questions.add(self.question)
        self.bookmark_list.variables.add(self.variable)

        self.assertEqual(self.bookmark_list.pages.count(), 1)
        self.assertEqual(self.bookmark_list.questions.count(), 1)
        self.assertEqual(self.bookmark_list.variables.count(), 1)

    def test_duplicate_elements_are_prevented(self):
        self.bookmark_list.questions.add(self.question)
        self.bookmark_list.questions.add(self.question)

        self.assertEqual(
            self.bookmark_list.questions.count(),
            1,
        )

    def test_remove_element_preserves_object(self):
        self.bookmark_list.questions.add(self.question)
        self.bookmark_list.questions.remove(self.question)

        self.assertFalse(
            self.bookmark_list.questions.exists()
        )

        self.assertTrue(
            Question.objects.filter(pk=self.question.pk).exists()
        )

    def test_delete_list_preserves_objects(self):
        self.bookmark_list.pages.add(self.page)
        self.bookmark_list.questions.add(self.question)
        self.bookmark_list.variables.add(self.variable)

        self.bookmark_list.delete()

        self.assertTrue(
            WavePage.objects.filter(pk=self.page.pk).exists()
        )
        self.assertTrue(
            Question.objects.filter(pk=self.question.pk).exists()
        )
        self.assertTrue(
            Variable.objects.filter(pk=self.variable.pk).exists()
        )

    def test_delete_object_removes_membership(self):
        self.bookmark_list.questions.add(self.question)
        self.question.delete()

        self.assertFalse(
            self.bookmark_list.questions.exists()
        )

        self.assertTrue(
            BookmarkList.objects.filter(
                pk=self.bookmark_list.pk
            ).exists()
        )

    def test_delete_user_removes_lists(self):
        self.user.delete()

        self.assertFalse(
            BookmarkList.objects.filter(
                pk=self.bookmark_list.pk
            ).exists()
        )

    def test_same_name_for_different_users(self):
        other_list = BookmarkList.objects.create(
            user=self.other_user,
            name=self.bookmark_list.name,
        )

        self.assertNotEqual(
            self.bookmark_list.pk,
            other_list.pk,
        )

    def test_duplicate_list_name_for_same_user(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BookmarkList.objects.create(
                    user=self.user,
                    name=self.bookmark_list.name,
                )


class BookmarkListViewTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.user = User.objects.create_user(
            username="bookmark_user",
        )

        cls.other_user = User.objects.create_user(
            username="other_user",
        )

        cls.own_list = BookmarkList.objects.create(
            user=cls.user,
            name="Eigene Merkliste",
        )

        cls.foreign_list = BookmarkList.objects.create(
            user=cls.other_user,
            name="Fremde Merkliste",
        )

    def setUp(self):
        self.client.force_login(self.user)

    def test_overview_shows_only_own_lists(self):
        response = self.client.get(
            reverse("bookmarks:overview")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.own_list.name)
        self.assertNotContains(response, self.foreign_list.name)

    def test_own_list_detail(self):
        response = self.client.get(
            reverse(
                "bookmarks:detail",
                args=[self.own_list.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_foreign_list_detail_is_forbidden(self):
        response = self.client.get(
            reverse(
                "bookmarks:detail",
                args=[self.foreign_list.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_create_list(self):
        response = self.client.post(
            reverse("bookmarks:create"),
            {
                "name": "Neue Liste",
                "description": "Testbeschreibung",
            },
        )

        created = BookmarkList.objects.get(
            user=self.user,
            name="Neue Liste",
        )

        self.assertRedirects(
            response,
            reverse(
                "bookmarks:detail",
                args=[created.pk],
            ),
        )

        self.assertEqual(
            created.description,
            "Testbeschreibung",
        )

    def test_cannot_create_duplicate_name(self):
        response = self.client.post(
            reverse("bookmarks:create"),
            {
                "name": self.own_list.name,
                "description": "",
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            "Du hast bereits eine Merkliste mit diesem Namen.",
        )

        self.assertEqual(
            BookmarkList.objects.filter(
                user=self.user,
                name=self.own_list.name,
            ).count(),
            1,
        )

    def test_edit_own_list(self):
        response = self.client.post(
            reverse(
                "bookmarks:edit",
                args=[self.own_list.pk],
            ),
            {
                "name": "Neuer Name",
                "description": "Neue Beschreibung",
            },
        )

        self.own_list.refresh_from_db()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.own_list.name, "Neuer Name")
        self.assertEqual(
            self.own_list.description,
            "Neue Beschreibung",
        )

    def test_cannot_open_foreign_list_edit(self):
        response = self.client.get(
            reverse(
                "bookmarks:edit",
                args=[self.foreign_list.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_cannot_edit_foreign_list(self):
        response = self.client.post(
            reverse(
                "bookmarks:edit",
                args=[self.foreign_list.pk],
            ),
            {
                "name": "Manipulierter Name",
                "description": "",
            },
        )

        self.assertEqual(response.status_code, 404)

        self.foreign_list.refresh_from_db()

        self.assertEqual(
            self.foreign_list.name,
            "Fremde Merkliste",
        )

    def test_delete_own_list(self):
        response = self.client.post(
            reverse(
                "bookmarks:delete",
                args=[self.own_list.pk],
            )
        )

        self.assertRedirects(
            response,
            reverse("bookmarks:overview"),
        )

        self.assertFalse(
            BookmarkList.objects.filter(
                pk=self.own_list.pk
            ).exists()
        )

    def test_cannot_delete_foreign_list(self):
        response = self.client.post(
            reverse(
                "bookmarks:delete",
                args=[self.foreign_list.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

        self.assertTrue(
            BookmarkList.objects.filter(
                pk=self.foreign_list.pk
            ).exists()
        )

    def test_delete_requires_post(self):
        response = self.client.get(
            reverse(
                "bookmarks:delete",
                args=[self.own_list.pk],
            )
        )

        self.assertEqual(response.status_code, 405)

        self.assertTrue(
            BookmarkList.objects.filter(
                pk=self.own_list.pk
            ).exists()
        )

    def test_anonymous_user_requires_login(self):
        self.client.logout()

        response = self.client.get(
            reverse("bookmarks:overview")
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            response.url.startswith(reverse("login"))
        )


class BookmarkMembershipTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.user = User.objects.create_user(
            username="bookmark_user",
        )

        cls.other_user = User.objects.create_user(
            username="other_user",
        )

        cls.own_list = BookmarkList.objects.create(
            user=cls.user,
            name="Eigene Liste",
        )

        cls.foreign_list = BookmarkList.objects.create(
            user=cls.other_user,
            name="Fremde Liste",
        )

        cls.page = WavePage.objects.create(
            pagename="test_page",
            questionnaire_part=QuestionnairePart.CORE,
        )

        cls.question = Question.objects.create(
            questiontext="Testfrage",
        )

        cls.variable = Variable.objects.create(
            varname="test_variable",
        )

        # Bewusst eine gesperrte Befragung verwenden
        cls.wave = Wave.objects.create(
            surveyyear="2028",
            cycle="Testgruppe",
            instrument=Wave.Instrument.CAWI,
            is_locked=True,
        )

        cls.page.waves.add(cls.wave)
        cls.question.waves.add(cls.wave)
        cls.variable.waves.add(cls.wave)


    def setUp(self):
        self.client.force_login(self.user)


    def targets(self):
        return [
            ("page", self.page, "pages"),
            ("question", self.question, "questions"),
            ("variable", self.variable, "variables"),
        ]


    def membership_url(self, kind, target):
        return reverse(
            "bookmarks:membership",
            args=[kind, target.pk],
        )


    # GET liefert ausschließlich eigene Listen
    def test_get_only_own_lists(self):

        self.own_list.questions.add(self.question)
        self.foreign_list.questions.add(self.question)

        response = self.client.get(
            self.membership_url("question", self.question)
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json(),
            {
                "saved": True,
                "lists": [
                    {
                        "id": self.own_list.pk,
                        "name": self.own_list.name,
                        "selected": True,
                    }
                ],
            },
        )


    # Alle drei Objekttypen hinzufügen und entfernen
    def test_add_and_remove_all_types(self):

        for kind, target, relation in self.targets():

            with self.subTest(kind=kind):

                url = self.membership_url(kind, target)
                manager = getattr(self.own_list, relation)

                # Zweimal hinzufügen:
                # Es darf keine doppelte Zuordnung entstehen.
                for _ in range(2):

                    response = self.client.post(
                        url,
                        {
                            "action": "add",
                            "list_id": self.own_list.pk,
                        },
                    )

                    self.assertEqual(response.status_code, 200)
                    self.assertTrue(response.json()["saved"])

                self.assertEqual(manager.count(), 1)

                response = self.client.post(
                    url,
                    {
                        "action": "remove",
                        "list_id": self.own_list.pk,
                    },
                )

                self.assertEqual(response.status_code, 200)
                self.assertFalse(response.json()["saved"])
                self.assertFalse(manager.exists())


    # Ein Element kann in mehreren Listen gespeichert sein
    def test_element_in_multiple_lists(self):

        second_list = BookmarkList.objects.create(
            user=self.user,
            name="Zweite Liste",
        )

        second_list.questions.add(self.question)
        self.own_list.questions.add(self.question)

        response = self.client.post(
            self.membership_url("question", self.question),
            {
                "action": "remove",
                "list_id": self.own_list.pk,
            },
        )

        self.assertEqual(response.status_code, 200)

        # Das Lesezeichen muss ausgefüllt bleiben.
        self.assertTrue(response.json()["saved"])
        self.assertFalse(self.own_list.questions.exists())
        self.assertTrue(second_list.questions.exists())


    # Fremde Listen dürfen nicht verändert werden
    def test_cannot_modify_foreign_lists(self):

        for kind, target, relation in self.targets():

            with self.subTest(kind=kind):

                url = self.membership_url(kind, target)
                manager = getattr(self.foreign_list, relation)

                response = self.client.post(
                    url,
                    {
                        "action": "add",
                        "list_id": self.foreign_list.pk,
                    },
                )

                self.assertEqual(response.status_code, 404)
                self.assertFalse(manager.exists())

                manager.add(target)

                response = self.client.post(
                    url,
                    {
                        "action": "remove",
                        "list_id": self.foreign_list.pk,
                    },
                )

                self.assertEqual(response.status_code, 404)
                self.assertTrue(manager.exists())


    # Neue Liste erstellen und Element direkt hinzufügen
    def test_create_list_with_element(self):

        for kind, target, relation in self.targets():

            with self.subTest(kind=kind):

                name = f"Neue Liste {kind}"

                response = self.client.post(
                    self.membership_url(kind, target),
                    {
                        "action": "create",
                        "name": name,
                    },
                )

                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json()["saved"])

                created = BookmarkList.objects.get(
                    user=self.user,
                    name=name,
                )

                self.assertTrue(
                    getattr(created, relation)
                    .filter(pk=target.pk)
                    .exists()
                )


    # Ungültige Listennamen abweisen
    def test_create_invalid_list_name(self):

        for name in ["", "   ", self.own_list.name]:

            with self.subTest(name=name):

                response = self.client.post(
                    self.membership_url(
                        "question",
                        self.question,
                    ),
                    {
                        "action": "create",
                        "name": name,
                    },
                )

                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.json())

        self.assertEqual(
            BookmarkList.objects.filter(
                user=self.user
            ).count(),
            1,
        )


    # Ungültige Aktionen und Listen-IDs
    def test_invalid_requests(self):

        url = self.membership_url("question", self.question)

        for data in [
            {"action": "invalid"},
            {"action": "add"},
            {"action": "add", "list_id": "abc"},
            {"action": "add", "list_id": "-1"},
        ]:

            with self.subTest(data=data):

                response = self.client.post(url, data)

                self.assertEqual(response.status_code, 400)


    # Ungültige Objekttypen und Objekt-IDs
    def test_invalid_targets(self):

        for kind, object_id in [
            ("invalid", self.question.pk),
            ("question", 0),
        ]:

            with self.subTest(kind=kind, object_id=object_id):

                response = self.client.get(
                    reverse(
                        "bookmarks:membership",
                        args=[kind, object_id],
                    )
                )

                self.assertEqual(response.status_code, 404)


    # Anmeldung erforderlich
    def test_anonymous_user_requires_login(self):

        self.client.logout()

        url = self.membership_url("question", self.question)

        self.assertEqual(
            self.client.get(url).status_code,
            302,
        )

        self.assertEqual(
            self.client.post(
                url,
                {
                    "action": "add",
                    "list_id": self.own_list.pk,
                },
            ).status_code,
            302,
        )


    # Schreibzugriffe erfordern einen gültigen CSRF-Token
    def test_post_requires_csrf_token(self):

        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)

        response = client.post(
            self.membership_url("question", self.question),
            {
                "action": "add",
                "list_id": self.own_list.pk,
            },
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.own_list.questions.exists())


class BookmarkSearchTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.user = User.objects.create_user(
            username="bookmark_search_user"
        )
        cls.other_user = User.objects.create_user(
            username="bookmark_search_other"
        )

        cls.own_list = BookmarkList.objects.create(
            user=cls.user,
            name="Eigene Liste",
        )
        cls.foreign_list = BookmarkList.objects.create(
            user=cls.other_user,
            name="Fremde Liste",
        )
        cls.second_list = BookmarkList.objects.create(
            user=cls.user,
            name="Zweite Liste",
        )

        # Zwei Seiten
        cls.page_a = WavePage.objects.create(
            pagename="studienabsicht_a123",
            questionnaire_part="core",
        )
        cls.page_b = WavePage.objects.create(
            pagename="studienabsicht_a124",
            questionnaire_part="core",
        )

        # Zwei Versionen einer Frage
        version_group = QuestionVersionGroup.objects.create(
            name="Studienabsicht",
        )

        cls.question_a = Question.objects.create(
            questiontext="Studienabsicht nach dem Schulabschluss",
            version_group=version_group,
            version_number=0,
        )
        cls.question_b = Question.objects.create(
            questiontext="Studienabsicht nach dem Abitur",
            version_group=version_group,
            version_number=1,
        )

        # Zwei Varianten einer Variable
        cls.variable_a = Variable.objects.create(
            varname="dem123",
            varlab="Studienabsicht",
        )
        cls.variable_b = Variable.objects.create(
            varname="dem123_v1",
            varlab="Studienabsicht versioniert",
            ver=True,
        )

        # Eigene Liste
        cls.own_list.pages.add(cls.page_a)
        cls.own_list.questions.add(cls.question_b)
        cls.own_list.variables.add(cls.variable_a)

        # Fremde Liste
        cls.foreign_list.pages.add(cls.page_b)
        cls.foreign_list.questions.add(cls.question_a)
        cls.foreign_list.variables.add(cls.variable_b)

        # Dasselbe Objekt in mehreren eigenen Listen
        cls.second_list.pages.add(cls.page_a)

    def attach_flags(self, user):
        attach_bookmark_flags(
            user,
            pages=[self.page_a, self.page_b],
            question_groups=[
                {
                    "questions": [
                        self.question_a,
                        self.question_b,
                    ],
                },
            ],
            variable_groups=[
                {
                    "variables": [
                        self.variable_a,
                        self.variable_b,
                    ],
                },
            ],
        )

    def get_flags(self):
        return [
            self.page_a.is_bookmarked,
            self.page_b.is_bookmarked,
            self.question_a.is_bookmarked,
            self.question_b.is_bookmarked,
            self.variable_a.is_bookmarked,
            self.variable_b.is_bookmarked,
        ]

    def test_bookmark_flags_are_user_specific_and_batched(self):
        with self.assertNumQueries(3):
            self.attach_flags(self.user)

        self.assertEqual(
            self.get_flags(),
            [True, False, False, True, True, False],
        )

        with self.assertNumQueries(3):
            self.attach_flags(self.other_user)

        self.assertEqual(
            self.get_flags(),
            [False, True, True, False, False, True],
        )

    def test_empty_results_do_not_query_database(self):
        with self.assertNumQueries(0):
            attach_bookmark_flags(self.user)

    def test_anonymous_user_has_no_bookmark_flags(self):
        with self.assertNumQueries(0):
            self.attach_flags(AnonymousUser())

        self.assertEqual(
            self.get_flags(),
            [False, False, False, False, False, False],
        )

    def assert_bookmark_results(self, response, kind, objects):
        expected = {
            "page": {
                self.page_a.pk: True,
                self.page_b.pk: False,
            },
            "question": {
                self.question_a.pk: False,
                self.question_b.pk: True,
            },
            "variable": {
                self.variable_a.pk: True,
                self.variable_b.pk: False,
            },
        }[kind]

        actual = {
            obj.pk: obj.is_bookmarked
            for obj in objects
        }

        self.assertEqual(actual, expected)

        for object_id in expected:
            url = reverse(
                "bookmarks:membership",
                args=[kind, object_id],
            )

            self.assertContains(
                response,
                f'data-bookmark-url="{url}"',
                count=1,
            )

    def test_catalog_views_show_bookmark_status(self):
        self.client.force_login(self.user)

        for view_name, kind, context_key in (
            ("pages:page_list", "page", "pages"),
            ("questions:question_list", "question", "questions"),
            ("variables:variable_list", "variable", "variables"),
        ):
            with self.subTest(view=view_name):
                response = self.client.get(reverse(view_name))

                self.assertEqual(response.status_code, 200)

                objects = response.context[context_key]

                if kind != "page":
                    objects = [
                        obj
                        for group in objects
                        for obj in group[context_key]
                    ]

                self.assert_bookmark_results(
                    response,
                    kind,
                    objects,
                )

                self.assertContains(
                    response,
                    'id="bookmarkModal"',
                    count=1,
                )

    def test_global_search_shows_bookmark_status(self):
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("search:search"),
            {
                "q": "Studienabsicht",
                "type": "all",
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assert_bookmark_results(
            response,
            "page",
            response.context["pages"],
        )

        self.assert_bookmark_results(
            response,
            "question",
            [
                question
                for group in response.context["questions"]
                for question in group["questions"]
            ],
        )

        self.assert_bookmark_results(
            response,
            "variable",
            [
                variable
                for group in response.context["variables"]
                for variable in group["variables"]
            ],
        )

        self.assertContains(
            response,
            'id="bookmarkModal"',
            count=1,
        )
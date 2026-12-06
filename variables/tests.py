from django.test import TestCase

# Create your tests here.
import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from waves.models import Wave

from .models import ValLab, Variable


class ValLabWriteTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        User = get_user_model()

        cls.editor = User.objects.create_user(
            username="test_editor"
        )

        permission = Permission.objects.get(
            content_type__app_label="accounts",
            codename="can_edit_slc",
        )

        cls.editor.user_permissions.add(permission)

        cls.reader = User.objects.create_user(
            username="test_reader"
        )

        cls.values = [
            {"value": 1, "order": 1, "text": "Ja"},
            {"value": 0, "order": 2, "text": "Nein"},
        ]

        cls.container = ValLab.objects.create(
            vallabname="test_container",
            values=cls.values,
        )


    def setUp(self):

        self.client.force_login(self.editor)

        self.create_url = reverse(
            "variables:vallab_create"
        )

        self.edit_url = reverse(
            "variables:vallab_edit",
            args=[self.container.pk],
        )

        self.delete_url = reverse(
            "variables:vallab_delete",
            args=[self.container.pk],
        )


    # ========================================
    # Hilfsfunktionen
    # ========================================

    def save_payload(self, name="neuer_container"):

        return {
            "vallabname": name,
            "values": json.dumps(self.values),
            "updated_at":
                self.container.updated_at.isoformat(),
        }


    def delete_payload(self):

        return {
            "updated_at":
                self.container.updated_at.isoformat(),

            "usage_count":
                self.container.variables.count(),
        }


    def create_variable(self, locked=False):

        variable = Variable.objects.create(
            varname="test_variable",
            vallab=self.container,
        )

        if locked:

            wave = Wave.objects.create(
                surveyyear="2026",
                cycle="Test",
                instrument="CAWI",
                is_locked=True,
            )

            variable.waves.add(wave)

        return variable


    def assert_container_exists(self):

        self.assertTrue(
            ValLab.objects.filter(
                pk=self.container.pk
            ).exists()
        )


    # ========================================
    # 1. Erstellen und Bearbeiten
    # ========================================

    def test_create_container(self):

        response = self.client.post(
            self.create_url,
            self.save_payload(),
        )

        self.assertEqual(response.status_code, 201)

        container = ValLab.objects.get(
            vallabname="neuer_container"
        )

        self.assertEqual(container.values, self.values)
        self.assertEqual(container.variables.count(), 0)


    def test_update_container(self):

        variable = self.create_variable()

        response = self.client.post(
            self.edit_url,
            self.save_payload("geaendert"),
        )

        self.assertEqual(response.status_code, 200)

        self.container.refresh_from_db()
        variable.refresh_from_db()

        self.assertEqual(
            self.container.vallabname,
            "geaendert",
        )

        self.assertEqual(
            variable.vallab_id,
            self.container.pk,
        )


    def test_duplicate_name(self):

        response = self.client.post(
            self.create_url,
            self.save_payload("test_container"),
        )

        self.assertEqual(response.status_code, 400)

        self.assertIn(
            "vallabname",
            response.json()["errors"],
        )


    def test_empty_container(self):

        data = self.save_payload("leerer_container")
        data["values"] = "[]"

        response = self.client.post(
            self.create_url,
            data,
        )

        self.assertEqual(response.status_code, 201)

        container = ValLab.objects.get(
            vallabname="leerer_container"
        )

        self.assertEqual(container.values, [])


    def test_duplicate_values(self):

        data = self.save_payload()

        data["values"] = json.dumps([
            {"value": 1, "order": 1, "text": "Ja"},
            {"value": 1, "order": 2, "text": "Nein"},
        ])

        response = self.client.post(
            self.create_url,
            data,
        )

        self.assertEqual(response.status_code, 400)

        self.assertIn(
            "values",
            response.json()["errors"],
        )


    def test_invalid_values_structure(self):

        data = self.save_payload()
        data["values"] = json.dumps({"value": 1})

        response = self.client.post(
            self.create_url,
            data,
        )

        self.assertEqual(response.status_code, 400)

    def test_boolean_values_rejected(self):

        for field in ("value", "order"):

            for invalid_value in (True, False):

                with self.subTest(
                    field=field,
                    value=invalid_value,
                ):

                    entry = {
                        "value": 1,
                        "order": 1,
                        "text": "Ja",
                    }

                    entry[field] = invalid_value

                    data = self.save_payload()
                    data["values"] = json.dumps([entry])

                    response = self.client.post(
                        self.create_url,
                        data,
                    )

                    self.assertEqual(response.status_code, 400)

                    self.assertIn(
                        "values",
                        response.json()["errors"],
                    )


    def test_unsafe_integers_rejected(self):

        for field in ("value", "order"):

            for invalid_value in (2**53, -(2**53)):

                with self.subTest(
                    field=field,
                    value=invalid_value,
                ):

                    entry = {
                        "value": 1,
                        "order": 1,
                        "text": "Ja",
                    }

                    entry[field] = invalid_value

                    data = self.save_payload()
                    data["values"] = json.dumps([entry])

                    response = self.client.post(
                        self.create_url,
                        data,
                    )

                    self.assertEqual(response.status_code, 400)

                    self.assertIn(
                        "values",
                        response.json()["errors"],
                    )


    def test_null_character_rejected(self):

        data = self.save_payload()

        data["values"] = json.dumps([
            {
                "value": 1,
                "order": 1,
                "text": "Ungültiges\x00Label",
            }
        ])

        response = self.client.post(
            self.create_url,
            data,
        )

        self.assertEqual(response.status_code, 400)

        self.assertIn(
            "values",
            response.json()["errors"],
        )


    def test_negative_and_zero_values_allowed(self):

        values = [
            {"value": -99, "order": 1, "text": "Keine Angabe"},
            {"value": 0, "order": 2, "text": "Nein"},
            {"value": 1, "order": 3, "text": "Ja"},
        ]

        data = self.save_payload()
        data["values"] = json.dumps(values)

        response = self.client.post(
            self.create_url,
            data,
        )

        self.assertEqual(response.status_code, 201)

        container = ValLab.objects.get(
            vallabname=data["vallabname"]
        )

        self.assertEqual(container.values, values)


    # ========================================
    # 2. Sperren und Bearbeitungskonflikte
    # ========================================

    def test_locked_container(self):

        self.create_variable(locked=True)

        response = self.client.post(
            self.edit_url,
            self.save_payload("unerlaubte_aenderung"),
        )

        self.assertEqual(response.status_code, 400)

        self.container.refresh_from_db()

        self.assertEqual(
            self.container.vallabname,
            "test_container",
        )


    def test_duplicate_locked_container(self):

        self.create_variable(locked=True)

        response = self.client.post(
            self.create_url,
            self.save_payload("test_container_kopie"),
        )

        self.assertEqual(response.status_code, 201)

        duplicate = ValLab.objects.get(
            vallabname="test_container_kopie"
        )

        self.assertEqual(duplicate.values, self.values)
        self.assertFalse(duplicate.is_locked)
        self.assertTrue(self.container.is_locked)


    def test_outdated_timestamp(self):

        data = self.save_payload("veralteter_entwurf")

        self.container.vallabname = "zwischenzeitlich"
        self.container.save()

        response = self.client.post(
            self.edit_url,
            data,
        )

        self.assertEqual(response.status_code, 400)

        self.container.refresh_from_db()

        self.assertEqual(
            self.container.vallabname,
            "zwischenzeitlich",
        )


    def test_missing_timestamp(self):

        data = self.save_payload()
        data.pop("updated_at")

        response = self.client.post(
            self.edit_url,
            data,
        )

        self.assertEqual(response.status_code, 400)


    # ========================================
    # 3. Löschen
    # ========================================

    def test_delete_unused_container(self):

        response = self.client.post(
            self.delete_url,
            self.delete_payload(),
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            ValLab.objects.filter(
                pk=self.container.pk
            ).exists()
        )


    def test_delete_used_container(self):

        variable = self.create_variable()

        response = self.client.post(
            self.delete_url,
            self.delete_payload(),
        )

        self.assertEqual(response.status_code, 200)

        variable.refresh_from_db()

        self.assertIsNone(variable.vallab_id)

        self.assertFalse(
            ValLab.objects.filter(
                pk=self.container.pk
            ).exists()
        )


    def test_delete_locked_container(self):

        variable = self.create_variable(locked=True)

        response = self.client.post(
            self.delete_url,
            self.delete_payload(),
        )

        self.assertEqual(response.status_code, 400)

        self.assert_container_exists()

        variable.refresh_from_db()

        self.assertEqual(
            variable.vallab_id,
            self.container.pk,
        )


    def test_delete_outdated_timestamp(self):

        data = self.delete_payload()

        self.container.vallabname = "zwischenzeitlich"
        self.container.save()

        response = self.client.post(
            self.delete_url,
            data,
        )

        self.assertEqual(response.status_code, 400)

        self.assert_container_exists()


    def test_delete_changed_usage(self):

        data = self.delete_payload()

        self.create_variable()

        response = self.client.post(
            self.delete_url,
            data,
        )

        self.assertEqual(response.status_code, 400)

        self.assert_container_exists()


    # ========================================
    # 4. Berechtigungen und HTTP-Methoden
    # ========================================

    def test_reader_cannot_write(self):

        self.client.force_login(self.reader)

        requests = [
            (self.create_url, self.save_payload()),
            (self.edit_url, self.save_payload()),
            (self.delete_url, self.delete_payload()),
        ]

        for url, data in requests:

            with self.subTest(url=url):

                response = self.client.post(url, data)

                self.assertEqual(
                    response.status_code,
                    403,
                )

        self.assert_container_exists()


    def test_get_not_allowed(self):

        urls = [
            self.create_url,
            self.edit_url,
            self.delete_url,
        ]

        for url in urls:

            with self.subTest(url=url):

                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    405,
                )

        self.assert_container_exists()


    # ========================================
    # 5. Regressionstest für Containerwechsel
    # ========================================

    def test_restore_container_selection(self):

        variable = self.create_variable()

        target = ValLab.objects.create(
            vallabname="zielcontainer",
            values=self.values,
        )

        url = reverse(
            "variables:variable_edit",
            args=[variable.pk],
        )

        response = self.client.post(url, {
            "varname": "x",
            "varlab": "Testvariable",

            "vallab_action": "select",
            "vallab_source_id": self.container.pk,
            "vallab_source_updated_at":
                self.container.updated_at.isoformat(),

            "vallab_target_id": target.pk,
        })

        # Formular enthält einen Validierungsfehler
        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "varname",
            response.context["form"].errors,
        )

        # Zielcontainer bleibt für die Wiederherstellung
        # im Template verfügbar
        self.assertEqual(
            response.context["vallab_target_preview"]["id"],
            target.pk,
        )

        self.assertContains(
            response,
            'id="vallab-target-preview"',
        )

        # Bis zur erfolgreichen Speicherung bleibt
        # die ursprüngliche Zuordnung erhalten
        variable.refresh_from_db()

        self.assertEqual(
            variable.vallab_id,
            self.container.pk,
        )
from django.conf import settings
from django.db import models


class BookmarkList(models.Model):
    """
    Persönliche Merkliste eines Benutzers.

    Enthält Referenzen auf Seiten, Fragen und Variablen,
    unabhängig von ihrem jeweiligen Befragungskontext.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bookmark_lists",
    )

    name = models.CharField(
        max_length=200,
        verbose_name="Name",
    )

    description = models.TextField(
        blank=True,
        default="",
        verbose_name="Beschreibung",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Erstellt am",
    )

    pages = models.ManyToManyField(
        "pages.WavePage",
        related_name="bookmark_lists",
        blank=True,
        verbose_name="Seiten",
    )

    questions = models.ManyToManyField(
        "questions.Question",
        related_name="bookmark_lists",
        blank=True,
        verbose_name="Fragen",
    )

    variables = models.ManyToManyField(
        "variables.Variable",
        related_name="bookmark_lists",
        blank=True,
        verbose_name="Variablen",
    )

    class Meta:
        ordering = ["name", "id"]

        verbose_name = "Merkliste"
        verbose_name_plural = "Merklisten"

        constraints = [
            models.UniqueConstraint(
                fields=["user", "name"],
                name="uq_bookmarklist_user_name",
            ),
        ]

    def __str__(self):
        return self.name
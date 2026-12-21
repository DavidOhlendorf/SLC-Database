from pages.models import WavePage
from questions.models import Question
from variables.models import Variable


def attach_bookmark_flags(
    user,
    *,
    pages=(),
    question_groups=(),
    variable_groups=(),
):
    questions = [
        question
        for group in question_groups
        for question in group["questions"]
    ]

    variables = [
        variable
        for group in variable_groups
        for variable in group["variables"]
    ]

    for model, objects in (
        (WavePage, pages),
        (Question, questions),
        (Variable, variables),
    ):
        objects = list(objects)

        if not objects:
            continue

        bookmarked_ids = set()

        if user.is_authenticated:
            bookmarked_ids = set(
                model.objects.filter(
                    pk__in=[obj.pk for obj in objects],
                    bookmark_lists__user=user,
                )
                .values_list("pk", flat=True)
                .distinct()
            )

        for obj in objects:
            obj.is_bookmarked = obj.pk in bookmarked_ids
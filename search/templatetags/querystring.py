from django import template
from django.http import QueryDict
from django.urls import reverse

register = template.Library()

@register.simple_tag(takes_context=True)
def url_with(context, **updates):
    """
    Baut einen Querystring aus request.GET und überschreibt/entfernt Keys.
    Beispiel: {% url 'search:search' %}{% url_with type='variables' page=None %}
    """
    request = context.get("request")
    params = request.GET.copy() if request else {}
    for k, v in updates.items():
        if v is None:
            params.pop(k, None)
        elif isinstance(v, (list, tuple)):
            params.setlist(k, [str(x) for x in v])
        else:
            params[k] = v
    qs = params.urlencode()
    return ("?" + qs) if qs else ""



@register.simple_tag(takes_context=True)
def keyword_search_url(context, keyword_id):

    request = context.get("request")

    selected_ids = list(
        context.get("selected_keyword_ids") or []
    )

    # Prüfen, ob wir uns in der globalen Suche befinden.
    resolver_match = getattr(
        request, "resolver_match", None
    )

    is_search_page = (
        resolver_match is not None
        and resolver_match.view_name == "search:search"
    )

    # Innerhalb der Suche sämtliche bisherigen
    # Suchparameter beibehalten.
    if is_search_page:
        params = request.GET.copy()
    else:
        params = QueryDict(mutable=True)
        selected_ids = []

    # Schlagwort ergänzen, falls noch nicht ausgewählt
    if keyword_id not in selected_ids:
        selected_ids.append(keyword_id)

    params.setlist(
        "keywords",
        [str(pk) for pk in selected_ids],
    )

    # Bei verändertem Filter wieder auf Seite 1 beginnen
    params.pop("page", None)

    return (
        reverse("search:search")
        + "?"
        + params.urlencode()
    )
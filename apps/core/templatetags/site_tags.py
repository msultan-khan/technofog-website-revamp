from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

HEADING_ELEMENTS = {"h1", "h2", "h3", "h4", "h5", "h6"}
SIZE_FOR = {"h1": "h1", "h2": "h2", "h3": "h3", "h4": "h4", "h5": "h5", "h6": "h6"}


@register.simple_tag
def htag(element, text, css="", size=""):
    """Render text in the admin-chosen element. 'p' keeps the visual size via a class; 'hidden' renders nothing."""
    if not text or element == "hidden":
        return ""
    if element in HEADING_ELEMENTS:
        return format_html('<{0} class="{1}">{2}</{0}>', mark_safe(element), css, text)
    return format_html('<p class="{0} {1}">{2}</p>', css, size or "", text)


@register.filter
def get(d, key):
    try:
        return d.get(key)
    except AttributeError:
        return None


@register.filter
def initials(name):
    parts = [p for p in str(name or "").split() if p]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


@register.filter
def hex_rgb(value):
    v = str(value or "").lstrip("#")
    if len(v) != 6:
        return "0, 74, 173"
    try:
        return ", ".join(str(int(v[i:i + 2], 16)) for i in (0, 2, 4))
    except ValueError:
        return "0, 74, 173"


@register.filter
def col_class(columns):
    return {"1": "col-12", "2": "col-md-6", "3": "col-md-6 col-lg-4", "4": "col-sm-6 col-lg-3"}.get(str(columns), "col-md-6 col-lg-4")


@register.filter
def is_list(value):
    return isinstance(value, (list, tuple))


@register.filter
def is_dict_list(value):
    return isinstance(value, list) and value and isinstance(value[0], dict)


@register.simple_tag(takes_context=True)
def querystring_page(context, number):
    request = context["request"]
    params = request.GET.copy()
    params["page"] = number
    return "?" + params.urlencode()


@register.filter
def rows_of(text):
    return [line for line in str(text or "").splitlines() if line.strip()]

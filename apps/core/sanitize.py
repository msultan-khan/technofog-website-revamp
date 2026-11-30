"""Server-side HTML sanitisation for rich text (allow-list based, nh3)."""
import re

import nh3
from django.utils.html import strip_tags

ALLOWED_TAGS = {
    "p", "br", "h2", "h3", "h4", "h5", "h6", "strong", "b", "em", "i", "u", "s", "a", "ul", "ol", "li",
    "blockquote", "pre", "code", "hr", "img", "figure", "figcaption", "table", "thead", "tbody", "tr", "th", "td",
    "span", "sub", "sup", "iframe",
}
ALLOWED_ATTRIBUTES = {
    "a": {"href", "title", "target"},
    "img": {"src", "alt", "title", "width", "height", "loading"},
    "iframe": {"src", "width", "height", "allowfullscreen", "title"},
    "th": {"colspan", "rowspan", "scope"},
    "td": {"colspan", "rowspan"},
    "ol": {"start"},
    "span": {"class"},
    "pre": {"class"},
    "code": {"class"},
    "p": {"class"},
    "li": {"class", "data-list"},
}
ALLOWED_CLASSES = re.compile(r"^(ql-[a-z0-9-]+)$")
EMBED_HOSTS = ("https://www.youtube.com/embed/", "https://www.youtube-nocookie.com/embed/", "https://player.vimeo.com/video/")


def _filter_attr(tag, attr, value):
    if attr == "class":
        kept = [c for c in value.split() if ALLOWED_CLASSES.match(c)]
        return " ".join(kept) or None
    if tag == "iframe" and attr == "src":
        return value if value.startswith(EMBED_HOSTS) else None
    if attr == "target":
        return "_blank" if value == "_blank" else None
    return value


def sanitize_html(value: str) -> str:
    """Return safe HTML. Scripts, styles, event handlers, javascript: URLs and foreign iframes are removed."""
    if not value:
        return ""
    cleaned = nh3.clean(
        value,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes={"http", "https", "mailto", "tel"},
        link_rel="noopener noreferrer",
        attribute_filter=_filter_attr,
        strip_comments=True,
    )
    # Quill's empty document
    return "" if cleaned.strip() in {"<p><br></p>", "<p></p>"} else cleaned


def plain_text(value: str, limit: int | None = None) -> str:
    text = re.sub(r"\s+", " ", strip_tags(value or "")).strip()
    if limit and len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0] + "…"
    return text


def reading_time_minutes(html: str, wpm: int = 220) -> int:
    words = len(plain_text(html).split())
    return max(1, round(words / wpm)) if words else 0

"""Section registry: every section type the template builder can use, with a typed settings schema.

Admins configure sections; they never write HTML or JavaScript. Each section's settings are validated against
its schema on every save (validate_config), unknown keys are dropped and values are coerced to safe types.
The schema is also sent to the builder UI as JSON (registry_for_builder) so forms are generated from one source.
"""
from dataclasses import dataclass, field
import re

from apps.core.sanitize import sanitize_html

ELEMENTS = [("h1", "H1"), ("h2", "H2"), ("h3", "H3"), ("h4", "H4"), ("h5", "H5"), ("h6", "H6"), ("p", "Paragraph"), ("hidden", "Hidden")]
ELEMENT_KEYS = {k for k, _ in ELEMENTS}
ALL_KINDS = ("homepage", "page", "listing", "detail", "category_landing")
CONTENT_KINDS = ("listing", "detail", "category_landing")
WIDGET_PALETTE = [
    ("#0B0F14", "Dark"), ("#1E90FF", "Blue"), ("#7ED321", "Green"),
    ("#F4F6F8", "Light"), ("#9BA3AF", "Muted"), ("#2A2F36", "Card dark"),
]


@dataclass
class Setting:
    key: str
    type: str  # text, textarea, richtext, element, choice, multichoice, bool, int, url, items, media, content_type, category, lead_form, lead_magnet, fields
    label: str
    default: object = ""
    choices: list = field(default_factory=list)
    help: str = ""
    min: int = 0
    max: int = 0
    columns: list = field(default_factory=list)  # for items: [(key, label, type)]
    group: str = "Content"
    media_kind: str = "image"
    show_if: dict = field(default_factory=dict)  # builder only: {"key": other_key, "values": [...]}

    def as_dict(self):
        return {
            "key": self.key, "type": self.type, "label": self.label, "default": self.default,
            "choices": [list(c) for c in self.choices], "help": self.help, "min": self.min, "max": self.max,
            "columns": [list(c) for c in self.columns], "group": self.group, "media_kind": self.media_kind,
            "show_if": self.show_if,
        }


@dataclass
class Slot:
    """A binding: which content field fills a slot, which HTML element renders it, and whether it is visible."""

    key: str
    label: str
    default_source: str
    default_element: str
    default_visible: bool = True


@dataclass
class SectionType:
    key: str
    label: str
    icon: str
    description: str
    template: str
    kinds: tuple = ALL_KINDS
    settings: list = field(default_factory=list)
    slots: list = field(default_factory=list)
    heading: bool = True  # whether the common heading/subtitle/description settings apply
    default_heading_element: str = "h2"
    sidebar_ok: bool = False
    defaults: dict = field(default_factory=dict)  # overrides for common defaults
    settings_first: bool = False  # show this widget's own settings before the shared ones
    omit_common: tuple = ()
    top_group: str = ""  # show this group right after the heading settings

    def all_settings(self):
        common = [s for s in common_settings(self) if s.key not in self.omit_common]
        if self.top_group:
            head = [s for s in common if s.group == "Content"]
            rest = [s for s in common if s.group != "Content"]
            top = [s for s in self.settings if s.group == self.top_group]
            return head + top + rest + [s for s in self.settings if s.group != self.top_group]
        return self.settings + common if self.settings_first else common + self.settings


def common_settings(spec):
    out = []
    if spec.heading:
        out += [
            Setting("heading", "text", "Heading", spec.defaults.get("heading", "")),
            Setting("subtitle", "text", "Subtitle", spec.defaults.get("subtitle", "")),
            Setting("description", "textarea", "Description", spec.defaults.get("description", "")),
            Setting("heading_element", "element", "Heading element", spec.defaults.get("heading_element", spec.default_heading_element),
                    help="Only one H1 per page. Extra H1s are rendered as H2."),
        ]
    out += [
        Setting("align", "choice", "Text alignment", spec.defaults.get("align", "left"),
                [("left", "Left"), ("center", "Centre"), ("right", "Right")], group="Layout"),
        Setting("background", "choice", "Background", spec.defaults.get("background", "white"),
                [("white", "White"), ("light", "Light grey"), ("primary", "Brand primary"), ("dark", "Dark"), ("navy", "Navy (#1F3042)"), ("gradient", "Brand gradient"), ("none", "Transparent")],
                group="Layout"),
        Setting("spacing", "choice", "Vertical spacing", spec.defaults.get("spacing", "md"),
                [("none", "None"), ("sm", "Small"), ("md", "Medium"), ("lg", "Large"), ("xl", "Extra large")], group="Layout"),
        Setting("width", "choice", "Content width", spec.defaults.get("width", "standard"),
                [("narrow", "Narrow"), ("standard", "Standard"), ("wide", "Wide"), ("full", "Full width")], group="Layout"),
        Setting("visibility", "choice", "Show on", "all",
                [("all", "All devices"), ("desktop", "Desktop and tablet only"), ("mobile", "Mobile only")], group="Layout"),
        Setting("anchor", "text", "Anchor ID", "", help="Optional. Lets you link to #anchor.", group="Layout"),
    ]
    if spec.sidebar_ok:
        out.append(Setting("placement", "choice", "Placement", spec.defaults.get("placement", "main"),
                           [("main", "Main column"), ("sidebar", "Left sidebar")], group="Layout"))
    out += [
        Setting("widget_background", "color", "Section background", "", WIDGET_PALETTE, group="Colors"),
        Setting("widget_text", "color", "Text color", "", WIDGET_PALETTE, group="Colors"),
        Setting("widget_accent", "color", "Accent color", "", WIDGET_PALETTE, group="Colors"),
        Setting("widget_card", "color", "Card background", "", WIDGET_PALETTE, group="Colors"),
    ]
    return out


CARD_DISPLAY = [
    Setting("columns", "choice", "Columns (desktop)", "3", [("1", "1"), ("2", "2"), ("3", "3"), ("4", "4")], group="Display"),
    Setting("show_image", "bool", "Show image", True, group="Display"),
    Setting("show_excerpt", "bool", "Show short description", True, group="Display"),
    Setting("show_date", "bool", "Show date", False, group="Display"),
    Setting("show_category", "bool", "Show category", True, group="Display"),
    Setting("show_fields", "bool", "Show listing fields", True, group="Display", help="Custom fields marked 'show in listing'."),
    Setting("card_style", "choice", "Card style", "standard",
            [("standard", "Standard"), ("compact", "Compact (no image)"), ("profile", "Profile (round image)"), ("icon", "Icon card"), ("service", "Service showcase")], group="Display"),
]
SORTS = [("latest", "Newest first"), ("oldest", "Oldest first"), ("featured", "Featured first"), ("position", "Manual position"), ("title", "Title A to Z")]
BINDING_SOURCES_BASE = [("title", "Title"), ("subtitle", "Subtitle"), ("summary", "Short description")]

REGISTRY: dict[str, SectionType] = {}


def register(spec: SectionType):
    REGISTRY[spec.key] = spec
    return spec


register(SectionType(
    "hero", "Hero", "stars", "Large opening banner with headline, supporting text, buttons and optional image.",
    "frontend/sections/hero.html", default_heading_element="h1",
    defaults={"background": "gradient", "spacing": "xl"}, top_group="CTA button",
    settings=[
        Setting("use_subject_title", "bool", "Use the page title when Heading is empty", True),
        Setting("badge", "text", "Small label above the heading", ""),
        Setting("primary_label", "text", "CTA button text", "Book a Free Consultation", group="CTA button",
                help="The text shown on the main hero button. Leave empty to hide the button."),
        Setting("primary_url", "url", "CTA button link", "/consultation/", group="CTA button"),
        Setting("primary_icon", "text", "CTA button icon", "arrow-right", group="CTA button",
                help="Bootstrap Icons name, for example arrow-right. Leave empty for no icon."),
        Setting("primary_new_tab", "bool", "Open CTA link in a new tab", False, group="CTA button"),
        Setting("secondary_label", "text", "Secondary button label", "Explore Our Services", group="Buttons"),
        Setting("secondary_url", "url", "Secondary button link", "/services/", group="Buttons"),
        Setting("image", "media", "Image", None, group="Image"),
        Setting("image_position", "choice", "Image position", "right",
                [("right", "Right"), ("left", "Left"), ("background", "Background"), ("none", "No image")], group="Image"),
        Setting("video_source", "choice", "Video source", "uploaded",
                [("uploaded", "Uploaded video (Media Library)"), ("url", "Video URL (MP4 or WebM)"), ("youtube", "YouTube link")],
                group="Video"),
        Setting("video", "media", "Background video", None, group="Video", media_kind="video",
                help="Choose an MP4 or WebM from the Media Library. Plays muted on a loop behind the hero, with the image above used as poster."),
        Setting("video_url", "url", "Video URL", "", group="Video",
                help="Direct MP4 or WebM link (for example from your own CDN or storage). Used when Video source is 'Video URL'."),
        Setting("video_youtube", "text", "YouTube link or video ID", "", group="Video",
                help="Paste a YouTube watch, Shorts or youtu.be link (or just the video ID). Used when Video source is 'YouTube link'. Plays muted, looped and without controls via youtube-nocookie."),
        Setting("video_overlay", "choice", "Video overlay", "dark",
                [("dark", "Dark"), ("medium", "Medium"), ("strong", "Strong"), ("none", "None")], group="Video",
                help="Dark tint over the video so text stays readable."),
        Setting("full_height", "bool", "Fill the screen height", True, group="Video",
                help="On: the hero fills the browser window. Off: a background-image hero uses a shorter banner height."),
        Setting("trust_items", "items", "Trust points under the buttons", [], columns=[("text", "Text", "text")], max=4),
        Setting("hero_stats", "items", "Hero statistics", [], columns=[("value", "Figure", "text"), ("label", "Label", "text")], max=4, group="Content"),
    ],
))
register(SectionType(
    "page_header", "Page header", "type-h1", "Title area bound to the record's fields, with configurable heading levels.",
    "frontend/sections/page_header.html", heading=False, defaults={"background": "light", "spacing": "lg"},
    slots=[
        Slot("title", "Title", "title", "h1"),
        Slot("subtitle", "Subtitle", "subtitle", "h2"),
        Slot("description", "Description", "summary", "p"),
    ],
    settings=[
        Setting("show_image", "bool", "Show featured image beside the title", False, group="Image"),
        Setting("show_breadcrumbs", "bool", "Show breadcrumbs above the title", True),
    ],
))
register(SectionType(
    "breadcrumbs", "Breadcrumbs", "signpost-split", "Trail of links back to parent pages. Adds BreadcrumbList structured data.",
    "frontend/sections/breadcrumbs.html", heading=False, defaults={"spacing": "sm"},
))
register(SectionType(
    "featured_image", "Featured image", "image", "The record's featured or cover image.",
    "frontend/sections/featured_image.html", kinds=("detail", "page"), heading=False, defaults={"spacing": "sm"},
    settings=[
        Setting("source", "choice", "Image", "featured", [("featured", "Featured image"), ("cover", "Cover image")]),
        Setting("show_caption", "bool", "Show image description as caption", False),
        Setting("max_height", "choice", "Maximum height", "480", [("320", "Small"), ("480", "Medium"), ("640", "Large"), ("0", "Original")]),
    ],
))
register(SectionType(
    "introduction", "Introduction", "text-paragraph", "Opening paragraph: the record's short description or your own text.",
    "frontend/sections/rich_text.html",
    settings=[
        Setting("source", "choice", "Content", "summary", [("summary", "Record's short description"), ("custom", "Custom text below")]),
        Setting("content", "richtext", "Custom text", ""),
        Setting("lead", "bool", "Large text", True),
    ],
))
register(SectionType(
    "main_content", "Main content", "file-text", "The record's main body content.",
    "frontend/sections/main_content.html", kinds=("detail", "page"), heading=False, defaults={"width": "narrow"},
    settings=[Setting("show_toc", "bool", "Show table of contents", False, help="Built from H2 and H3 headings in the content.")],
))
register(SectionType(
    "rich_text", "Text block", "body-text", "Free text you write here (headings, lists, links, images).",
    "frontend/sections/rich_text.html", sidebar_ok=True,
    settings=[Setting("content", "richtext", "Content", ""), Setting("lead", "bool", "Large text", False)],
))
register(SectionType(
    "text_video", "Text and video", "play-btn", "Editable text above a full-width video player.",
    "frontend/sections/text_video.html",
    defaults={"background": "dark", "width": "wide", "spacing": "lg"},
    settings=[
        Setting("video_source", "choice", "Video source", "uploaded",
                [("uploaded", "Uploaded video (Media Library)"), ("url", "Video URL (MP4 or WebM)"), ("youtube", "YouTube link")], group="Video"),
        Setting("video", "media", "Video file", None, group="Video", media_kind="video"),
        Setting("video_url", "url", "Video URL", "", group="Video", help="Direct MP4 or WebM link."),
        Setting("video_youtube", "text", "YouTube link or video ID", "", group="Video"),
        Setting("image", "media", "Video poster image", None, group="Video", help="Optional preview image for uploaded or direct videos."),
        Setting("placeholder_label", "text", "Label when no video is selected", "Video coming soon", group="Video"),
    ],
))
register(SectionType(
    "story_video", "Story and video", "play-btn", "Large story heading and text beside a video, with an optional button.",
    "frontend/sections/story_video.html",
    defaults={"background": "navy", "spacing": "lg", "heading": "How teams scale with systems that stay connected"},
    settings=[
        Setting("button_label", "text", "Button label", "Read full case study", group="Buttons"),
        Setting("button_url", "url", "Button link", "/case-studies/", group="Buttons"),
        Setting("video_position", "choice", "Video position", "right", [("right", "Right"), ("left", "Left")], group="Video"),
        Setting("video_source", "choice", "Video source", "youtube",
                [("uploaded", "Uploaded video (Media Library)"), ("url", "Video URL (MP4 or WebM)"), ("youtube", "YouTube link")], group="Video"),
        Setting("video", "media", "Video file", None, group="Video", media_kind="video"),
        Setting("video_url", "url", "Video URL", "", group="Video", help="Direct MP4 or WebM link."),
        Setting("video_youtube", "text", "YouTube link or video ID", "", group="Video"),
        Setting("image", "media", "Video poster image", None, group="Video", help="Optional preview image for uploaded, direct, or YouTube videos."),
        Setting("placeholder_label", "text", "Label when no video is selected", "Video coming soon", group="Video"),
    ],
))
register(SectionType(
    "logo_marquee", "Logo marquee", "collection", "Full-width scrolling row of brand logos.",
    "frontend/sections/logo_marquee.html", defaults={"heading": "Technologies we work with", "background": "dark", "width": "full"},
    settings=[
        Setting("logos", "items", "Logos", [], columns=[("image", "Logo image", "media"), ("name", "Brand name", "text")], max=24),
        Setting("speed", "choice", "Scroll speed", "normal", [("slow", "Slow"), ("normal", "Normal"), ("fast", "Fast")], group="Display"),
        Setting("direction", "choice", "Scroll direction", "left", [("left", "Left"), ("right", "Right")], group="Display"),
    ],
))
register(SectionType(
    "heading_text", "Heading and text", "layout-split", "A responsive two-column heading and paragraph section.",
    "frontend/sections/heading_text.html",
    defaults={"background": "dark", "width": "wide", "spacing": "none"},
    settings=[
        Setting("padding_top", "int", "Top padding (desktop)", 72, min=0, max=180, group="Spacing"),
        Setting("padding_bottom", "int", "Bottom padding (desktop)", 72, min=0, max=180, group="Spacing"),
    ],
))
register(SectionType(
    "image_text", "Image and text", "layout-split", "Text beside an image, with an optional button.",
    "frontend/sections/image_text.html",
    settings=[
        Setting("content", "richtext", "Text", ""),
        Setting("image", "media", "Image", None, group="Image"),
        Setting("image_position", "choice", "Image position", "right", [("right", "Right"), ("left", "Left")], group="Image"),
        Setting("image_style", "choice", "Image style", "standard", [("standard", "Standard"), ("circle", "Circle with accent")], group="Image"),
        Setting("button_label", "text", "Button label", "", group="Buttons"),
        Setting("button_url", "url", "Button link", "", group="Buttons"),
    ],
))
ICON_CHOICES = [
    ("check2-circle", "Check"), ("patch-check", "Verified"), ("arrow-right-circle", "Arrow"), ("star", "Star"),
    ("lightning-charge", "Lightning"), ("shield-check", "Shield"), ("gear", "Gear"), ("people", "People"),
    ("graph-up-arrow", "Growth"), ("bar-chart", "Chart"), ("lightbulb", "Idea"), ("rocket-takeoff", "Rocket"),
    ("globe", "Globe"), ("clock", "Clock"), ("award", "Award"), ("bullseye", "Target"), ("cpu", "Technology"),
    ("cloud", "Cloud"), ("lock", "Lock"), ("heart", "Heart"), ("chat-dots", "Chat"), ("tools", "Tools"),
    ("briefcase", "Briefcase"), ("hand-thumbs-up", "Thumbs up"), ("code-slash", "Code"), ("search", "Search"),
]
register(SectionType(
    "content_media", "Content and Media", "layout-text-window",
    "Two columns: an optional image or video beside an optional heading, paragraph and icon list. Empty fields are hidden.",
    "frontend/sections/content_media.html", heading=False, settings_first=True, omit_common=("spacing",),
    defaults={"background": "dark"},
    settings=[
        Setting("heading", "text", "Heading", "", help="Optional. Leave empty to hide it."),
        Setting("heading_element", "element", "Heading element", "h2", help="Only one H1 per page. Extra H1s are rendered as H2."),
        Setting("paragraph", "textarea", "Paragraph text", "", help="Optional. Leave empty to hide it."),
        Setting("icon_list", "items", "Icon list", [], choices=ICON_CHOICES,
                columns=[("icon", "Icon", "icon_picker"), ("text", "Text", "text")], max=12,
                help="Optional. Add, edit, reorder or remove items. Items without text are hidden."),
        Setting("media_type", "choice", "Media type", "image",
                [("image", "Image"), ("video", "Uploaded video (Media Library)"), ("video_url", "Video URL (MP4 or WebM)"), ("youtube", "YouTube link")],
                group="Media"),
        Setting("image", "media", "Image", None, group="Media", help="Optional. Leave empty to hide the media column.",
                show_if={"key": "media_type", "values": ["image"]}),
        Setting("video", "media", "Video file", None, group="Media", media_kind="video",
                help="Optional. Leave empty to hide the media column.", show_if={"key": "media_type", "values": ["video"]}),
        Setting("video_url", "url", "Video URL", "", group="Media", help="Optional direct MP4 or WebM link.",
                show_if={"key": "media_type", "values": ["video_url"]}),
        Setting("video_youtube", "text", "YouTube link or video ID", "", group="Media",
                help="Optional YouTube watch, Shorts or youtu.be link.", show_if={"key": "media_type", "values": ["youtube"]}),
        Setting("poster", "media", "Video poster image", None, group="Media", help="Optional preview image shown before the video plays.",
                show_if={"key": "media_type", "values": ["video", "video_url", "youtube"]}),
        Setting("media_position", "choice", "Media position", "right", [("left", "Left"), ("right", "Right")], group="Media",
                help="On phones the columns stack in the same order."),
        Setting("padding_top", "int", "Top padding (laptop, px)", 80, min=0, max=240, group="Laptop padding",
                help="Used on laptop and desktop screens (992px and wider). Tablet and mobile spacing scale down automatically."),
        Setting("padding_bottom", "int", "Bottom padding (laptop, px)", 80, min=0, max=240, group="Laptop padding",
                help="Used on laptop and desktop screens (992px and wider). Tablet and mobile spacing scale down automatically."),
    ],
))
register(SectionType(
    "custom_fields", "Custom fields", "list-ul", "Selected custom fields of the record (for example Client, Industry, Duration).",
    "frontend/sections/custom_fields.html", kinds=("detail",), sidebar_ok=True,
    settings=[
        Setting("fields", "fields", "Fields to show", []),
        Setting("layout", "choice", "Layout", "grid", [("grid", "Grid"), ("list", "List"), ("table", "Table"), ("stacked", "Stacked blocks")]),
        Setting("show_labels", "bool", "Show labels", True),
    ],
))
for key, label, icon, desc in (
    ("features", "Features", "grid-3x3-gap", "Feature cards with icon, title and text."),
    ("benefits", "Benefits", "check2-circle", "Benefit list with icon, title and text."),
):
    register(SectionType(
        key, label, icon, desc, "frontend/sections/features.html", defaults={"align": "center" if key == "features" else "left"},
        settings=[
            Setting("source", "choice", "Items from", "static", [("static", "Items below"), ("field", "A custom field of the record")]),
            Setting("source_field", "fields", "Custom field (list or label/value)", [], max=1),
            Setting("items", "items", "Items", [], columns=[("icon", "Icon", "icon"), ("title", "Title", "text"), ("text", "Text", "textarea")], max=24),
            Setting("columns", "choice", "Columns", "3", [("1", "1"), ("2", "2"), ("3", "3"), ("4", "4")], group="Display"),
            Setting("style", "choice", "Style", "cards" if key == "features" else "list", [("cards", "Cards"), ("list", "Check list"), ("plain", "Plain")], group="Display"),
        ],
    ))
register(SectionType(
    "process", "Process", "123", "Numbered steps such as an engagement approach.",
    "frontend/sections/process.html",
    settings=[
        Setting("source", "choice", "Steps from", "static", [("static", "Steps below"), ("field", "A custom field of the record")]),
        Setting("source_field", "fields", "Custom field (list)", [], max=1),
        Setting("items", "items", "Steps", [], columns=[("title", "Title", "text"), ("text", "Text", "textarea")], max=12),
        Setting("layout", "choice", "Layout", "horizontal", [("horizontal", "Horizontal"), ("vertical", "Vertical timeline")], group="Display"),
        Setting("columns", "choice", "Columns (desktop)", "4",
                [("1", "1 column"), ("2", "2 columns"), ("3", "3 columns"), ("4", "4 columns")],
                group="Display", help="Works with both Horizontal and Vertical timeline. Tablets use up to 2 columns and phones use 1."),
    ],
))
register(SectionType(
    "statistics", "Statistics", "graph-up-arrow", "Key figures and trust indicators.",
    "frontend/sections/statistics.html", defaults={"align": "center"},
    settings=[
        Setting("source", "choice", "Figures from", "static", [("static", "Figures below"), ("field", "A label/value custom field")]),
        Setting("source_field", "fields", "Custom field (label | value)", [], max=1),
        Setting("items", "items", "Figures", [], columns=[("value", "Figure", "text"), ("label", "Label", "text")], max=8),
    ],
))
register(SectionType(
    "testimonials", "Testimonials", "chat-quote", "Quotes from the Testimonials content type.",
    "frontend/sections/testimonials.html", defaults={"background": "light", "align": "center"},
    settings=[
        Setting("content_type", "content_type", "Source content type", "testimonials"),
        Setting("limit", "int", "Maximum quotes", 3, min=1, max=12),
        Setting("featured_only", "bool", "Featured only", False),
        Setting("layout", "choice", "Layout", "grid", [("grid", "Grid"), ("carousel", "Carousel"), ("scroll", "Horizontal scroll")], group="Display"),
    ],
))
register(SectionType(
    "related_content", "Related content", "collection", "Other published records related to this one.",
    "frontend/sections/content_grid.html", kinds=("detail",), sidebar_ok=True, defaults={"heading": "Related"},
    settings=[
        Setting("source", "choice", "Which records", "related_then_category",
                [("related_then_category", "Hand-picked, then same category"), ("related", "Hand-picked only"),
                 ("same_category", "Same category"), ("same_type", "Latest of the same type")]),
        Setting("limit", "int", "Maximum records", 4, min=1, max=12),
    ] + CARD_DISPLAY,
))
register(SectionType(
    "author", "Author information", "person-badge", "Author name, title and bio.",
    "frontend/sections/author.html", kinds=("detail",), heading=False, sidebar_ok=True,
    settings=[Setting("show_bio", "bool", "Show bio", True), Setting("show_title", "bool", "Show job title", True)],
))
register(SectionType(
    "publication_info", "Publication information", "calendar3", "Author, dates, reading time, categories and tags, each switchable.",
    "frontend/sections/publication_info.html", kinds=("detail",), heading=False, sidebar_ok=True, defaults={"spacing": "sm"},
    settings=[
        Setting("show_author", "bool", "Show author", True),
        Setting("show_published", "bool", "Show publication date", True),
        Setting("show_updated", "bool", "Show last updated date", False),
        Setting("show_reading_time", "bool", "Show reading time", True),
        Setting("show_categories", "bool", "Show categories", True),
        Setting("show_tags", "bool", "Show tags", True),
        Setting("date_format", "choice", "Date format", "N j, Y", [("N j, Y", "Nov. 6, 2026"), ("j F Y", "6 November 2026"), ("Y-m-d", "2026-11-06")]),
    ],
))
register(SectionType(
    "faq", "FAQs", "question-circle", "Expandable questions and answers. Adds FAQPage structured data.",
    "frontend/sections/faq.html", defaults={"heading": "Frequently asked questions"},
    settings=[
        Setting("source", "choice", "Questions from", "content_type",
                [("content_type", "FAQs content type"), ("static", "Questions below"), ("related", "Records related to this one (detail pages)")]),
        Setting("content_type", "content_type", "FAQs content type", "faqs"),
        Setting("category", "category", "Only this FAQ category", None),
        Setting("limit", "int", "Maximum questions", 8, min=1, max=30),
        Setting("columns", "choice", "Columns", "1", [("1", "1 column"), ("2", "2 columns")], group="Display",
                help="Two columns apply on tablet and desktop. Phones stay one column."),
        Setting("items", "items", "Questions", [], columns=[("question", "Question", "text"), ("answer", "Answer", "textarea")], max=30),
    ],
))
register(SectionType(
    "cta", "Call to action", "megaphone", "Conversion banner with buttons.",
    "frontend/sections/cta.html", sidebar_ok=True, defaults={"background": "primary", "align": "center", "heading": "Discuss your business requirements"},
    settings=[
        Setting("primary_label", "text", "Primary button label", "Book a Free Consultation", group="Buttons"),
        Setting("primary_url", "url", "Primary button link", "/consultation/", group="Buttons"),
        Setting("secondary_label", "text", "Secondary button label", "", group="Buttons"),
        Setting("secondary_url", "url", "Secondary button link", "", group="Buttons"),
        Setting("button_gap", "int", "Space above buttons (px)", 24, min=0, max=120, group="Buttons",
                help="Gap between text and button on desktop. Automatically scales down on tablet (80%) and mobile (60%). Set 0 for no gap."),
        Setting("style", "choice", "Style", "banner", [("banner", "Full-width banner"), ("card", "Boxed card")], group="Display"),
    ],
))
register(SectionType(
    "contact_form", "Contact form", "envelope-paper", "A lead capture form from Lead Management.",
    "frontend/sections/contact_form.html", sidebar_ok=True, defaults={"heading": "Talk to our team"},
    settings=[
        Setting("lead_form", "lead_form", "Form", "general-inquiry"),
        Setting("layout", "choice", "Layout", "with_details", [("with_details", "Form with contact details"), ("form_only", "Form only")], group="Display"),
    ],
))
register(SectionType(
    "newsletter", "Newsletter subscription", "envelope-plus", "Compact email sign-up.",
    "frontend/sections/newsletter.html", sidebar_ok=True, defaults={"heading": "Business insights in your inbox", "background": "light"},
    settings=[Setting("lead_form", "lead_form", "Form", "newsletter")],
))
register(SectionType(
    "social_share", "Social sharing", "share", "Share buttons for this page.",
    "frontend/sections/social_share.html", kinds=("detail", "page"), heading=False, sidebar_ok=True, defaults={"spacing": "sm"},
    settings=[Setting("networks", "multichoice", "Networks", ["linkedin", "x", "facebook", "email", "copy"],
                      [("linkedin", "LinkedIn"), ("x", "X"), ("facebook", "Facebook"), ("email", "Email"), ("copy", "Copy link")])],
))
register(SectionType(
    "comments", "Comments", "chat-left-text", "Approved visitor comments and the comment form.",
    "frontend/sections/comments.html", kinds=("detail",), defaults={"heading": "Comments", "width": "narrow"},
    settings=[Setting("show_form", "bool", "Allow new comments", True)],
))
register(SectionType(
    "content_grid", "Content grid", "grid", "Records of any content type, for example services, projects or latest blogs.",
    "frontend/sections/content_grid.html", sidebar_ok=True,
    settings=[
        Setting("content_type", "content_type", "Content type", "blogs"),
        Setting("category", "category", "Only this category", None),
        Setting("limit", "int", "Maximum records", 3, min=1, max=24),
        Setting("sort", "choice", "Order", "latest", SORTS),
        Setting("featured_only", "bool", "Featured only", False),
        Setting("view_all_label", "text", "'View all' link label", "View all", group="Buttons"),
    ] + CARD_DISPLAY,
))
register(SectionType(
    "listing", "Record listing", "card-list", "Paginated records of the current content type or category.",
    "frontend/sections/listing.html", kinds=("listing",),
    settings=[
        Setting("sort", "choice", "Order", "latest", SORTS),
        Setting("show_filters", "bool", "Show category filter chips", True),
        Setting("empty_message", "text", "Message when empty", "Nothing has been published here yet."),
    ] + CARD_DISPLAY,
))
register(SectionType(
    "subcategory_cards", "Subcategory cards", "grid-1x2", "One card per subcategory with up to four records and a View all link.",
    "frontend/sections/subcategory_cards.html", kinds=("category_landing", "page"),
    settings=[
        Setting("records_per_card", "int", "Records per card", 4, min=1, max=4),
        Setting("columns", "choice", "Columns", "3", [("1", "1"), ("2", "2"), ("3", "3")], group="Display"),
        Setting("show_image", "bool", "Show subcategory image", True, group="Display"),
        Setting("show_description", "bool", "Show description", True, group="Display"),
        Setting("view_all_label", "text", "'View all' label", "View all", group="Buttons"),
        Setting("show_direct_items", "bool", "Also list records filed directly in this category", True),
    ],
))
register(SectionType(
    "featured_content", "Featured content", "star", "Featured records of the current content type or category.",
    "frontend/sections/content_grid.html", kinds=("listing", "category_landing", "page"), defaults={"heading": "Featured"},
    settings=[Setting("limit", "int", "Maximum records", 3, min=1, max=12)] + CARD_DISPLAY,
))
register(SectionType(
    "category_nav", "Category navigation", "list-nested", "Sidebar list of content types and their categories, built from the database.",
    "frontend/sections/category_nav.html", kinds=CONTENT_KINDS + ("page",), sidebar_ok=True, defaults={"placement": "sidebar", "heading": "Browse"},
    settings=[
        Setting("scope", "choice", "Show", "current_type", [("current_type", "Current content type"), ("all_types", "All public content types")]),
        Setting("show_counts", "bool", "Show record counts", True),
    ],
))
SERVICE_GROUP_AUTO = {"key": "groups_source", "values": []}  # legacy fallback settings, kept out of the builder
register(SectionType(
    "service_groups", "Service groups", "grid-3x3-gap",
    "Groups with a heading, short intro and service cards. Add and edit every group and card here.",
    "frontend/sections/service_groups.html", defaults={"background": "dark", "heading": "", "spacing": "lg"},
    settings_first=True,
    settings=[
        Setting("groups_source", "choice", "Content from", "manual",
                [("manual", "This widget"), ("auto", "Content type records")], group="Service groups", show_if=SERVICE_GROUP_AUTO),
        Setting("groups", "service_groups", "Groups and cards", [], max=20, group="Service groups",
                choices=[("layers", "Layers")] + ICON_CHOICES),
        Setting("content_type", "content_type", "Content type", "services", group="Service groups", show_if=SERVICE_GROUP_AUTO),
        Setting("sort", "choice", "Order", "position", SORTS, group="Service groups", show_if=SERVICE_GROUP_AUTO),
        Setting("limit", "int", "Maximum cards per group", 12, min=1, max=24, group="Service groups", show_if=SERVICE_GROUP_AUTO),
        Setting("show_uncategorized", "bool", "Also show records with no category", True, group="Service groups", show_if=SERVICE_GROUP_AUTO),
        Setting("uncategorized_heading", "text", "Heading for records with no category", "More services", group="Service groups", show_if=SERVICE_GROUP_AUTO),
        Setting("show_description", "bool", "Show group description", True, group="Display"),
        Setting("show_excerpt", "bool", "Show card description", True, group="Display"),
        Setting("columns", "choice", "Columns (desktop)", "3", [("1", "1"), ("2", "2"), ("3", "3"), ("4", "4")], group="Display"),
        Setting("staggered", "bool", "Staggered cards", True, group="Display"),
    ],
))
register(SectionType(
    "case_study_columns", "Case study columns", "columns-gap",
    "Reusable columns with an image, text under the image, and an arrow button. Add the image, text and link in this widget. Set 1 to 4 columns.",
    "frontend/sections/case_study_columns.html", defaults={"background": "dark", "heading": "", "spacing": "lg"},
    settings=[
        Setting("items", "items", "Cards", [], columns=[
            ("image", "Image", "media"),
            ("text", "Text", "textarea"),
            ("url", "Link", "url"),
        ], max=12),
        Setting("columns", "choice", "Columns (desktop)", "3",
                [("1", "1"), ("2", "2"), ("3", "3"), ("4", "4")],
                group="Display", help="Tablets use up to 2 columns and phones use 1."),
    ],
))
register(SectionType(
    "lead_magnet", "Lead magnet offer", "gift", "Promotes a guide, checklist or assessment with a link to its sign-up page.",
    "frontend/sections/lead_magnet.html", sidebar_ok=True, defaults={"background": "light"},
    settings=[
        Setting("lead_magnet", "lead_magnet", "Lead magnet", None),
        Setting("button_label", "text", "Button label", "Download the Free Guide", group="Buttons"),
    ],
))


# ---------------------------------------------------------------- validation

class ConfigError(ValueError):
    pass


def _coerce_service_groups(value, limit):
    def text(v, n=300):
        return str(v or "").strip()[:n] if isinstance(v, (str, int, float)) else ""

    def url(v):
        v = text(v)
        return v if v.startswith(("/", "#", "https://", "http://", "mailto:", "tel:")) else ""

    groups = []
    for group in value[:limit] if isinstance(value, list) else []:
        if not isinstance(group, dict):
            continue
        cards = []
        raw_cards = group.get("cards")
        for card in raw_cards[:24] if isinstance(raw_cards, list) else []:
            if not isinstance(card, dict):
                continue
            image = text(card.get("image"), 12)
            clean = {
                "icon": re.sub(r"[^a-z0-9-]", "", text(card.get("icon"), 60).lower()).removeprefix("bi-"),
                "image": image if image.isdigit() and int(image) > 0 else "",
                "title": text(card.get("title")),
                "text": text(card.get("text"), 1000),
                "url": url(card.get("url")),
            }
            if clean["title"] or clean["text"] or clean["image"]:
                cards.append(clean)
        clean_group = {"title": text(group.get("title")), "description": text(group.get("description"), 2000),
                       "url": url(group.get("url")), "cards": cards}
        if clean_group["title"] or clean_group["description"] or cards:
            groups.append(clean_group)
    return groups


def _coerce(setting: Setting, value):
    t = setting.type
    if t == "color":
        value = str(value or "").strip()
        return value.upper() if re.fullmatch(r"#[0-9a-fA-F]{6}", value) else ""
    if t in ("text", "url"):
        value = str(value or "").strip()[:300]
        if t == "url" and value and not (value.startswith(("/", "#", "https://", "http://", "mailto:", "tel:"))):
            return ""
        return value
    if t == "textarea":
        return str(value or "").strip()[:2000]
    if t == "richtext":
        return sanitize_html(str(value or ""))[:20000]
    if t == "element":
        return value if value in ELEMENT_KEYS else setting.default
    if t == "choice":
        keys = {str(k) for k, _ in setting.choices}
        return str(value) if str(value) in keys else setting.default
    if t == "multichoice":
        keys = {k for k, _ in setting.choices}
        return [v for v in (value or []) if v in keys] if isinstance(value, list) else setting.default
    if t == "bool":
        return bool(value) if not isinstance(value, str) else value.lower() in ("1", "true", "on", "yes")
    if t == "int":
        try:
            n = int(value)
        except (TypeError, ValueError):
            n = setting.default
        return max(setting.min, min(setting.max or n, n))
    if t in ("media", "lead_magnet", "category"):
        try:
            return int(value) if value not in (None, "", 0, "0") else None
        except (TypeError, ValueError):
            return None
    if t in ("content_type", "lead_form"):
        return str(value or "")[:60]
    if t == "fields":
        items = [str(v)[:50] for v in (value or []) if isinstance(v, str)] if isinstance(value, list) else []
        return items[: setting.max] if setting.max else items
    if t == "service_groups":
        return _coerce_service_groups(value, setting.max or 20)
    if t == "items":
        rows = []
        for row in (value or [])[: setting.max or 50] if isinstance(value, list) else []:
            if not isinstance(row, dict):
                continue
            clean = {}
            for col_key, _label, col_type in setting.columns:
                v = str(row.get(col_key, "") or "").strip()
                if col_type in ("icon", "icon_picker"):
                    v = "".join(c for c in v.lower() if c.isalnum() or c == "-")[:60]
                elif col_type == "media":
                    try:
                        n = int(v)
                    except (TypeError, ValueError):
                        n = 0
                    v = str(n) if n > 0 else ""
                elif col_type == "url":
                    if v and not v.startswith(("/", "#", "https://", "http://", "mailto:", "tel:")):
                        v = ""
                    v = v[:300]
                clean[col_key] = v[:1000]
            if any(clean.values()):
                rows.append(clean)
        return rows
    return setting.default


def default_section(type_key, overrides=None):
    spec = REGISTRY[type_key]
    data = {
        "type": type_key,
        "enabled": True,
        "settings": {s.key: s.default for s in spec.all_settings()},
        "bindings": {sl.key: {"source": sl.default_source, "element": sl.default_element, "visible": sl.default_visible} for sl in spec.slots},
    }
    for k, v in (overrides or {}).items():
        if k in ("enabled", "id"):
            data[k] = v
        elif k == "bindings":
            for slot, b in v.items():
                data["bindings"].setdefault(slot, {}).update(b)
        else:
            data["settings"][k] = v
    return data


def validate_config(config, kind, allowed_sources=None):
    """Return a cleaned config. Raises ConfigError for structural problems (unknown section types etc.)."""
    if not isinstance(config, dict):
        raise ConfigError("Configuration must be an object.")
    sections = config.get("sections", [])
    if not isinstance(sections, list):
        raise ConfigError("Sections must be a list.")
    if len(sections) > 40:
        raise ConfigError("A template can have at most 40 sections.")
    allowed_sources = set(allowed_sources or [k for k, _ in BINDING_SOURCES_BASE])
    cleaned, seen_ids = [], set()
    for i, raw in enumerate(sections):
        if not isinstance(raw, dict) or raw.get("type") not in REGISTRY:
            raise ConfigError(f"Section {i + 1} has an unknown type.")
        spec = REGISTRY[raw["type"]]
        if kind and kind not in spec.kinds:
            raise ConfigError(f"'{spec.label}' cannot be used in this kind of template.")
        sid = str(raw.get("id") or f"s{i + 1}")[:20]
        sid = "".join(c for c in sid if c.isalnum() or c in "-_") or f"s{i + 1}"
        while sid in seen_ids:
            sid = f"{sid}x"
        seen_ids.add(sid)
        settings_in = raw.get("settings") or {}
        settings_out = {s.key: _coerce(s, settings_in.get(s.key, s.default)) for s in spec.all_settings()}
        if spec.key == "service_groups" and "groups_source" not in settings_in:
            settings_out["groups_source"] = "auto"  # saved before groups became editable in the widget
        bindings_out = {}
        for slot in spec.slots:
            b = (raw.get("bindings") or {}).get(slot.key) or {}
            source = b.get("source", slot.default_source)
            bindings_out[slot.key] = {
                "source": source if source in allowed_sources else slot.default_source,
                "element": b.get("element") if b.get("element") in ELEMENT_KEYS else slot.default_element,
                "visible": bool(b.get("visible", slot.default_visible)),
            }
        cleaned.append({"id": sid, "type": spec.key, "enabled": bool(raw.get("enabled", True)), "settings": settings_out, "bindings": bindings_out})
    return {"schema_version": 1, "sections": cleaned}


def heading_elements(config):
    """Every heading element configured in enabled sections, in page order."""
    out = []
    for s in config.get("sections", []):
        if not s.get("enabled"):
            continue
        el = s.get("settings", {}).get("heading_element")
        has_heading = bool(s.get("settings", {}).get("heading")) or (s["type"] == "hero" and s["settings"].get("use_subject_title"))
        if el and has_heading:
            out.append(el)
        for b in s.get("bindings", {}).values():
            if b.get("visible"):
                out.append(b.get("element"))
    return out


def seo_warnings(config):
    elements = heading_elements(config)
    h1 = elements.count("h1")
    warnings = []
    if h1 > 1:
        warnings.append(f"{h1} H1 headings are configured. Only one is allowed: the first is kept and the others render as H2.")
    if h1 == 0:
        warnings.append("No visible H1 is configured. A hidden H1 with the page title will be added for accessibility and SEO.")
    return warnings


def registry_for_builder(kind):
    return [
        {
            "key": spec.key, "label": spec.label, "icon": spec.icon, "description": spec.description,
            "settings": [s.as_dict() for s in spec.all_settings()],
            "slots": [{"key": sl.key, "label": sl.label, "default_source": sl.default_source, "default_element": sl.default_element,
                       "default_visible": sl.default_visible} for sl in spec.slots],
        }
        for spec in REGISTRY.values() if kind in spec.kinds
    ]


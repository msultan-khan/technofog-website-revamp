"""Starter section configurations. Used by seed_site and as a safety net when no template is assigned."""
from .sections import default_section as S
from .sections import validate_config


def _cfg(*sections):
    out = []
    for i, s in enumerate(sections):
        s["id"] = f"s{i + 1}"
        out.append(s)
    return {"schema_version": 1, "sections": out}


def detail_config(slug=""):
    if slug in ("blogs", "business-insights"):
        return _cfg(
            S("page_header", {"background": "light", "width": "narrow", "show_breadcrumbs": True}),
            S("publication_info", {"width": "narrow"}),
            S("featured_image", {"width": "narrow"}),
            S("main_content", {"show_toc": True}),
            S("social_share", {"width": "narrow"}),
            S("author", {"width": "narrow"}),
            S("related_content", {"heading": "Related articles", "limit": 4, "columns": "4", "background": "light"}),
            S("comments", {"enabled": slug == "blogs"}),
            S("cta", {}),
        )
    if slug == "services":
        return _cfg(
            S("page_header", {"show_image": True, "show_breadcrumbs": True}),
            S("main_content", {"width": "standard"}),
            S("benefits", {"heading": "Business benefits", "source": "field", "source_field": ["benefits"], "columns": "2", "style": "list"}),
            S("features", {"heading": "What is included", "source": "field", "source_field": ["features"], "background": "light"}),
            S("process", {"heading": "How we deliver", "source": "field", "source_field": ["process_steps"]}),
            S("related_content", {"heading": "Related projects", "source": "related", "limit": 3, "background": "light"}),
            S("faq", {"source": "related"}),
            S("contact_form", {"heading": "Discuss this service with us", "lead_form": "service-inquiry", "background": "light"}),
        )
    if slug in ("projects", "case-studies"):
        return _cfg(
            S("page_header", {"show_breadcrumbs": True}),
            S("custom_fields", {"fields": ["client_name", "industry", "duration", "technologies"], "layout": "grid"}),
            S("featured_image", {}),
            S("rich_text", {"enabled": False}),
            S("main_content", {"width": "standard"}),
            S("custom_fields", {"heading": "The challenge", "fields": ["challenges"], "layout": "stacked", "show_labels": False}),
            S("custom_fields", {"heading": "Our solution", "fields": ["solutions"], "layout": "stacked", "show_labels": False}),
            S("statistics", {"heading": "Results", "source": "field", "source_field": ["results"], "background": "light"}),
            S("related_content", {"heading": "More work like this", "source": "related_then_category", "limit": 3}),
            S("cta", {"heading": "Facing a similar challenge?", "primary_label": "Discuss Your Business Requirements"}),
        )
    return _cfg(
        S("page_header", {"show_breadcrumbs": True}),
        S("featured_image", {}),
        S("main_content", {}),
        S("custom_fields", {"fields": [], "enabled": False}),
        S("related_content", {"limit": 3}),
        S("cta", {}),
    )


def listing_config(slug=""):
    sidebar = slug in ("blogs", "resources", "business-insights")
    return _cfg(
        S("page_header", {"show_breadcrumbs": True}),
        S("category_nav", {"enabled": sidebar, "placement": "sidebar"}),
        S("listing", {"columns": "2" if sidebar else "3", "show_date": slug in ("blogs", "business-insights", "resources"),
                      "card_style": "profile" if slug == "team-members" else ("icon" if slug in ("services", "industries") else "standard")}),
        S("cta", {}),
    )


def landing_config(slug=""):
    return _cfg(
        S("page_header", {"show_breadcrumbs": True}),
        S("category_nav", {"placement": "sidebar"}),
        S("featured_content", {"limit": 2, "columns": "2"}),
        S("subcategory_cards", {"columns": "2"}),
        S("newsletter", {}),
    )


def page_config():
    return _cfg(
        S("page_header", {"show_breadcrumbs": True}),
        S("featured_image", {}),
        S("main_content", {}),
        S("cta", {}),
    )


def homepage_config():
    return _cfg(
        S("hero", {"heading": "Replace operational chaos with systems that scale", "use_subject_title": False,
                   "description": "CRM, automation and AI consulting for leadership teams that need visibility, accountability and growth.",
                   "badge": "Business systems consulting",
                   "trust_items": [{"text": "Implementation-led"}, {"text": "Fixed-scope engagements"}, {"text": "Post-launch support"}]}),
        S("statistics", {"items": [], "enabled": False, "background": "white", "spacing": "md"}),
        S("content_grid", {"heading": "What we help with", "subtitle": "Services", "content_type": "services", "limit": 6, "sort": "position",
                           "card_style": "icon", "show_date": False, "show_category": False, "align": "center", "view_all_label": "Explore all services"}),
        S("features", {"heading": "Common challenges we solve", "subtitle": "Challenges and solutions", "background": "light", "columns": "3",
                       "items": [
                           {"icon": "diagram-3", "title": "Disconnected tools", "text": "Sales, operations and finance work in separate systems. We connect them so data is entered once and trusted everywhere."},
                           {"icon": "eye", "title": "No pipeline visibility", "text": "Forecasts rely on spreadsheets. We design CRM processes and dashboards leaders can act on."},
                           {"icon": "lightning-charge", "title": "Manual, repetitive work", "text": "Teams lose hours to copy-paste tasks. We automate approvals, follow-ups and reporting."},
                       ]}),
        S("content_grid", {"heading": "Industries we serve", "content_type": "industries", "limit": 6, "sort": "position", "card_style": "compact",
                           "columns": "3", "show_date": False, "show_category": False, "show_excerpt": True}),
        S("benefits", {"heading": "Why leadership teams choose us", "columns": "2", "style": "list",
                       "items": [
                           {"icon": "check2-circle", "title": "Outcome first", "text": "Every engagement starts from the business result, not the software."},
                           {"icon": "check2-circle", "title": "Clear scope", "text": "Defined deliverables, assumptions and exclusions before work starts."},
                           {"icon": "check2-circle", "title": "Practitioners", "text": "The people who scope your project are the people who build it."},
                           {"icon": "check2-circle", "title": "Built to be owned", "text": "Documentation and training so your team runs the system confidently."},
                       ]}),
        S("process", {"heading": "Our approach", "background": "light", "items": [
            {"title": "Discover", "text": "Map current processes, systems and goals with your stakeholders."},
            {"title": "Design", "text": "Agree the target process, data model and success measures."},
            {"title": "Build", "text": "Configure, automate and integrate in short, reviewable iterations."},
            {"title": "Launch and support", "text": "Migrate data, train users and refine after go-live."},
        ]}),
        S("content_grid", {"heading": "Featured projects and case studies", "content_type": "case-studies", "limit": 3, "sort": "featured",
                           "view_all_label": "Explore our case studies"}),
        S("testimonials", {"heading": "What clients say", "limit": 3}),
        S("content_grid", {"heading": "Business insights", "subtitle": "Latest articles", "content_type": "blogs", "limit": 3, "show_date": True,
                           "background": "light"}),
        S("lead_magnet", {"heading": "Free resource"}),
        S("contact_form", {"heading": "Book a free consultation", "lead_form": "consultation-request",
                           "description": "Tell us where things stand. We will reply within one business day with next steps."}),
    )


def fallback_config(kind, content_type_slug=""):
    builders = {"detail": detail_config, "listing": listing_config, "category_landing": landing_config}
    if kind in builders:
        return validate_config(builders[kind](content_type_slug), kind, None)
    if kind == "homepage":
        return validate_config(homepage_config(), "homepage")
    return validate_config(page_config(), "page")

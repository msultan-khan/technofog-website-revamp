# Dynamic Business Website and Lead Generation CMS: Architecture

Status: fully implemented. All modules described here are built, integrated and tested (see VERIFICATION_REPORT.md).

Stack: Python 3.12+, Django 5.2 LTS (supported until April 2028), Bootstrap 5.3, vanilla JavaScript, Bootstrap Icons, Chart.js (Phase 6). SQLite for development, PostgreSQL 14+ for production.

---

## 1. System architecture

### 1.1 Shape of the system

One server-rendered Django project with two surfaces that share a single rendering engine:

```
                    +----------------------------------------------+
  Visitor  ───────► |  Public website (frontend URL namespace)     |
                    |  URL resolver -> Rendering engine -> HTML     |
                    +-------------------┬--------------------------+
                                        │ same engine, draft config
                    +-------------------▼--------------------------+
  Staff    ───────► |  Custom CMS dashboard (/dashboard/)           |
                    |  CRUD views, template builder, preview, leads |
                    +-------------------┬--------------------------+
                                        │
                    +-------------------▼--------------------------+
                    |  Django ORM: stable core models +             |
                    |  database-configurable definitions (JSON)     |
                    +----------------------------------------------+
                    |  SQLite (dev) / PostgreSQL (prod), media disk |
                    +----------------------------------------------+
```

The Django admin (/django-admin/) is kept for emergency superuser access only. It is not the CMS and staff roles never use it.

### 1.2 The core architectural rule

The brief asks for everything to be configurable but forbids runtime model generation. The design splits data into two layers:

1. Stable models for things whose shape never changes: users, categories, tags, content items, pages, templates, menus, leads, media, SEO, analytics.
2. Database-configurable definitions for things whose shape varies: which extra fields a content type has, which sections a template has, how each section is configured. These are stored as validated JSON against a fixed schema registry in Python.

Nothing that executes is stored in the database. Sections are chosen from a registry of known section types, each with its own config schema and its own Django partial template. Admins configure; they never write HTML or JavaScript.

### 1.3 Request flow (public)

```
GET /blogs/zoho-crm/
  1. Django URLconf: fixed routes (/dashboard/, /accounts/, /leads/submit/, /sitemap.xml, ...) are matched first.
  2. Catch-all frontend resolver receives the path.
  3. First segment matched against ContentTypeDefinition.url_slug ("blogs").
     - No match: try DynamicPage by full path ("about-us", "services/consulting").
  4. Remaining segments resolved within that type:
     - Category path (zoho-crm, or parent/child) -> category landing or listing template.
     - Else item slug -> detail template.
  5. TemplateAssignment gives the PageTemplate; its published_config is loaded.
  6. Rendering engine builds context per section and renders partials.
  7. Response with SEO head, breadcrumbs, JSON-LD, correct status code (404 when nothing resolves).
```

---

## 2. Database ERD and model relationships

```mermaid
erDiagram
    CustomUser ||--|| UserProfile : has
    CustomUser }o--o{ Group : "roles"
    Group }o--o{ Permission : grants

    ContentTypeDefinition ||--o{ ContentFieldDefinition : defines
    ContentTypeDefinition ||--o{ ContentItem : contains
    ContentTypeDefinition ||--o{ Category : scopes
    ContentItem }o--o{ Category : "ContentCategory"
    ContentItem }o--o{ Tag : tagged
    ContentItem }o--o{ ContentItem : related
    ContentItem ||--o{ ContentRevision : versions
    ContentItem }o--|| CustomUser : author
    ContentItem }o--o| CustomUser : "assigned_editor"
    ContentItem }o--o| MediaAsset : featured_image
    Category }o--o| Category : parent

    PageTemplate ||--o{ TemplateRevision : "published versions"
    PageTemplate ||--o{ TemplateAssignment : "assigned via"
    TemplateAssignment }o--o| ContentTypeDefinition : "listing/detail for"
    TemplateAssignment }o--o| Category : "landing for"
    DynamicPage }o--|| PageTemplate : uses
    DynamicPage }o--o| DynamicPage : parent
    DynamicPage ||--o{ PageRevision : versions

    NavigationMenu ||--o{ NavigationItem : holds
    NavigationItem }o--o| NavigationItem : parent
    NavigationItem }o--o| DynamicPage : "links to"
    NavigationItem }o--o| Category : "links to"

    LeadForm ||--o{ LeadFormField : has
    LeadForm ||--o{ Lead : receives
    Lead ||--o{ LeadNote : has
    Lead ||--o{ LeadAssignment : "assignment history"
    Lead }o--o| CustomUser : assigned_to
    LeadMagnet }o--|| LeadForm : "gated by"
    LeadMagnet }o--o| MediaAsset : file
    LeadMagnet ||--o{ LeadMagnetSubmission : records
    LeadMagnetSubmission }o--|| Lead : "creates"

    SEOData }o--|| DjangoContentType : "generic FK to any page/item"
    PageView }o--o| ContentItem : "optional"
    ConversionEvent }o--o| Lead : "optional"
```

### 2.1 Model notes by app

accounts (Phase 1, built)
CustomUser: email is the login identifier; first/last name; is_active; is_staff (dashboard access). UserProfile: job title, phone, bio, avatar, created automatically by signal. Roles are Django Groups. Granular permissions are Django Permissions.

cms (Phase 2)
ContentTypeDefinition: name, singular, plural, url_slug (unique, checked against reserved paths), icon, description, feature flags (supports_featured_image, categories, subcategories, tags, author, publish_date, seo, comments), is_system (the ten seeded types cannot be deleted), show_in_admin_nav, is_public, position.
ContentFieldDefinition: content_type FK, key (slug, unique per type), label, field_type (from a fixed list: text, textarea, rich_text, number, date, url, email, boolean, select, multi_select, image, file, list_of_text, key_value_list, content_reference), required, help_text, choices (JSON), position, show_in_listing.
ContentItem: content_type FK, core columns every type needs (title, subtitle, slug, summary, body, featured_image FK, cover_image FK, author FK, assigned_editor FK, status, is_featured, published_at, created_by, updated_by, approved_by, timestamps), data JSONField for type-specific fields, related_items M2M to self. Unique constraint (content_type, slug). Indexes on (content_type, status, published_at).
ContentRevision: item FK, snapshot JSON, created_by, created_at, note.

categories (Phase 2)
Category: content_type FK, parent FK to self, name, slug, path (materialised, for example "zoho-crm/sub"), depth, description, icon, banner FK, position, show_in_nav, is_active, landing template FK. Unique constraint (content_type, path).
ContentCategory: explicit through table (item, category, is_primary).
Tag: name, slug unique.

templates_manager (Phase 3)
PageTemplate: name, slug, kind (listing, detail, category_landing, page, homepage), content_type FK (nullable for page templates), draft_config JSON, published_config JSON, published_at, published_by, version.
TemplateSection is not a separate table per instance. Sections live inside the config JSON as an ordered list: {id, type, enabled, settings, bindings}. A Python SectionRegistry defines each type's allowed settings and bindings and validates every save. This keeps ordering, draft/publish and revision snapshots atomic. The brief lists TemplateSection as a model; it exists as a registry class plus JSON entries rather than rows, for the reasons in Risk R3.
TemplateAssignment: template FK, content_type FK or category FK, role (listing, detail, landing). Unique per target and role.
TemplateRevision: template FK, version number, config snapshot, published_by, published_at. Enables rollback.

pages (Phase 4)
DynamicPage: title, slug, full_path (computed from parent chain, unique), subtitle, featured_image FK, template FK, sections JSON (page-level overrides and content blocks), status, show_in_nav, position, parent FK, is_homepage (only one allowed, enforced by partial unique constraint).
PageRevision: snapshot history.

navigation (Phase 6)
NavigationMenu: name, location (header, footer, sidebar, utility), is_active.
NavigationItem: menu FK, parent FK, label, link_type (page, category, content_type, content_item, url, cta), FKs per link type, external_url, position, is_visible, open_in_new_tab, icon (validated against Bootstrap Icons name pattern), is_button.

leads (Phase 5)
LeadForm: name, slug, purpose (general, consultation, zoho_crm, mentorship, project, service, assessment, website_audit, lead_magnet), success_message, redirect page, consent text, notify emails, is_active.
LeadFormField: form FK, key, label, field_type, required, choices, position, maps_to (name, email, phone, company, designation, service, message, or none).
Lead: form FK, core columns (name, email, phone, company, designation, inquiry_type, interested_service, message), extra JSON, source_path, source_content FK, UTM fields, status (New, Contacted, Qualified, Proposal Sent, Converted, Lost), assigned_to FK, consent_given, consent_text snapshot, ip_hash, user_agent, timestamps.
LeadNote: lead FK, author FK, body, follow_up_at.
LeadAssignment: lead FK, assigned_to, assigned_by, assigned_at (audit trail).

lead_magnets (Phase 5)
LeadMagnet: title, slug, landing page config, form FK, file FK, success message, thank-you page, is_active.
LeadMagnetSubmission: magnet FK, lead FK, download_token (signed, expiring), downloaded_at, download_count.

media_library (Phase 6)
MediaAsset: file, original_name, title, alt_text, description, kind (image, document), mime_type, size, width, height, thumbnail fields, uploaded_by, timestamps. Usage tracking via FKs from content.

seo (Phase 6)
SEOData: generic FK to any page or item, seo_title, meta_description, canonical_url, robots (index/noindex, follow/nofollow), og_title, og_description, og_image FK. SiteSEOSettings singleton for robots.txt body and defaults.

analytics (Phase 6)
PageView: path, content FK (nullable), referrer domain only, date, session hash (daily rotating salt, no raw IP stored). ConversionEvent: kind (form_submit, lead_magnet_download, cta_click), lead FK, path, created_at.

core (Phase 1, built)
Shared utilities: reserved slug list, base model mixins (timestamps, author tracking), SitePermission anchor model that owns cross-cutting permissions, error handlers, health check.

---

## 3. Django application structure

```
leadcms/
  manage.py
  config/                    project package
    settings/
      base.py                shared settings, environment driven
      development.py         DEBUG on, console email
      production.py          security headers, HTTPS, PostgreSQL required
      test.py                fast hashing, in-memory DB
    urls.py
    wsgi.py / asgi.py
  apps/
    core/          mixins, reserved slugs, permission anchor, errors, health
    accounts/      user model, auth views, user and role management, role seeding
    dashboard/     dashboard shell, permission-aware sidebar registry, home
    cms/           content type builder, field definitions, content items, workflow
    content/       public listing/detail views and URL resolver for content types
    categories/    hierarchical categories, tags
    templates_manager/  section registry, template editor, preview, publish
    pages/         dynamic pages, homepage builder
    navigation/    menus and items
    leads/         forms, submissions, pipeline, notes, assignment
    lead_magnets/  gated resources and download tokens
    media_library/ uploads, thumbnails, picker
    seo/           SEO data, sitemap, robots.txt, JSON-LD
    analytics/     page views, conversions, charts
  templates/
    base_dashboard.html
    dashboard/ ...           admin UI
    registration/ ...        login, password reset
    frontend/
      base.html, home.html, dynamic_page.html, listing.html, detail.html, categories.html
      sections/  hero.html, page_header.html, rich_text.html, image_text.html, cards.html,
                 statistics.html, testimonials.html, faq.html, cta.html, author.html,
                 related_content.html, contact_form.html, newsletter.html, social_share.html ...
    errors/ 400.html 403.html 404.html 500.html
  static/  css/ js/ img/
  docs/    ARCHITECTURE.md, INSTALL.md, PHASE_1_REPORT.md
  requirements/ base.txt, production.txt
```

The cms app owns the definitions and the authoring side; the content app owns the public side of content types. This keeps the authoring workflow and the public resolver separately testable while sharing one model set.

---

## 4. How the CMS, type builder, template builder and rendering engine fit together

### 4.1 Content type builder

An admin creates "Whitepapers": a ContentTypeDefinition row plus ContentFieldDefinition rows (for example "page_count: number", "download_file: file"). No migration runs. Consequences:

1. Dashboard sidebar: the sidebar registry reads ContentTypeDefinition where show_in_admin_nav is true and lists it under Content Management. Access is still checked per permission.
2. Authoring form: a form factory builds a Django Form at request time from core fields (filtered by the type's feature flags) plus one form field per field definition. Validation of the data JSON happens server side against the definitions.
3. Public site: if is_public, /whitepapers/ resolves. Default templates (listing, detail) are cloned from a starter template on creation so the type renders immediately.

Permissions on dynamic types: Django permissions are per model, and all types share ContentItem. Per-type permissions are created as real Permission rows on the ContentItem content type with codenames like add_item_whitepapers, publish_item_whitepapers, generated when a type is created. Roles can then be granted per type through the same role editor built in Phase 1.

### 4.2 Template builder

A PageTemplate holds draft_config and published_config. Each is:

```json
{
  "schema_version": 1,
  "sections": [
    {"id": "s1", "type": "page_header", "enabled": true,
     "settings": {"align": "left", "background": "light", "spacing": "lg"},
     "bindings": {
       "title":    {"source": "item.title",    "element": "h1", "visible": true},
       "subtitle": {"source": "item.subtitle", "element": "h2", "visible": true}
     }},
    {"id": "s2", "type": "publication_info", "enabled": true,
     "settings": {"show_author": true, "show_published": true, "show_updated": false,
                  "show_reading_time": true, "show_categories": true, "show_tags": true}},
    {"id": "s3", "type": "rich_text", "enabled": true, "bindings": {"body": {"source": "item.body"}}},
    {"id": "s4", "type": "related_content", "enabled": true,
     "settings": {"source": "related_or_same_category", "limit": 4, "heading": "Related articles",
                  "heading_element": "h2"}},
    {"id": "s5", "type": "comments", "enabled": false}
  ]
}
```

Editor workflow: open template, change settings in a form panel, drag to reorder (SortableJS-free vanilla drag handles or up/down buttons), pick a sample record, click Preview. Preview posts the draft config to a staff-only endpoint that renders it with the real engine inside an iframe. Save Draft writes draft_config. Publish copies draft to published_config, increments version and writes a TemplateRevision. Public pages read only published_config, so Scenarios 3, 4 and 10 hold by construction.

### 4.3 Rendering engine

```
render(request, target, template, config):
    ctx = base_context(target)              # item or page or category, SEO, breadcrumbs
    sections = []
    for s in config.sections where enabled:
        spec = SectionRegistry[s.type]      # unknown types are skipped and logged
        data = spec.build_context(target, s.settings, s.bindings)  # resolves bindings
        sections.append((spec.partial, data))
    enforce_single_h1(sections)             # see Risk R5
    return render("frontend/{layout}.html", ctx + sections)
```

Binding sources are whitelisted paths ("item.title", "item.data.page_count", "category.description"), never arbitrary attribute access, so a binding cannot reach item.author.password or call methods.

One template renders every record assigned to it. Changing the template changes every record on the next request (Scenario 4). Rendered output can be cached per (path, template version, item updated_at) with the cache key changing automatically on publish.

---

## 5. Technical risks, brief conflicts and decisions

Items marked DECISION NEEDED are the only ones that need a business answer. Everything else has a chosen solution.

R1. Category and item slugs share one URL level. The brief uses /blogs/zoho-crm/ for a subcategory and /blogs/how-to-automate-business-processes/ for a blog. Both sit in the same position, so a category and a post with the same slug would collide.
Decision: one slug namespace per content type. Saving a category or item validates against both tables in that type. Resolver tries category path first, then item.

R2. Root-level pages vs system routes. /about-us/ and /dashboard/ share the root.
Decision: a reserved list (dashboard, accounts, login, logout, admin, django-admin, static, media, api, sitemap.xml, robots.txt, leads, resources-download, search, preview, health) plus every ContentTypeDefinition.url_slug. Page slugs and type slugs are validated against both, in both directions. Implemented in core.reserved in Phase 1.

R3. Template sections as rows vs JSON. The brief lists TemplateSection as a model and also asks for JSONField configuration.
Decision: section types are a code registry; section instances are entries in the template JSON. Rows would make draft vs published, reordering and revision snapshots multi-row transactions with partial-failure risk. JSON is validated on every save against the registry schema, so it is structured, not free-form.

R4. Flexible fields: JSON column vs EAV table (ContentFieldValue).
Decision: core fields as real columns, type-specific fields in ContentItem.data (JSON), validated against ContentFieldDefinition. EAV makes every detail page a join per field and complicates revisions. Trade-off: filtering or sorting on a custom field is slower. If a custom field becomes a frequent filter, it is promoted to a real column through a normal migration. Renaming or deleting a field definition keeps old data in place (soft delete) so nothing is lost silently.

R5. One H1 per page while headings are configurable.
Decision: the template editor blocks publishing when more than one enabled binding is set to H1, or when none is (warning only). The renderer also downgrades any extra H1 to H2 at render time as a safety net.

R6. Unlimited category depth.
Decision: adjacency list (parent FK) plus materialised path and depth columns, recalculated on save for the subtree. No django-mptt or treebeard dependency. A depth limit of 5 is configurable to keep URLs and navigation usable.

R7. Rich text security.
Decision: a client-side editor loaded from a pinned CDN version (Quill 2 or TinyMCE community, chosen in Phase 2) plus server-side sanitisation with nh3 (Rust-backed, the maintained successor to bleach) using an allow-list of tags and attributes. Sanitised on save and the output is marked safe only after sanitisation. Editors cannot add script, style, iframe (except an allow-listed YouTube/Vimeo embed host list) or on* attributes.

R8. Object-level permissions (Editor edits assigned content, Author edits own content).
Decision: model permissions decide what a role may do; a small policy module decides which objects (author == user, assigned_editor == user, or has change_any). Enforced in querysets and in every view, not only in templates. No django-guardian.

R9. "Django REST Framework where required for real-time effects."
DRF does not provide real-time behaviour; it is a REST toolkit. The interactions in the brief (live preview, drag reorder, lead status change, media picker) are covered by plain Django JSON views with CSRF. Decision: DRF is not added unless a later phase needs a public API. This avoids a dependency the brief otherwise asks us to avoid.

R10. Comments. DECIDED by the client: visitors can post comments on blog posts and read approved comments. Implemented as a first-party Comment model with moderation (on by default, switchable in Website Settings), staff replies, honeypot, timing check, rate limit and a two-link limit. Email addresses are never displayed.

R11. Consultation booking. DECIDED: no third-party scheduler. The Consultation page uses a lead form with preferred date and time; the team confirms by email.

R12. CRM hand-off. DECIDED by the client: no Zoho or other CRM integration. Leads are stored and managed in the dashboard, with email notifications and CSV export.

R13. Template versioning and field drift. Bindings to deleted fields render nothing; field definitions can be deactivated (data kept) rather than deleted. Every publish writes a TemplateRevision; any version can be loaded back into the draft.

R14. Preview must not leak drafts. Preview endpoints require dashboard access plus record permissions, send X-Robots-Tag: noindex and Cache-Control: no-store, and show a preview banner.

R15. Spam on public forms. CSRF, honeypot field, signed minimum-fill-time token, per-visitor hourly rate limit (cache based), server-side validation. No third-party CAPTCHA.

R16. Multilingual. Not requested. Interface strings use Django i18n; content is single-language.

R17. Delivery. Built as one complete, integrated project at the client's direction.

Implementation notes (deviations from the brief's suggested model list, for maintainability):
1. SEOData: implemented as an SEO field set on each record (pages, content items, categories, content types, lead magnets) instead of a generic table, so SEO is edited on the same screen as the content and cannot drift out of sync.
2. TemplateSection: section types are a Python registry; section instances live in the template's JSON configuration (R3).
3. TemplateAssignment: assignment is by foreign keys (content type listing/detail/landing template, category override, record override, page template), which the database can enforce.
4. ContentFieldValue: not needed; custom values are stored in ContentItem.data and validated against field definitions (R4).
5. Per-content-type permissions: roles use model permissions on content items plus object-level rules (author, assigned editor, manage-all, publish). Per-type permission rows are a possible extension.

## 6. Module map

| Brief module | Implemented in |
|---|---|
| accounts, roles, permissions | apps/accounts (users, roles UI, escalation rules) |
| dashboard | apps/dashboard (layout, permission-aware sidebar, home metrics, generic CRUD) |
| cms, content types, fields, workflow, revisions, comments | apps/cms |
| categories, tags | apps/categories |
| template builder, section registry, rendering engine | apps/templates_manager (sections.py, engine.py, builder views) and static/js/builder.js |
| pages, homepage builder | apps/pages |
| public URL resolver, search | apps/content |
| navigation | apps/navigation |
| leads, lead forms | apps/leads |
| lead magnets, gated downloads | apps/lead_magnets |
| media library | apps/media_library |
| SEO, sitemap, robots, JSON-LD | apps/seo |
| analytics | apps/analytics |
| website settings, sanitiser, anti-spam, seed | apps/core |

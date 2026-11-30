# Project Documentation

## 1. Overview

A server-rendered Django 5.2 LTS application with two interfaces:

1. Public website: homepage, pages, content listings and detail pages, category landing pages, search, lead forms, gated resources and blog comments. Everything is rendered from database records through templates made of configurable sections.
2. CMS dashboard at /dashboard/: a custom Bootstrap 5 admin (not the Django admin) for content, structure, layout, leads, media, SEO, analytics, users and settings. Every screen and action checks permissions on the server.

Stack: Python 3.12+, Django 5.2, Bootstrap 5.3, Bootstrap Icons, vanilla JavaScript, Quill 2 (rich text), Chart.js 4, Pillow, nh3. SQLite for development; PostgreSQL for production. No React/Vue, no Django REST Framework (plain JSON views cover the builder, media picker and AJAX forms), no Node build step.

Architecture details and design decisions: ARCHITECTURE.md.

## 2. How the CMS works

### 2.1 Content types and records
- Ten system types are created by `seed_site`: Blogs, Projects, Services, Case Studies, Resources, Industries, Testimonials, Team Members, FAQs, Business Insights.
- Dashboard > Content Types > New content type creates more (for example Whitepapers). Choose names, URL slug, icon, which built-in features apply (images, body, categories, subcategories, tags, author, publish date, SEO, comments, related records) and add custom fields (text, long text, rich text, number, date, URL, email, yes/no, single and multiple choice, list, label/value pairs, image, file).
- Saving a new type creates its listing, detail and (when categories are on) category landing templates and adds it to the sidebar. No code or migration is involved.
- Every record has title, subtitle, slug, short description, main content, featured and cover image, author, assigned editor, categories, tags, related records, featured flag, manual position, status, publish date (future dates schedule), optional template override and full SEO fields.
- Workflow: Draft, Pending review, Published, Archived. Every save writes a revision; any revision can be restored.

### 2.2 Categories
- Hierarchical (up to 5 levels by default) per content type, with icon, description, card image, banner, position, menu visibility, active flag, optional template and SEO.
- URL rules: /blogs/ shows top-level categories as cards with up to four records each and a View all link; /blogs/zoho-crm/ shows its subcategories as cards, or its records as a paginated grid if it has none. Records live at /blogs/<slug>/. Category and record slugs are validated so they cannot clash.

### 2.3 Templates and sections
- A template is an ordered list of sections. 29 section types are available: Hero, Page header, Breadcrumbs, Featured image, Introduction, Main content (with optional table of contents), Text block, Image and text, Custom fields, Features, Benefits, Process, Statistics, Testimonials, Related content, Author, Publication information, FAQs, Call to action, Contact form, Newsletter, Social sharing, Comments, Content grid, Record listing, Subcategory cards, Featured content, Category navigation, Lead magnet offer.
- Each section has its own settings plus common ones: heading, subtitle, description, heading element (H1 to H6, paragraph, hidden), alignment, background, spacing, width, device visibility, anchor, and placement (main column or left sidebar) where it makes sense.
- The Page header section binds slots to record fields: for each of Title, Subtitle and Description choose the source field, the HTML element and visibility.
- Template Builder: Sections panel (add, enable or disable, drag or move, remove), Settings panel, live Preview panel with a sample-record picker. Save draft keeps changes private; Publish makes them live for every page or record using the template and records a version. History lets you load any earlier version back into the draft.
- SEO rule: only one H1 per page. The builder warns; the renderer turns extra H1s into H2s and adds a hidden H1 if none is configured.
- Template selection order for a record: record override, then the content type's template, then the default for that kind.

### 2.4 Pages and homepage
- Pages have title, slug, parent (nested URLs), subtitle, short description, main content, featured image, template, publishing, menu visibility, position and SEO.
- "Custom sections" lets a page have its own section layout instead of the template's. The homepage always uses custom sections: Dashboard > Homepage Builder.
- Reserved URLs (dashboard, accounts, admin, api, leads, search, sitemap.xml, robots.txt and others) and content type slugs cannot be used as page slugs.

### 2.5 Navigation
Menus for the header, footer, footer legal links, utility bar and sidebar. Items link to a page, content type, category, record or URL; can nest one level; can open in a new tab; can show an icon or a button style. A content type or category item can list its visible categories automatically. Items whose target is unpublished are hidden.

### 2.6 Leads
- Lead forms: purpose, title, intro, submit label, success message, optional thank-you redirect, consent checkbox text, notification emails, and fields (type, label, key, required, width, placeholder, help, choices, and which standard lead column it maps to).
- Seeded forms: General inquiry, Request a consultation (with preferred date and time), Zoho CRM consultation, Business mentorship, Project inquiry, Service inquiry, Free business assessment, Website audit, Lead magnet download, Free Zoho CRM audit, Newsletter.
- Submissions are stored with source page, source record, referrer and UTM values, consent and a hashed visitor identifier. Notification email goes to the form's list or the site-wide list.
- Dashboard > Lead Management: status pipeline (New, Contacted, Qualified, Proposal Sent, Converted, Lost), assignment with history and email to the assignee, follow-up dates, internal notes, search, filters (status, inquiry type, assignee, date range, follow-ups due), sorting, CSV export.
- Protection: CSRF, honeypot, signed minimum-fill-time token, hourly rate limit per visitor, server-side validation. Works with and without JavaScript.

### 2.7 Lead magnets
Landing page at /resources-download/<slug>/ with summary, benefits, cover image and form. After submission the visitor gets a download button and (optionally) an email with a signed link that expires after a set number of hours and downloads. Files are stored outside the public media folder. Offers without a file (for example a free audit) work as gated request forms.

### 2.8 Comments
Enabled per content type (on for Blogs) and per record. Visitors post name, email and comment; replies to approved comments are supported. Moderation is on by default (Website Settings). Dashboard > Comments: approve, reject, mark spam, delete, publish a staff reply.

### 2.9 Media library
Upload images (JPG, PNG, GIF, WebP) and documents (PDF, Word, Excel, PowerPoint, TXT, CSV); SVG is rejected because it can contain scripts. Images are verified as real images and get a WebP thumbnail. Edit title, alt text and description, rename the stored file, replace the file in place (every page using it updates), see where it is used, delete. The same library opens as a picker in record forms, the rich text editor and the template builder.

### 2.10 SEO
Per record: SEO title, meta description, canonical URL, robots, Open Graph title, description and image. Site-wide: title suffix, default description and social image, robots.txt content, a staging switch that blocks indexing, Organization details, sitemap options. Output: canonical tags, Open Graph and Twitter tags, breadcrumbs, JSON-LD (Organization and WebSite on the homepage; BreadcrumbList; BlogPosting or Article; Service; FAQPage), /sitemap.xml, /robots.txt, correct 404, 410 and 503 codes, clean URLs.

### 2.11 Analytics
First-party and cookie-free: page views, unique visitors (daily-rotating hash, no IP stored), landing pages, referring sites, popular content, form submissions, lead magnet sign-ups and downloads, comments. Staff visits and known bots are excluded. Optional Google Analytics 4: enter only the measurement ID in Website Settings. Dashboard home shows content totals, lead totals by status, conversion rate, leads per day, recent inquiries and recent content updates.

### 2.12 Users, roles and permissions

| Role | Can do |
|---|---|
| Super Administrator | Everything, including users, roles, settings, templates and content types. Permissions cannot be reduced. |
| Administrator | Content, pages, categories, navigation, media, SEO, leads, lead forms and magnets, comments, analytics. Templates and settings can be granted. |
| Content Manager | Create, edit and publish pages and all content; categories; media; comments. |
| Editor | Edit content assigned to them and submit it for review. Cannot publish. |
| Author | Create and manage their own content, submit for review. Cannot touch others' content or publish. |
| Sales / Lead Manager | See and update only leads assigned to them; add notes and follow-ups. |

- Roles are editable in Roles & Permissions; custom roles can be created. Removals are respected when new versions add default permissions.
- Rules enforced on the server: users without publishing rights cannot change live content; Editors only open assigned records; Authors only their own; nobody can grant permissions they do not hold or assign Super Administrator unless they are one; the last Super Administrator cannot be removed or deactivated.

## 3. Admin quick guide

1. Website Settings: site name, logo, colours, font, contact details, social links, header button, footer text, comments, lead notification emails, analytics, maintenance mode.
2. Pages: edit About, Contact, legal pages. Homepage Builder for the homepage sections.
3. Content > Services, Blogs and the other types: add records, set categories, publish.
4. Template Builder: change how listings and detail pages look for every record at once.
5. Navigation: adjust header and footer menus.
6. Lead Forms and Lead Magnets: adjust fields and offers; Lead Management to work the pipeline.
7. SEO Settings: title suffix, social image, robots.txt; turn indexing off on staging.

## 4. Environment variables

| Variable | Purpose | Default |
|---|---|---|
| DJANGO_SECRET_KEY | Required in production | none |
| DJANGO_DEBUG | Development only | True in development settings |
| DJANGO_ALLOWED_HOSTS | Comma-separated host names | localhost,127.0.0.1 |
| DJANGO_CSRF_TRUSTED_ORIGINS | https origins for forms | empty |
| SITE_NAME | Fallback name before Website Settings is saved | Business Website |
| SITE_URL | Public base URL (canonical links, sitemap, emails) | http://localhost:8000 |
| DATABASE_URL | sqlite:///db.sqlite3 or postgres://user:pass@host:5432/name | sqlite |
| DB_CONN_MAX_AGE | PostgreSQL persistent connections (seconds) | 60 |
| CACHE_BACKEND / CACHE_LOCATION | Use DatabaseCache or Redis in production | LocMemCache |
| LOGIN_MAX_FAILURES / LOGIN_LOCKOUT_SECONDS | Sign-in lockout | 5 / 900 |
| EMAIL_BACKEND, EMAIL_HOST, EMAIL_PORT, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, EMAIL_USE_TLS, DEFAULT_FROM_EMAIL | Outgoing email | console backend |
| MEDIA_DIR / PRIVATE_MEDIA_DIR | Public uploads / protected lead magnet files | media / private_media |
| MEDIA_MAX_UPLOAD_MB | Upload size limit (lead magnet files: double) | 10 |
| CATEGORY_MAX_DEPTH | Category nesting limit | 5 |
| LEAD_RATE_LIMIT_PER_HOUR / COMMENT_RATE_LIMIT_PER_HOUR | Per-visitor limits | 10 / 5 |
| FORM_MIN_SECONDS | Minimum time before a form may be submitted | 3 |
| LANGUAGE_CODE / TIME_ZONE | Locale | en-us / UTC |
| LOG_LEVEL / LOG_FILE | Logging; LOG_FILE enables a rotating file | INFO / empty |
| SECURE_SSL_REDIRECT, SECURE_HSTS_SECONDS, SECURE_HSTS_INCLUDE_SUBDOMAINS | Production HTTPS | True, 30 days, False |
| DJANGO_BOOTSTRAP_PASSWORD | Only read by `bootstrap_admin --no-input` | empty |

## 5. External dependencies

- An SMTP service for lead notifications, password resets, lead magnet links and assignment emails. Without it, submissions are still stored; email failures are logged.
- PostgreSQL 14+ and HTTPS hosting for production.
- Optional: a Google Analytics 4 property.
- No other external services, APIs or CDNs are used. There is no Zoho or CRM integration, by decision.

## 6. Code map

    config/                 settings (base, development, production, test), URLs, WSGI/ASGI, env parsing
    apps/core/              site settings, SEO field mixin, workflow base, sanitiser, anti-spam, notifications, middleware, seed_site
    apps/accounts/          user model, auth, user and role management, role defaults
    apps/dashboard/         layout, sidebar, home, generic CRUD views
    apps/cms/               content types, fields, records, revisions, comments, permissions, record editor
    apps/categories/        categories and tags
    apps/templates_manager/ section registry (sections.py), renderer (engine.py), defaults, builder
    apps/pages/             pages and homepage builder
    apps/content/           public URL resolver, rendering pipeline, search
    apps/navigation/        menus and cached menu trees
    apps/leads/             lead forms, public submission, pipeline
    apps/lead_magnets/      gated resources and signed downloads
    apps/media_library/     uploads, thumbnails, picker API
    apps/seo/               SEO settings, metadata and JSON-LD, sitemap, robots
    apps/analytics/         page views, conversions, reports
    templates/frontend/     public layout, 25 section partials, pages
    templates/dashboard/    CMS screens
    static/js/              site.js (public), dashboard.js, builder.js, charts.js

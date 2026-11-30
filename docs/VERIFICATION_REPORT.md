# Final Verification Report

Date: 7 November 2026. Scope: the complete application described in "Project: Dynamic Business Website & Lead Generation CMS", delivered as one integrated project, with the client's decisions: visitor comments on blogs, no Zoho or CRM integration.

## 1. What has been implemented

Every module in the brief is built and integrated: custom user model and authentication; six roles with a role and permission editor; a custom dashboard with a permission-aware sidebar; content type builder with configurable fields; generic content records with workflow, scheduling and revisions; hierarchical categories and tags; template builder with 29 section types, field bindings, heading-level control, visibility and layout settings, live preview, draft, publish and version history; one rendering engine for the site and previews; dynamic pages with nested URLs and per-page sections; homepage builder; navigation manager; lead forms, lead storage, pipeline, assignment, notes, follow-ups and CSV export; lead magnets with protected expiring downloads; moderated blog comments; media library with thumbnails, rename, replace and picker; SEO fields, sitemap, robots.txt and structured data; first-party analytics with Chart.js dashboards; website settings for branding, contact details and social links; maintenance mode; search; error pages.

Size: about 10,400 lines of Python, 2,200 lines of templates and 1,100 lines of CSS and JavaScript (excluding vendored libraries).

Brief items handled differently, with reasons in ARCHITECTURE.md section 5: SEO data is stored on each record rather than in a generic table; template sections live in validated JSON configured from a Python registry; template assignment uses foreign keys; custom field values use a validated JSON column instead of a value table; Django REST Framework is not used because plain JSON views cover the interactive parts.

## 2. What has been tested successfully

Automated tests: 125, all passing on SQLite and on PostgreSQL 16. Line coverage of project code: 88%.

The ten acceptance scenarios from the brief are automated tests and pass:

| # | Scenario | Result |
|---|---|---|
| 1 | Create a Whitepapers content type; it appears in the sidebar and on the website | Pass |
| 2 | Create a blog with title, subtitle, body, image, author, category and SEO; it appears publicly after publishing | Pass |
| 3 | Configure the blog detail template (title H1, subtitle H2, author and date visible, comments hidden, four related blogs) | Pass |
| 4 | Change the title to H2; every blog follows without editing any blog | Pass |
| 5 | Create blog categories and subcategories; they appear according to visibility settings | Pass |
| 6 | /blogs/ shows subcategory cards with at most four records; a category lists all records with pagination | Pass |
| 7 | Create a Business Mentorship page with a template and sections; it is live at its URL after publishing | Pass |
| 8 | Editor edits assigned content but cannot publish; Lead Manager manages assigned leads but cannot touch templates | Pass |
| 9 | A consultation request is stored, shown on the dashboard and assigned to a sales user | Pass |
| 10 | Templates, sections, bindings, categories and pages persist across sessions and cache resets | Pass |

Other automated coverage: HTML sanitisation (scripts, event handlers, javascript: links, foreign iframes removed); section configuration validation and coercion; binding sources limited to an allow-list; one-H1 enforcement; unpublished, scheduled and private-type records return 404; category and record slug clash prevention; reserved URLs; preview access and noindex; sitemap and robots output; search; analytics excluding staff and bots; maintenance mode; lead validation, honeypot, forged timestamp, rate limiting, CSRF, inactive forms, CSV formula-injection guard, notification email; comment moderation, staff replies, closed comments, link spam, email privacy; lead magnet sign-up, signed download, download counting, expiry (410) and private storage; media upload, thumbnail, rename, replace, rejection of SVG, fake images and executables; Author and Editor object-level rules; read-only live content for non-publishers; revision restore; menus hiding unpublished targets and listing categories automatically; template create, duplicate, protected delete and preview; website settings and SEO settings taking effect; category path changes cascading to subcategories; user and role management, escalation prevention, sign-in lockout, password reset.

Other checks run:
1. Migrations from an empty database on SQLite and PostgreSQL 16; `seed_site --demo` on both, and run twice to confirm it is idempotent.
2. Every public URL in the sitemap rendered: all return 200 with exactly one H1.
3. All 224 dashboard pages opened as Super Administrator: no errors. Every template preview rendered.
4. `manage.py check`: no issues. `check --deploy` with production settings: three expected warnings, explained in INSTALL.md.
5. Browser tests (headless Chromium): homepage, listings, blog, service, contact, lead magnet and 404 at desktop width; phone width (390 px) on ten key pages with no sideways scrolling after one fix; AJAX contact form success and inline errors; comment posting; dashboard home; template builder (select, change heading level, save draft with warning, publish, live preview); homepage builder with media picker; rich text editor creating and publishing a post that then appeared on the site; analytics and leads screens. No JavaScript errors.
6. Clean install from the ZIP following INSTALL.md (fresh virtual environment, migrate, seed, admin, tests, server start).

Problems found and fixed during verification: page header sections missing from the renderer registry; the rich text widget template; mobile overflow caused by wide grid gutters; empty data-driven sections leaving blank bands; SEO title suffix losing its leading space; a builder layout issue where clicking a section row could toggle its visibility; template versions created by the seed command not appearing in history.

## 3. Known limitations

1. Not tested here: real SMTP delivery (tested with Django's test mail backend), running behind a real HTTPS proxy and load balancer, multi-worker Gunicorn with a shared cache, and browsers other than Chromium (Safari, Firefox, Edge). Run these on staging before launch.
2. Rate limits and visitor hashing use REMOTE_ADDR. Behind a proxy, configure the real client IP (INSTALL.md section 5) or limits will be shared by all visitors.
3. Permissions are per model plus object rules, not per content type. A role cannot yet be limited to, say, Blogs only.
4. Filtering or sorting records by a custom field value is not offered in the dashboard (custom values are stored as JSON).
5. Images inserted inside rich text are referenced by URL. Renaming or replacing that file in the media library does not update those inline references (featured images and section images update automatically).
6. Single language only.
7. The template builder needs a desktop or tablet screen to work comfortably. The public site and the rest of the dashboard are responsive.
8. Analytics is intentionally simple and first-party. Use GA4 alongside it for campaign-level reporting.

## 4. External configuration still required

1. DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS, DJANGO_CSRF_TRUSTED_ORIGINS, SITE_URL.
2. DATABASE_URL for PostgreSQL.
3. SMTP settings and DEFAULT_FROM_EMAIL; lead notification emails in Website Settings.
4. CACHE_BACKEND set to the database cache (run `createcachetable`) or Redis.
5. Optional: GA4 measurement ID.

## 5. Before launch (content and production)

1. Replace seeded content that is placeholder by nature: the logo, contact details, social links, the homepage statistics section (disabled until real figures are added), and the draft "[Sample]" case studies, testimonial and team member. Publish real testimonials and case studies only with client approval.
2. Have the Privacy Policy and Terms reviewed by a legal adviser (they are marked for review).
3. Review the seeded service and industry descriptions so they match what the business actually delivers.
4. Set the SEO title suffix and default social image; leave "Allow indexing" off on staging and switch it on at launch.
5. Run `check --deploy`, confirm HTTPS, back up the database and the media and private_media folders on a schedule.
6. Test lead notifications end to end with the production SMTP account.

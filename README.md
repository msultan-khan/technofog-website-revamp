# Dynamic Business Website and Lead Generation CMS

A database-driven B2B website with a custom CMS dashboard, built with Django 5.2 LTS, Bootstrap 5 and vanilla JavaScript.
Administrators manage content types, categories, pages, templates and their sections, navigation, SEO, media, users and leads
without editing HTML or Python.

Quick start (development):

    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements/base.txt
    cp .env.example .env
    python manage.py migrate
    python manage.py seed_site --demo
    python manage.py bootstrap_admin --email you@example.com --first-name You
    python manage.py runserver

Website: http://127.0.0.1:8000/  Dashboard: http://127.0.0.1:8000/dashboard/

Tests: `python manage.py test --settings=config.settings.test` (125 tests, including the brief's ten acceptance scenarios).

Documentation:
1. docs/INSTALL.md: installation, PostgreSQL and production deployment, with commands.
2. docs/DOCUMENTATION.md: features, how the CMS works, admin guide, environment variables.
3. docs/ARCHITECTURE.md: architecture, data model, design decisions.
4. docs/VERIFICATION_REPORT.md: what was tested, results, known limitations and launch checklist.

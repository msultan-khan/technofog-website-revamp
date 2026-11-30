# Installation and Deployment Guide

## 1. Requirements

Python 3.12 or 3.13. PostgreSQL 14 or newer for production (SQLite is fine for development). A web server or proxy that terminates HTTPS (Nginx, Caddy, or a platform load balancer). No Node.js build step: Bootstrap 5.3.3, Bootstrap Icons 1.11.3 and the Inter font are vendored in static/vendor with their licences.

Python packages (pinned): Django 5.2.19, python-dotenv 1.1.1, whitenoise 6.9.0, Pillow 11.3.0 (image thumbnails), nh3 0.2.21 (HTML sanitisation). Production adds psycopg 3.2.10 and gunicorn 23.0.0. Quill 2.0.3 (rich text editor) and Chart.js 4.4.7 are vendored in static/vendor, so no CDN is needed.

## 2. Local development

    unzip leadcms.zip && cd leadcms
    python3 -m venv .venv
    source .venv/bin/activate            # Windows: .venv\Scripts\activate
    pip install -r requirements/base.txt
    cp .env.example .env                 # defaults work for local SQLite
    python manage.py migrate             # creates tables and the six default roles
    python manage.py seed_site --demo    # content types, templates, pages, menus, forms, starter content
    python manage.py bootstrap_admin --email you@example.com --first-name You
    python manage.py runserver

Dashboard: http://127.0.0.1:8000/dashboard/
Password reset emails print to the terminal in development.

Optional test accounts, one per role (only works with DEBUG on):

    python manage.py seed_demo_users --password 'Choose-A-Demo-Pass-1'

This creates super-administrator@example.com, administrator@example.com, content-manager@example.com, editor@example.com, author@example.com and lead-manager@example.com.

## 3. Tests

    python manage.py test --settings=config.settings.test

To run the same suite against PostgreSQL, point a copy of config/settings/test.py at a PostgreSQL database (the test runner creates and drops test_<name>).

## 4. PostgreSQL

    sudo -u postgres psql
    CREATE USER leadcms WITH PASSWORD 'CHANGE_ME';
    CREATE DATABASE leadcms OWNER leadcms;
    \q

In .env:

    DATABASE_URL=postgres://leadcms:CHANGE_ME@127.0.0.1:5432/leadcms

URL-encode special characters in the password (for example @ becomes %40).

## 5. Production deployment (Linux, Gunicorn, Nginx)

    # as the deploy user
    cd /srv/leadcms
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements/production.txt
    cp .env.example .env && chmod 600 .env
    # edit .env: DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS, DJANGO_CSRF_TRUSTED_ORIGINS, SITE_URL (https),
    # DATABASE_URL (postgres), EMAIL_* (SMTP), CACHE_BACKEND=django.core.cache.backends.db.DatabaseCache,
    # CACHE_LOCATION=leadcms_cache, DJANGO_DEBUG=False

    export DJANGO_SETTINGS_MODULE=config.settings.production
    python manage.py check --deploy
    python manage.py migrate
    python manage.py createcachetable
    python manage.py collectstatic --noinput
    python manage.py seed_site            # add --demo only if you want the sample articles and checklist
    python manage.py bootstrap_admin --email admin@yourdomain.com --first-name Admin

`check --deploy` reports three expected warnings: X_FRAME_OPTIONS is SAMEORIGIN (needed for the template builder preview iframe), and HSTS subdomains and preload are off until the domain owner confirms every subdomain is HTTPS-only.

Gunicorn systemd unit (/etc/systemd/system/leadcms.service):

    [Unit]
    Description=LeadCMS
    After=network.target

    [Service]
    User=leadcms
    WorkingDirectory=/srv/leadcms
    Environment=DJANGO_SETTINGS_MODULE=config.settings.production
    ExecStart=/srv/leadcms/.venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8001 --workers 3 --access-logfile -
    Restart=on-failure

    [Install]
    WantedBy=multi-user.target

Nginx server block (HTTPS certificate via certbot or your provider):

    server {
        listen 443 ssl http2;
        server_name www.example.com;
        client_max_body_size 12M;

        location /media/ { alias /srv/leadcms/media/; add_header X-Content-Type-Options nosniff; }
        # private_media/ (lead magnet files) must NOT be exposed. Downloads go through /resources-download/file/<token>/.
        location / {
            proxy_pass http://127.0.0.1:8001;
            proxy_set_header Host $host;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
        }
    }

Static files are served by WhiteNoise from staticfiles/ with hashed, compressed filenames. Media files are served by Nginx.

    sudo systemctl daemon-reload && sudo systemctl enable --now leadcms
    curl https://www.example.com/health/      # {"status": "ok", "database": "ok"}

Directory permissions: the service user needs write access to media/ and private_media/ (uploads) and to LOG_FILE's directory if set. Everything else can be read-only.

    sudo -u leadcms mkdir -p /srv/leadcms/media /srv/leadcms/private_media
    chmod 750 /srv/leadcms/private_media

Client IP addresses: rate limits and the anonymous visitor hash read REMOTE_ADDR. Behind Nginx on the same host this is 127.0.0.1 for every visitor, which makes rate limits shared. Either run Gunicorn behind a proxy that sets REMOTE_ADDR correctly (for example Nginx `real_ip` module with `set_real_ip_from` your load balancer), or add a trusted-proxy middleware. Do not trust X-Forwarded-For from the public internet.

No queue or scheduler is required. Emails are sent during the request (failures are logged and never block a submission). For high volumes, point EMAIL_BACKEND at a transactional email provider's SMTP relay.

## 6. Updating to a new release

    git pull   # or extract the new release over the old one, keeping .env and media/
    pip install -r requirements/production.txt
    python manage.py migrate        # also grants new module permissions to the default roles
    python manage.py collectstatic --noinput
    sudo systemctl restart leadcms

Permission changes an administrator made to a role are kept. To restore a system role to defaults, use Restore defaults on the role page or `python manage.py setup_roles --reset`.

## 7. Management commands

    bootstrap_admin --email E [--first-name F] [--last-name L] [--no-input]   create or promote a Super Administrator
    setup_roles [--reset]                                                    create missing roles, apply new defaults
    seed_demo_users --password P [--domain D]                                demo account per role (DEBUG only)
    seed_site [--demo]                                                       website structure (idempotent: never overwrites existing records)

## 8. Emergency access

/django-admin/ is available to accounts with is_superuser (bootstrap_admin sets it). It is for recovery only; staff use /dashboard/.

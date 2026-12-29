import json

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.accounts.roles import SUPER_ADMIN
from apps.accounts.tests.factories import make_user
from apps.pages.models import DynamicPage
from apps.templates_manager.sections import validate_config


class ServiceGroupsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_site", "--demo", verbosity=0)

    def test_builder_opens_existing_groups_for_editing(self):
        page = DynamicPage.objects.get(slug="services-page")
        before = self.client.get("/services/").content.decode()
        self.client.force_login(make_user("root@t.test", SUPER_ADMIN))
        config = self.client.get(reverse("pages:builder", args=[page.pk])).context["builder_data"]["config"]
        section = next(s for s in config["sections"] if s["type"] == "service_groups")
        groups = section["settings"]["groups"]
        self.assertEqual(section["settings"]["groups_source"], "manual")
        self.assertTrue(groups and groups[0]["cards"])

        url = reverse("pages:builder_save", args=[page.pk])
        self.client.post(url, json.dumps({"action": "publish", "config": config}), content_type="application/json")
        same = self.client.get("/services/").content.decode()
        self.assertEqual(before.count("service-step-card"), same.count("service-step-card"))
        self.assertIn(groups[0]["cards"][0]["url"], same)

        groups[0]["title"] = "Edited group"
        groups[0]["cards"][0]["title"] = "Edited card"
        groups.append({"title": "New group", "description": "New intro", "url": "",
                       "cards": [{"icon": "star", "title": "New card", "text": "New text", "url": ""}]})
        self.client.post(url, json.dumps({"action": "publish", "config": config}), content_type="application/json")
        html = self.client.get("/services/").content.decode()
        for text in ("Edited group", "Edited card", "New group", "New intro", "New card", "New text", "bi-star"):
            self.assertIn(text, html)

    def test_validation(self):
        legacy = validate_config({"sections": [{"type": "service_groups", "settings": {}}]}, "page")
        self.assertEqual(legacy["sections"][0]["settings"]["groups_source"], "auto")
        cfg = validate_config({"sections": [{"type": "service_groups", "settings": {"groups_source": "manual", "groups": [
            {"title": "G", "url": "javascript:alert(1)", "cards": [{"title": "C", "icon": 'bi-star"><x', "image": "x"}, {}]},
            {"title": ""},
        ]}}]}, "page")
        groups = cfg["sections"][0]["settings"]["groups"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["url"], "")
        self.assertEqual(groups[0]["cards"], [{"icon": "starx", "image": "", "title": "C", "text": "", "url": ""}])

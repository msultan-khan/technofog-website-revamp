import django.db.models.deletion
from django.db import migrations, models


def attach_services_page(apps, schema_editor):
    from apps.pages.listing_pages import ensure_services_listing_page

    ensure_services_listing_page()


def detach_services_page(apps, schema_editor):
    ContentTypeDefinition = apps.get_model("cms", "ContentTypeDefinition")
    ContentTypeDefinition.objects.filter(slug="services").update(listing_page=None)


class Migration(migrations.Migration):

    dependencies = [
        ("cms", "0002_initial"),
        ("pages", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="contenttypedefinition",
            name="listing_page",
            field=models.ForeignKey(
                blank=True,
                help_text="Optional custom-section page used for this type's main public URL.",
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="listing_for_types",
                to="pages.dynamicpage",
            ),
        ),
        migrations.RunPython(attach_services_page, detach_services_page),
    ]

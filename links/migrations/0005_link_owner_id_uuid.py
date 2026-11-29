import uuid
from django.db import migrations, models


def normalize_owner_ids(apps, schema_editor):
    Link = apps.get_model("links", "Link")
    db = schema_editor.connection.alias
    for link in Link.objects.using(db).only("pk", "owner_id").iterator():
        try:
            normalized = str(uuid.UUID(str(link.owner_id)))
        except (ValueError, TypeError, AttributeError):
            normalized = str(uuid.uuid5(uuid.NAMESPACE_URL, f"linklite-local-user:{link.owner_id}"))
        Link.objects.using(db).filter(pk=link.pk).update(owner_id=normalized)


class Migration(migrations.Migration):
    dependencies = [("links", "0004_link_created_at")]

    operations = [
        migrations.RunPython(normalize_owner_ids, migrations.RunPython.noop),
        # Drop the varchar_pattern_ops index before changing the column type.
        migrations.AlterField(
            model_name="link",
            name="owner_id",
            field=models.CharField(max_length=36),
        ),
        migrations.AlterField(
            model_name="link",
            name="owner_id",
            field=models.UUIDField(),
        ),
        migrations.AlterField(
            model_name="link",
            name="owner_id",
            field=models.UUIDField(db_index=True),
        ),
    ]

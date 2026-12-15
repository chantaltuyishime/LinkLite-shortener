from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("links", "0006_supabase_auth_owner_fk_and_rls")]

    operations = [
        migrations.AlterField(
            model_name="link",
            name="owner_id",
            field=models.UUIDField(blank=True, db_index=True, null=True),
        ),
    ]

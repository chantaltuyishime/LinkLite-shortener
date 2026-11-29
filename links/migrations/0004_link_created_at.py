import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("links", "0003_alter_click_table_alter_link_table")]

    operations = [
        migrations.AddField(
            model_name="link",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
    ]

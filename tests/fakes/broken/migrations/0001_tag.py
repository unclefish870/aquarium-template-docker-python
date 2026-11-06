"""A migration that fails after its first step; nothing of it may stay."""

from django.db import migrations


class Migration(migrations.Migration):
    operations = [
        migrations.RunSQL("CREATE TABLE tag (name TEXT)"),
        migrations.RunSQL("INSERT INTO missing VALUES (1)"),
    ]

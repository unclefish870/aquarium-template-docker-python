# The theme of an account is one of its settings now, stored with the program's (FMT-07, UI-08).

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("web", "0003_account_theme"),
    ]

    operations = [
        migrations.RemoveField(model_name="account", name="theme"),
    ]

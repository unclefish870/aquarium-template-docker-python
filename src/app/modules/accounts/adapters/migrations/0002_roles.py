"""Roles (UI-04): the fixed roles as groups, one role per account, the owner of the commands' rights."""

import django.db.models.deletion
from django.db import migrations, models
from django.db.backends.base.schema import BaseDatabaseSchemaEditor
from django.db.migrations.state import StateApps

# The fixed roles of app.kernel.requester, as they were when this migration was written.
FIXED_ROLES = ("read", "operate", "admin")


def fixed_roles(apps: StateApps, _editor: BaseDatabaseSchemaEditor) -> None:
    """Creates the fixed roles and gives every account one: `admin` to administrators."""
    groups = apps.get_model("auth", "Group")
    roles = {name: groups.objects.get_or_create(name=name)[0] for name in FIXED_ROLES}
    accounts = apps.get_model("accounts", "Account")
    accounts.objects.filter(is_staff=True).update(role=roles["admin"])
    accounts.objects.filter(is_staff=False).update(role=roles["operate"])


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.CreateModel(
            name="CommandRight",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
            ],
            options={
                "managed": False,
                "default_permissions": (),
            },
        ),
        migrations.AddField(
            model_name="account",
            name="role",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="accounts",
                to="auth.group",
            ),
        ),
        migrations.RunPython(fixed_roles, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="account",
            name="role",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="accounts",
                to="auth.group",
            ),
        ),
    ]

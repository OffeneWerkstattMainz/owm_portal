import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def remove_guest_users(apps, schema_editor):
    """Delete the guest accounts left behind by the removed django-guest-user app."""
    connection = schema_editor.connection
    if "guest_user_guest" not in connection.introspection.table_names():
        return
    with connection.cursor() as cursor:
        cursor.execute("SELECT user_id FROM guest_user_guest")
        user_ids = [row[0] for row in cursor.fetchall()]
        cursor.execute("DELETE FROM guest_user_guest")
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    # Votings keep their data: created_by is SET_NULL.
    User.objects.filter(id__in=user_ids).delete()
    schema_editor.execute(f"DROP TABLE {schema_editor.quote_name('guest_user_guest')}")


class Migration(migrations.Migration):
    dependencies = [
        ("voting", "0008_alter_voting_date"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RenameField(model_name="voting", old_name="owner", new_name="created_by"),
        migrations.AlterField(
            model_name="voting",
            name="created_by",
            field=models.ForeignKey(
                blank=True,
                editable=False,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                to=settings.AUTH_USER_MODEL,
                verbose_name="Angelegt von",
            ),
        ),
        migrations.RunPython(remove_guest_users, migrations.RunPython.noop),
    ]

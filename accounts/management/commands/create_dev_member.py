import djclick
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import CommandError
from django.db import transaction

from accounts.models import UserProfile


@djclick.command()
@djclick.argument("username")
@djclick.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
@djclick.option("--mitglieder-id", type=int, help="Webling Mitglieder ID of the member")
@djclick.option("--organizer", is_flag=True, help="May create and run Bieterrunden")
@djclick.option("--admin", is_flag=True, help="Django staff and superuser")
def command(username, password, mitglieder_id, organizer, admin):
    """Create a local member login for development, without Authentik."""
    if settings.OIDC_ENABLED and not settings.DEBUG:
        raise CommandError("Local member logins are only meant for development.")
    User = get_user_model()
    if User.objects.filter(username=username).exists():
        raise CommandError(f"User {username} already exists.")
    with transaction.atomic():
        user = User.objects.create_user(
            username, password=password, is_staff=admin, is_superuser=admin
        )
        UserProfile.objects.create(
            user=user,
            oidc_sub=f"dev-{username}",
            mitglieder_id=mitglieder_id,
            is_voting_organizer=organizer or admin,
        )
    djclick.secho(f"Created {username}. Log in at /konto/login/.", fg="green")

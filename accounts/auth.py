from logging import getLogger
from urllib.parse import urlencode

from django.conf import settings
from django.db import transaction
from mozilla_django_oidc.auth import OIDCAuthenticationBackend

from accounts.models import UserProfile

log = getLogger(__name__)


def parse_mitglieder_id(value) -> int | None:
    """Return the ``Mitglieder ID`` claim as int, or None if it is missing or not a number."""
    if isinstance(value, bool):
        return None
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


class MemberOIDCBackend(OIDCAuthenticationBackend):
    """Authentik login: users are matched by the OIDC ``sub``, never by email."""

    def verify_claims(self, claims):
        sub = claims.get("sub")
        if not sub:
            log.warning("OIDC login without sub claim refused")
            return False
        mitglieder_id = parse_mitglieder_id(claims.get(settings.OIDC_MEMBER_ID_CLAIM))
        if mitglieder_id is not None:
            conflict = (
                UserProfile.objects.filter(mitglieder_id=mitglieder_id)
                .exclude(oidc_sub=sub)
                .first()
            )
            if conflict:
                log.error(
                    "OIDC login refused: Mitglieder ID %s of sub %s is already linked to sub %s",
                    mitglieder_id,
                    sub,
                    conflict.oidc_sub,
                )
                return False
        return True

    def filter_users_by_claims(self, claims):
        return self.UserModel.objects.filter(profile__oidc_sub=claims["sub"])

    @transaction.atomic
    def create_user(self, claims):
        user = self.UserModel.objects.create_user(username=f"oidc-{claims['sub']}"[:150])
        user.set_unusable_password()
        UserProfile.objects.create(user=user, oidc_sub=claims["sub"])
        return self.update_user(user, claims)

    @transaction.atomic
    def update_user(self, user, claims):
        groups = set(claims.get("groups") or [])
        is_admin = settings.OIDC_ADMIN_GROUP in groups

        user.first_name = (claims.get("given_name") or "")[:150]
        user.last_name = (claims.get("family_name") or "")[:150]
        if not (user.first_name or user.last_name) and claims.get("name"):
            user.first_name = claims["name"][:150]
        user.email = claims.get("email") or ""
        user.is_staff = is_admin
        user.is_superuser = is_admin
        user.save()

        profile = user.profile
        profile.mitglieder_id = parse_mitglieder_id(claims.get(settings.OIDC_MEMBER_ID_CLAIM))
        profile.is_voting_organizer = is_admin or settings.OIDC_VOTING_ORGANIZER_GROUP in groups
        profile.save()
        return user


def provider_logout_url(request) -> str:
    """End the Authentik session too, then come back to the start page."""
    params = {"post_logout_redirect_uri": request.build_absolute_uri(settings.LOGOUT_REDIRECT_URL)}
    if id_token := request.session.get("oidc_id_token"):
        params["id_token_hint"] = id_token
    return f"{settings.OIDC_OP_LOGOUT_ENDPOINT}?{urlencode(params)}"

from django.conf import settings
from django.db import models


class Member(models.Model):
    """Links a portal login to a club member in Webling.

    Holds no personal data besides the identifiers; name and email live on the ``User`` and are
    refreshed from the Authentik claims at every login.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, related_name="member", on_delete=models.CASCADE
    )
    oidc_sub = models.CharField(
        "OIDC Subject", max_length=255, unique=True, help_text="Benutzer-ID aus Authentik"
    )
    mitglieder_id = models.PositiveIntegerField(
        "Mitglieder ID", unique=True, null=True, blank=True
    )
    is_voting_organizer = models.BooleanField(
        "Organisiert Bieterrunden",
        default=False,
        help_text="Wird bei jedem Login aus den Authentik-Gruppen übernommen.",
    )

    class Meta:
        verbose_name = "Mitglied"
        verbose_name_plural = "Mitglieder"
        ordering = ["mitglieder_id"]

    def __str__(self):
        name = self.user.get_full_name() or self.user.username
        return f"{name} (#{self.mitglieder_id})" if self.mitglieder_id else name

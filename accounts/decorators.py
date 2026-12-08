from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.shortcuts import render

from accounts.models import UserProfile


def get_profile(user) -> UserProfile | None:
    """The SSO profile of ``user``, or None for anonymous users and plain Django accounts."""
    if not user.is_authenticated:
        return None
    try:
        return user.profile
    except UserProfile.DoesNotExist:
        return None


def can_organize_votings(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = get_profile(user)
    return bool(profile and profile.is_voting_organizer)


def _deny(request, reason: str):
    return render(request, "accounts/access_denied.html", dict(reason=reason), status=403)


def member_required(view):
    """Only members with a linked ``Mitglieder ID``. The member always comes from the login."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        profile = get_profile(request.user)
        if profile is None or profile.mitglieder_id is None:
            return _deny(request, "no_member")
        return view(request, *args, **kwargs)

    return wrapper


def organizer_required(view):
    """Only users allowed to create and run Bieterrunden."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not can_organize_votings(request.user):
            return _deny(request, "no_organizer")
        return view(request, *args, **kwargs)

    return wrapper

import pytest
from django.contrib.auth.models import User
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import reverse

from accounts.auth import MemberOIDCBackend, parse_mitglieder_id, provider_logout_url
from accounts.decorators import can_organize_votings, member_required
from accounts.models import UserProfile


def claims(**overrides):
    return {
        "sub": "abc123",
        "given_name": "Erika",
        "family_name": "Muster",
        "email": "erika@example.org",
        "mitglieder_id": "42",
        "groups": [],
        **overrides,
    }


@pytest.fixture
def backend():
    return MemberOIDCBackend()


def login_with(backend, user_claims):
    """Run the part of the OIDC flow that maps claims to a user."""
    if not backend.verify_claims(user_claims):
        return None
    users = backend.filter_users_by_claims(user_claims)
    if users:
        return backend.update_user(users[0], user_claims)
    return backend.create_user(user_claims)


@pytest.mark.parametrize(
    "value, expected",
    [("42", 42), (42, 42), (" 7 ", 7), ("", None), (None, None), ("abc", None), (0, None)],
)
def test_parse_mitglieder_id(value, expected):
    assert parse_mitglieder_id(value) == expected


@pytest.mark.django_db
def test_first_login_creates_user_and_profile(backend):
    user = login_with(backend, claims())
    assert user.first_name == "Erika"
    assert user.email == "erika@example.org"
    assert not user.has_usable_password()
    assert user.profile.oidc_sub == "abc123"
    assert user.profile.mitglieder_id == 42
    assert not user.is_staff
    assert not user.profile.is_voting_organizer


@pytest.mark.django_db
def test_user_matched_by_sub_not_email(backend):
    first = login_with(backend, claims())
    other = login_with(backend, claims(sub="other", mitglieder_id="43"))
    assert first != other
    again = login_with(backend, claims(email="new@example.org", family_name="Neu"))
    assert again == first
    assert again.email == "new@example.org"
    assert again.last_name == "Neu"
    assert UserProfile.objects.count() == 2


@pytest.mark.django_db
def test_groups_are_synced_at_every_login(backend):
    user = login_with(backend, claims(groups=["portal-admins"]))
    assert user.is_staff and user.is_superuser and user.profile.is_voting_organizer
    user = login_with(backend, claims(groups=["bieterrunde-admins"]))
    assert not user.is_staff and not user.is_superuser
    assert user.profile.is_voting_organizer
    user = login_with(backend, claims(groups=[]))
    assert not user.profile.is_voting_organizer


@pytest.mark.django_db
def test_missing_mitglieder_id_logs_in_without_member_link(backend):
    user = login_with(backend, claims(mitglieder_id=None))
    assert user is not None
    assert user.profile.mitglieder_id is None


@pytest.mark.django_db
def test_mitglieder_id_of_another_account_is_refused(backend):
    login_with(backend, claims())
    assert login_with(backend, claims(sub="intruder")) is None
    assert UserProfile.objects.get(mitglieder_id=42).oidc_sub == "abc123"


@pytest.mark.django_db
def test_missing_sub_is_refused(backend):
    assert not backend.verify_claims(claims(sub=""))


def _member_view(request):
    return HttpResponse("ok")


@pytest.mark.django_db
def test_member_required():
    view = member_required(_member_view)
    factory = RequestFactory()
    request = factory.get("/mitglied/")

    from django.contrib.auth.models import AnonymousUser

    request.user = AnonymousUser()
    assert view(request).status_code == 302

    request.user = User.objects.create_user("local")
    assert view(request).status_code == 403

    no_id = User.objects.create_user("noid")
    UserProfile.objects.create(user=no_id, oidc_sub="noid")
    request.user = no_id
    assert view(request).status_code == 403

    member = User.objects.create_user("member")
    UserProfile.objects.create(user=member, oidc_sub="member", mitglieder_id=5)
    request.user = member
    assert view(request).content == b"ok"


@pytest.mark.django_db
def test_can_organize_votings():
    from django.contrib.auth.models import AnonymousUser

    assert not can_organize_votings(AnonymousUser())
    assert not can_organize_votings(User.objects.create_user("plain"))
    assert can_organize_votings(User.objects.create_superuser("admin"))
    organizer = User.objects.create_user("org")
    UserProfile.objects.create(user=organizer, oidc_sub="org", is_voting_organizer=True)
    assert can_organize_votings(organizer)


@pytest.mark.django_db
def test_login_shows_local_form_without_oidc(client, settings):
    settings.OIDC_ENABLED = False
    response = client.get(reverse("accounts:login"))
    assert response.status_code == 200
    assert "Lokale Anmeldung" in response.content.decode()


@pytest.mark.django_db
def test_login_redirects_to_authentik_with_oidc(client, settings):
    settings.OIDC_ENABLED = True
    response = client.get(reverse("accounts:login"), {"next": "/bieterrunde/"})
    assert response.status_code == 302
    assert response["Location"] == reverse("oidc_authentication_init") + "?next=%2Fbieterrunde%2F"


@pytest.mark.django_db
def test_login_drops_external_next(client, settings):
    settings.OIDC_ENABLED = True
    response = client.get(reverse("accounts:login"), {"next": "https://evil.example/"})
    assert response["Location"] == reverse("oidc_authentication_init")


@pytest.mark.django_db
def test_logout_requires_post(client):
    assert client.get(reverse("accounts:logout")).status_code == 405


@pytest.mark.django_db
def test_logout_member_ends_authentik_session(client, settings):
    settings.OIDC_ENABLED = True
    settings.OIDC_OP_LOGOUT_ENDPOINT = "https://auth.example/application/o/owm-portal/end-session/"
    user = User.objects.create_user("m")
    UserProfile.objects.create(user=user, oidc_sub="m", mitglieder_id=1)
    client.force_login(user)
    response = client.post(reverse("accounts:logout"))
    assert response.status_code == 302
    assert response["Location"].startswith(settings.OIDC_OP_LOGOUT_ENDPOINT)
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_logout_local_user(client):
    user = User.objects.create_user("local")
    client.force_login(user)
    response = client.post(reverse("accounts:logout"))
    assert response["Location"] == "/"
    assert "_auth_user_id" not in client.session


def test_provider_logout_url_contains_id_token_hint(rf, settings):
    settings.OIDC_OP_LOGOUT_ENDPOINT = "https://auth.example/end/"
    request = rf.get("/")
    request.session = {"oidc_id_token": "tok"}
    url = provider_logout_url(request)
    assert url.startswith("https://auth.example/end/?")
    assert "id_token_hint=tok" in url
    assert "post_logout_redirect_uri=http%3A%2F%2Ftestserver%2F" in url

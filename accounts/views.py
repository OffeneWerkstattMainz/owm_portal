from django.conf import settings
from django.contrib import auth
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.http import require_POST
from mozilla_django_oidc.views import OIDCLogoutView


def login(request):
    """Send the user to Authentik, or show a local login form when OIDC is not configured."""
    if settings.OIDC_ENABLED:
        next_url = request.GET.get("next", "")
        url = reverse("oidc_authentication_init")
        if next_url and url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            url = f"{url}?{urlencode({'next': next_url})}"
        return redirect(url)
    return LoginView.as_view(template_name="accounts/login.html")(request)


@require_POST
def logout(request):
    if settings.OIDC_ENABLED and hasattr(request.user, "profile"):
        return OIDCLogoutView.as_view()(request)
    auth.logout(request)
    return redirect(settings.LOGOUT_REDIRECT_URL)

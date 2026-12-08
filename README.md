# OWM Vereinsportal

Das OWM Vereinsportal ist ein Django-Backend für vereinsrelevante Aufgaben der
[Offenen Werkstatt Mainz e.V.](https://offenewerkstattmainz.de).
Jede Aufgabe ist eine eigene Django-App:

| App      | Pfad            | Zweck                                                   |
|----------|-----------------|---------------------------------------------------------|
| `core`   | `/`             | Startseite, gemeinsames Layout, statische Dateien       |
| `accounts` | `/konto/`     | Login über Authentik (SSO), Verknüpfung Konto ↔ Mitglied |
| `voting` | `/bieterrunde/` | Interaktive Bieterrunde (siehe unten)                   |
| `signup` | `/anmeldung/`   | Double-Opt-In für das Webling-Anmeldeformular (s. u.)   |

Das Django-Projektpaket (Settings, URLs, WSGI) liegt in `owm_portal/`.

# Login (Authentik / OpenID Connect)

Mitglieder melden sich über Authentik an (`/konto/login/`). Das Portal legt beim ersten Login ein
Django-Konto mit einem Benutzerprofil (`UserProfile`) an und erkennt es danach an der Authentik-Benutzer-ID
(`sub`), nie an der E-Mail-Adresse. Bei jedem Login übernimmt es aus den Claims:

- Vor- und Nachname, E-Mail
- die Webling-`Mitglieder ID` (Claim `OIDC_MEMBER_ID_CLAIM`, Standard `mitglieder_id`). Fehlt sie,
  ist der Login möglich, Mitgliederdaten sind aber nicht zugänglich. Ist sie schon mit einem
  anderen Konto verknüpft, wird der Login abgelehnt.
- Gruppen: `OIDC_ADMIN_GROUP` (Standard `portal-admins`) wird Django-Superuser,
  `OIDC_VOTING_ORGANIZER_GROUP` (Standard `bieterrunde-admins`) darf Bieterrunden anlegen und
  leiten. Wird die Gruppe in Authentik entfernt, entfallen die Rechte beim nächsten Login.

Einrichtung in Authentik:

1. Property Mapping vom Typ „Scope Mapping“ mit Scope-Name `mitglied` anlegen, Ausdruck z. B.
   `return {"mitglieder_id": request.user.attributes.get("mitglieder_id")}`. Das Attribut darf nur
   von Admins pflegbar sein.
2. OAuth2/OpenID-Provider anlegen (Client-Typ „Confidential“, Signatur RS256), Redirect URI
   `https://<domain>/oidc/callback/`, Scopes `openid`, `profile`, `email` und `mitglied`.
   Der Standard-Scope `profile` liefert die Gruppen im Claim `groups`.
3. Anwendung mit Slug `AUTHENTIK_APP_SLUG` (Standard `owm-portal`) anlegen und dem Provider zuordnen.

| Variable                      | Bedeutung                                                    |
|-------------------------------|--------------------------------------------------------------|
| `OIDC_RP_CLIENT_ID`, `OIDC_RP_CLIENT_SECRET` | Zugangsdaten des Providers. Ohne Client-ID ist SSO aus. |
| `AUTHENTIK_URL`               | Basis-URL von Authentik, z. B. `https://auth.ow-mainz.de`    |
| `AUTHENTIK_APP_SLUG`          | Slug der Anwendung in Authentik, Standard `owm-portal`       |
| `OIDC_RP_SCOPES`              | Standard `openid profile email mitglied`                     |
| `OIDC_MEMBER_ID_CLAIM`        | Claim mit der Mitglieder ID, Standard `mitglieder_id`        |
| `OIDC_ADMIN_GROUP`            | Authentik-Gruppe für Portal-Admins, Standard `portal-admins` |
| `OIDC_VOTING_ORGANIZER_GROUP` | Authentik-Gruppe für die Bieterrunde, Standard `bieterrunde-admins` |
| `TRUST_PROXY_HEADERS`         | `1` hinter einem Proxy, der `X-Forwarded-Proto` setzt (z. B. Caddy) |

Lokal ohne Authentik: `uv run python manage.py create_dev_member <name> --mitglieder-id 1
--organizer` legt ein Konto mit Passwort an; `/konto/login/` zeigt dann ein Anmeldeformular.

# Mitgliedsanmeldung (Double-Opt-In)

Das Webling-WordPress-Plugin legt neue Mitglieder sofort in Webling an und kann kein
Double-Opt-In. Die App `signup` ergänzt das:

1. Das Anmeldeformular des Plugins trägt neue Mitglieder in die Webling-Gruppe
   `SIGNUP_PENDING_GROUP_ID` ein.
2. Die Task `signup.tasks.process_signups` prüft diese Gruppe alle `SIGNUP_INTERVAL` Sekunden
   (Standard 120) und schickt neuen Einträgen eine Mail mit Bestätigungslink. Eingeplant wird sie
   vom RQ-Cron-Scheduler (`manage.py rqcron owm_portal.cron`, Container `cron`), ausgeführt vom
   normalen `worker`. Pro E-Mail-Adresse wird nur der
   älteste Eintrag angeschrieben.
3. Der Link führt auf `/anmeldung/bestaetigen/<token>/`. Erst der Klick auf „Anmeldung
   bestätigen“ (POST) verschiebt das Mitglied in die Gruppe `SIGNUP_CONFIRMED_GROUP_ID` und
   meldet die Anmeldung an `SIGNUP_NOTIFY_EMAILS`. So bestätigen Mailscanner, die Links vorab
   öffnen, nichts versehentlich.
4. Unbestätigte Einträge bekommen nach `SIGNUP_REMINDER_DAYS` (3) Tagen eine Erinnerung und werden
   nach `SIGNUP_EXPIRY_DAYS` (14) Tagen in Webling gelöscht.

Ob eine Anmeldung bestätigt ist, ergibt sich aus der Gruppe. Die Fristen zählen ab dem
Anlagezeitpunkt des Mitglieds (`meta.created` der Webling-API), zusätzliche Webling-Felder sind
nicht nötig. Das Portal merkt sich nur, welche Mails schon verschickt wurden (Model
`PendingSignup`, ohne personenbezogene Daten). Der `WEBLING_API_KEY` braucht Schreibrecht auf
beide Gruppen.

| Variable                    | Bedeutung                                                         |
|-----------------------------|-------------------------------------------------------------------|
| `SIGNUP_PENDING_GROUP_ID`   | Webling-Gruppe des Anmeldeformulars (unbestätigt)                 |
| `SIGNUP_CONFIRMED_GROUP_ID` | Webling-Gruppe für bestätigte Anmeldungen                         |
| `SIGNUP_BASE_URL`           | Öffentliche URL des Portals für die Links, z. B. `https://portal.ow-mainz.de` |
| `SIGNUP_NOTIFY_EMAILS`      | Empfänger der Meldung über bestätigte Anmeldungen, durch Komma getrennt |
| `SIGNUP_INTERVAL`           | Sekunden zwischen zwei Abfragen, Standard 120 (Container `cron`)   |
| `SIGNUP_REMINDER_DAYS`      | Tage bis zur Erinnerung, Standard 3                               |
| `SIGNUP_EXPIRY_DAYS`        | Tage bis zur Löschung, Standard 14                                |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM` | Mailversand (StartTLS) |

# Bieterrunde

## Was ist das?

Die App `voting` dient zum interaktiven Abhalten von [Bieterrunden](https://www.solidarische-landwirtschaft.org/fileadmin/media/solidarische-landwirtschaft.org/Solawis-aufbauen/Vorlagen-Dokumente/Netzwerk-Solawi-Bieterrunde.pdf).
Hier wurde die Variante "mit Richtwert" umgesetzt.


## Warum?

Die [Offenen Werkstatt Mainz e.V.](https://offenewerkstattmainz.de) verwendet Bieterrunden um auf solidarische weise Mitgliedsbeiträge festzulegen.
Auf vergangenen Mitgliederversammlungen wurde dies mit Zettel und Stift durchgeführt und anschließend manuell ausgewertet.

Da dieser Prozess sehr Zeitaufwendig ist, entstand die Idee ein Tool zu entwickeln, welches diesen Prozess vereinfacht und beschleunigt.

## Wie funktioniert es?

TBD

## Dev Setup

Das Projekt nutzt [mise](https://mise.jdx.dev) als dependency manager.
Ein development setup kann mit den folgenden Befehlen aufgesetzt werden:

```bash
mise install
uv sync
```

## Release

Releases startet man im Actions-Tab über den Workflow **Release** (nur auf `main`). Er erhöht die
Version in `pyproject.toml` und `uv.lock` (patch/minor/major oder explizite Version), committet und
taggt `vX.Y.Z` auf `main`, legt ein GitHub-Release mit generierten Release Notes an und baut das
Image `ghcr.io/offenewerkstattmainz/owm-portal` mit den Tags `X.Y.Z`, `X.Y` und `latest`
(Vorabversionen wie `1.0.0b1` bekommen nur ihren eigenen Tag). Von Hand gepushte `v*`-Tags baut
die normale CI ebenfalls.

## Umstellung auf Login (Version 2)

Bieterrunden legen und leiten jetzt nur angemeldete Mitglieder der Authentik-Gruppe
`OIDC_VOTING_ORGANIZER_GROUP` an; jede*r von ihnen sieht alle Bieterrunden. Gastkonten
(`django-guest-user`) und `CREATE_VOTING_ACCESS_CODE` entfallen. Die Migration löscht die
Gastkonten, die Bieterrunden bleiben erhalten (`Angelegt von` ist dann leer).

Alte Bieterrunden vor dem Update sichern:

```bash
docker compose exec web python manage.py dumpdata voting --indent 2 > bieterrunden-export.json
```

## Upgrade von der alten „bieterrunde“-Installation

Mit dem Umbau zum OWM Vereinsportal haben sich geändert:

- Docker-Image: `ghcr.io/offenewerkstattmainz/owm-portal` (Variable `OWM_PORTAL_IMAGE`
  statt `BIETERRUNDE_IMAGE`)
- Datenbankname: `owm_portal` statt `bieterrunde` (überschreibbar per `DB_NAME`)
- Die Bieterrunde liegt jetzt unter `/bieterrunde/`. Alte Links werden dauerhaft weitergeleitet.

Die bestehende Datenbank muss einmalig umbenannt werden, bevor das neue Image startet:

```bash
docker compose stop web worker
docker compose exec db psql -U postgres -c 'ALTER DATABASE bieterrunde RENAME TO owm_portal;'
docker compose up -d
```

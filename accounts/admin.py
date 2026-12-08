from django.contrib import admin

from accounts.models import Member


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ["__str__", "mitglieder_id", "is_voting_organizer", "user"]
    search_fields = ["mitglieder_id", "user__first_name", "user__last_name", "user__email"]
    readonly_fields = ["oidc_sub"]

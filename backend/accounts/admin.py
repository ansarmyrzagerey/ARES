from django.contrib import admin
from django.contrib.auth import get_user_model

from .models import ChallengeVerificationCode, RiskAssessmentLog, StateChangeLog, UserAccountState, UserKnownIP

User = get_user_model()


@admin.register(ChallengeVerificationCode)
class ChallengeVerificationCodeAdmin(admin.ModelAdmin):
    list_display = ("user", "code", "created_at", "expires_at", "used_at")
    list_filter = ("used_at",)
    search_fields = ("user__username", "code")
    raw_id_fields = ("user",)
    readonly_fields = ("created_at", "expires_at")


@admin.register(UserAccountState)
class UserAccountStateAdmin(admin.ModelAdmin):
    list_display = ("user", "state", "failed_attempts", "locked_until", "updated_at")
    list_filter = ("state",)
    search_fields = ("user__username", "user__email")
    raw_id_fields = ("user",)
    actions = ["resolve_challenge", "unlock_account"]

    @admin.action(description="Resolve challenge (Challenged -> Active)")
    def resolve_challenge(self, request, queryset):
        from .models import AccountState
        from .state_machine import transition_to
        for acc in queryset.filter(state=AccountState.CHALLENGED):
            transition_to(acc.user, AccountState.ACTIVE, "Admin resolved challenge")
        self.message_user(request, f"Resolved {queryset.filter(state=AccountState.CHALLENGED).count()} challenge(s).")

    @admin.action(description="Unlock account (Locked -> Active)")
    def unlock_account(self, request, queryset):
        from .models import AccountState
        from .state_machine import transition_to
        for acc in queryset.filter(state=AccountState.LOCKED):
            transition_to(acc.user, AccountState.ACTIVE, "Admin unlock")
        self.message_user(request, f"Unlocked {queryset.filter(state=AccountState.LOCKED).count()} account(s).")


@admin.register(UserKnownIP)
class UserKnownIPAdmin(admin.ModelAdmin):
    list_display = ("user", "ip_address", "first_seen")
    list_filter = ("ip_address",)
    search_fields = ("user__username", "ip_address")
    raw_id_fields = ("user",)


@admin.register(RiskAssessmentLog)
class RiskAssessmentLogAdmin(admin.ModelAdmin):
    list_display = ("user", "score", "decision", "llm_used", "reason", "created_at")
    list_filter = ("decision", "llm_used")
    search_fields = ("user__username", "reason")
    raw_id_fields = ("user",)
    readonly_fields = ("created_at", "llm_request_json", "llm_response_json")


@admin.register(StateChangeLog)
class StateChangeLogAdmin(admin.ModelAdmin):
    list_display = ("user", "from_state", "to_state", "reason", "created_at")
    list_filter = ("to_state",)
    search_fields = ("user__username", "reason")
    raw_id_fields = ("user",)
    readonly_fields = ("created_at",)

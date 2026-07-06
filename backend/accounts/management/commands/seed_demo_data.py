import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import (
    AccountState,
    UserAccountState,
    UserKnownIP,
    UserProfile,
    UserRole,
)


class Command(BaseCommand):
    help = (
        "Seed demo users covering key account state and IP scenarios, "
        "and ensure there is an application-level admin user."
    )

    def handle(self, *args, **options):
        User = get_user_model()
        admin_username: str = "admin@example.com"

        # 1. Ensure / promote admin user (application-level role)
        admin_user, created_admin = User.objects.get_or_create(
            username=admin_username,
            defaults={
                "email": admin_username if "@" in admin_username else "",
                "first_name": "Admin",
            },
        )
        default_admin_password = os.environ.get(
            "ARES_ADMIN_DEFAULT_PASSWORD",
            "AdminPass123!",
        )
        if created_admin:
            admin_user.set_password(default_admin_password)
            admin_user.save()
        UserProfile.objects.update_or_create(
            user=admin_user,
            defaults={"role": UserRole.ADMIN},
        )
        self.stdout.write(
            self.style.SUCCESS(f"Application-level admin ensured: {admin_user.username}")
        )
        self.stdout.write(
            self.style.WARNING(
                f"Admin login: username='{admin_username}', "
                f"password='{default_admin_password}' "
                "(do not use these credentials in production)."
            )
        )

        # Helper for creating or resetting demo users
        demo_password = os.environ.get("ARES_DEMO_USER_PASSWORD", "DemoPass123!")
        self.stdout.write(
            self.style.WARNING(
                "Demo users password: "
                f"'{demo_password}' for all demo_*.@example.com users "
                "(do not use these credentials in production)."
            )
        )

        def ensure_demo_user(username: str, ip_addresses: list[str], state: str) -> None:
            user, created_user = User.objects.get_or_create(
                username=username,
                defaults={
                    "email": username if "@" in username else "",
                    "first_name": username.split("@")[0].title(),
                },
            )
            if created_user:
                user.set_password(demo_password)
                user.save()
            # Ensure they are a normal user (not admin) by role
            UserProfile.objects.update_or_create(
                user=user,
                defaults={"role": UserRole.USER},
            )

            # Account state
            acc_state, _ = UserAccountState.objects.get_or_create(
                user=user,
                defaults={"state": AccountState.ACTIVE},
            )
            acc_state.state = state
            acc_state.failed_attempts = 0
            acc_state.locked_until = None
            if state == AccountState.LOCKED:
                # Locked "now" so tests/inspectors can see it
                acc_state.locked_until = timezone.now()
            acc_state.save()

            # Known IPs
            UserKnownIP.objects.filter(user=user).delete()
            for ip in ip_addresses:
                UserKnownIP.objects.get_or_create(
                    user=user,
                    ip_address=ip,
                )

            self.stdout.write(
                f"Seeded user '{username}' with state={state} and IPs={ip_addresses}"
            )

        # 2. Seed representative demo accounts
        ensure_demo_user(
            username="demo_active_local@example.com",
            ip_addresses=["127.0.0.1"],
            state=AccountState.ACTIVE,
        )
        ensure_demo_user(
            username="demo_active_newip@example.com",
            ip_addresses=["203.0.113.10"],
            state=AccountState.ACTIVE,
        )
        ensure_demo_user(
            username="demo_locked@example.com",
            ip_addresses=["127.0.0.1"],
            state=AccountState.LOCKED,
        )
        ensure_demo_user(
            username="demo_challenged@example.com",
            ip_addresses=["198.51.100.42"],
            state=AccountState.CHALLENGED,
        )
        ensure_demo_user(
            username="demo_suspended@example.com",
            ip_addresses=["127.0.0.1"],
            state=AccountState.SUSPENDED,
        )

        self.stdout.write(self.style.SUCCESS("Demo users seeding complete."))

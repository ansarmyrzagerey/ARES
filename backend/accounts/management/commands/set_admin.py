"""
Set an existing user's application-level role to admin (not Django's is_staff/is_superuser).
Usage: python manage.py set_admin <username>
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from accounts.models import UserProfile, UserRole


class Command(BaseCommand):
    help = (
        "Set an existing user's application-level role to admin (by username, e.g. email). "
        "This command does not create users or manage passwords; use seed_demo_data or the signup flow first."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "username",
            type=str,
            help="Username (e.g. email) of the user to make admin",
        )

    def handle(self, *args, **options):
        User = get_user_model()
        username = options["username"].strip()
        if not username:
            self.stderr.write(self.style.ERROR("Username is required."))
            return

        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            self.stderr.write(
                self.style.ERROR(
                    f"User '{username}' does not exist. "
                    "Create the user first (e.g. via signup or seed_demo_data)."
                )
            )
            return

        profile, _ = UserProfile.objects.get_or_create(
            user=user,
            defaults={"role": UserRole.USER},
        )
        profile.role = UserRole.ADMIN
        profile.save()
        self.stdout.write(self.style.SUCCESS(f"User '{username}' is now an admin."))

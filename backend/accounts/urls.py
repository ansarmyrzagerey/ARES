from django.urls import path

from .views import (
    login_view,
    logout_view,
    signup_view,
    verify_challenge_view,
    request_password_reset_view,
    confirm_password_reset_view,
    dashboard_view,
    admin_users_list_view,
    admin_user_detail_view,
    admin_change_user_state_view,
    oauth_start_view,
    oauth_callback_view,
    test_create_challenged_user,
    test_create_locked_user,
    test_create_suspended_user,
    test_create_user_ready_for_challenge,
    test_get_verification_code,
    test_cleanup_test_users,
)

urlpatterns = [
    path("login/", login_view, name="api-login"),
    path("signup/", signup_view, name="api-signup"),
    path("logout/", logout_view, name="api-logout"),
    path("verify-challenge/", verify_challenge_view, name="api-verify-challenge"),
    path("password/forgot/", request_password_reset_view, name="api-password-forgot"),
    path("password/reset/", confirm_password_reset_view, name="api-password-reset"),
    path("dashboard/", dashboard_view, name="api-dashboard"),
    path("admin/users/", admin_users_list_view, name="api-admin-users"),
    path("admin/users/<int:user_id>/", admin_user_detail_view, name="api-admin-user-detail"),
    path("admin/users/<int:user_id>/change-state/", admin_change_user_state_view, name="api-admin-change-user-state"),
    # OAuth endpoints
    path("oauth/<str:provider>/start/", oauth_start_view, name="api-oauth-start"),
    path("oauth/<str:provider>/callback/", oauth_callback_view, name="api-oauth-callback"),
    # Test-only endpoints
    path("test/create-challenged-user/", test_create_challenged_user, name="api-test-create-challenged"),
    path("test/create-locked-user/", test_create_locked_user, name="api-test-create-locked"),
    path("test/create-user-ready-for-challenge/", test_create_user_ready_for_challenge, name="api-test-user-ready-challenge"),
    path("test/create-suspended-user/", test_create_suspended_user, name="api-test-create-suspended"),
    path("test/code-for-user/", test_get_verification_code, name="api-test-code-for-user"),
    path("test/cleanup-test-users/", test_cleanup_test_users, name="api-test-cleanup-test-users"),
]


"""Existing controlled HTTP contract reused on actual per-case PostgreSQL."""

# ruff: noqa: F401
from tests.test_wechat_auth import (
    test_bound_wechat_cannot_automatically_switch_phone,
    test_concurrent_first_registration_never_creates_duplicate_user,
    test_disabled_role_or_disputed_account_never_gets_bridge_token,
    test_existing_sms_identity_requires_independent_link_proof,
    test_explicit_legacy_link_keeps_user_id_and_resources,
    test_legacy_unverified_contact_is_never_matched_or_merged,
    test_limits_are_persistent_and_ignore_forged_forwarded_ip,
    test_new_client_confirmation_bound_login_and_me,
    test_no_credentials_in_logs_validation_or_repr,
    test_recycled_phone_or_different_wechat_cannot_take_over,
    test_same_codes_concurrent_have_one_platform_consumer,
    test_transport_unknown_is_durable_and_not_retried,
    test_two_accounts_cannot_be_merged_by_phone_link,
    wx,
)

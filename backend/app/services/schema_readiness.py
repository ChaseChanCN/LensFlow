"""Non-destructive DAM schema readiness. Never creates tables or runs migrations."""

from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

REQUIRED_REVISION = "k4a8b1c2d234"
REQUIRED_TABLES = {
    "customer_profiles": {"user_id", "nickname", "gender", "birthday", "avatar"},
    "customer_service_orders": {"id", "booking_id", "legacy_order_id", "client_id", "company_id", "resolution", "resolution_reason", "preferred_time", "created_at"},
    "studio_public_logos": {"company_id", "storage_key", "digest", "mime", "size_bytes", "updated_at"},
    "studio_storefronts": {"company_id", "revision", "draft", "published", "created_at", "updated_at"},
    "studio_storefront_assets": {"id", "company_id", "storage_key", "size_bytes"},
    "studio_storefront_activity": {"company_id", "revision", "actor_id", "action", "label", "created_at"},
    "companies": {"id", "normalized_name", "founder_user_id", "status"},
    "company_memberships": {
        "company_id",
        "user_id",
        "role",
        "status",
        "is_bookable",
        "is_photographer",
    },
    "email_identities": {"id", "email", "user_id", "verified_at"},
    "email_verification_challenges": {
        "id",
        "user_id",
        "email",
        "code_digest",
        "attempts",
        "expires_at",
    },
    "email_rate_buckets": {"key", "count", "expires_at"},
    "company_reviews": {"company_id", "actor_id", "from_status", "to_status"},
    "bookings": {"company_id", "shoot_project_id", "shoot_project_category", "shoot_project_snapshot"},
    "orders": {"company_id"},
    "revoked_access_tokens": {"token_digest", "user_id", "expires_at", "revoked_at"},
    "photo_renditions": {"photo_id", "draft_revision", "state", "lease_token", "storage_key"},
    "wechat_identities": {"appid", "openid_digest", "user_id", "consented_at"},
    "wechat_phone_proofs": {"token_digest", "purpose", "attempts", "consumed_at", "expires_at"},
    "wechat_code_uses": {"code_digest", "kind", "state", "expires_at"},
    "wechat_rate_buckets": {"key", "count", "expires_at"},
    "phone_identities": {"phone", "user_id", "verified_at", "verification_method"},
    "sms_challenges": {
        "id",
        "code_digest",
        "purpose",
        "state",
        "attempts",
        "expires_at",
        "verification_method",
    },
    "sms_rate_buckets": {"key", "count", "expires_at"},
    "booking_request_keys": {"user_id", "key_hash", "booking_id", "expires_at"},
    "customer_selection_drafts": {"selection_set_id", "user_id", "revision", "selected_photo_ids"},
    "photo_metadata_overlays": {
        "photo_id",
        "user_id",
        "revision",
        "source_sha256",
        "keywords_mode",
    },
    "photo_keyword_states": {
        "photo_id",
        "user_id",
        "overlay_revision",
        "parser_version",
        "source_sha256",
    },
    "photo_effective_keywords": {"state_id", "keyword_key", "position"},
    "photo_metadata_indexes": {
        "photo_id",
        "lease_token",
        "lease_expires_at",
        "revision",
        "warning_count",
    },
    "photo_asset_annotations": {"photo_id", "user_id", "revision"},
    "photo_edit_drafts": {"photo_id", "revision"},
}


def schema_ready(engine):
    try:
        with engine.connect() as connection:
            inspector = inspect(connection)
            tables = set(inspector.get_table_names())
            if "alembic_version" not in tables or not REQUIRED_TABLES.keys() <= tables:
                return False
            for table, required in REQUIRED_TABLES.items():
                if not required <= {column["name"] for column in inspector.get_columns(table)}:
                    return False
            revisions = connection.scalars(text("SELECT version_num FROM alembic_version")).all()
            return revisions == [REQUIRED_REVISION]
    except SQLAlchemyError:
        return False

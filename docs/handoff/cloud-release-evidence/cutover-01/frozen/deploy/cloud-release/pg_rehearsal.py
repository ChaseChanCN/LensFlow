"""Fail-closed f2 -> f3 acceptance on a newly owned PostgreSQL restore database.

Importing this module performs no I/O.  The release driver supplies the reviewed
Docker/psql/image operations and private credentials; this module never opens an
SSH connection, reads .env, outputs rows/secrets, or deletes a database/volume.
The unit suite exercises contracts only, never claims real PostgreSQL success.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Protocol

F2 = "f2b4c6d8e090"
F3 = "f3c4a7b9d10e"
NEW_TABLES = {"email_identities", "email_verification_challenges", "email_rate_buckets"}
NEW_COLUMNS = {
    ("company_memberships", "is_photographer"),
    ("phone_identities", "verification_method"),
    ("sms_challenges", "verification_method"),
}
NEW_CONSTRAINTS = {
    ("company_memberships", "ck_membership_bookable_photographer"),
    ("company_memberships", "ck_membership_photographer_role"),
    ("phone_identities", "ck_phone_verification_method"),
    ("email_verification_challenges", "ck_email_challenge_state"),
    ("email_verification_challenges", "ck_email_challenge_attempts"),
    ("email_rate_buckets", "ck_email_rate_count"),
}
NEW_INDEXES = {
    ("email_verification_challenges", "ix_email_verification_challenges_user_id"),
    ("email_verification_challenges", "ix_email_verification_challenges_expires_at"),
    ("email_rate_buckets", "ix_email_rate_buckets_expires_at"),
}
PROBE_SQLSTATES = {
    "non_photographer_bookable": "23514",
    "staff_photographer": "23514",
    "unknown_phone_source": "23514",
    "duplicate_phone": "23505",
    "duplicate_email": "23505",
    "duplicate_email_user": "23505",
    "email_challenge_invalid_state": "23514",
    "email_challenge_attempts": "23514",
    "negative_email_rate": "23514",
}


class RehearsalError(RuntimeError):
    """Only fixed error codes are exposed; never interpolate SQL or credentials."""


def require(value: Any, code: str) -> None:
    if not value:
        raise RehearsalError(code)


def ident(value: str) -> str:
    require(
        isinstance(value, str) and re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", value),
        "SQL_IDENTIFIER_INVALID",
    )
    return '"' + value + '"'


def literal(value: str) -> str:
    require(isinstance(value, str) and "\x00" not in value, "SQL_LITERAL_INVALID")
    return "'" + value.replace("'", "''") + "'"


@dataclass(frozen=True)
class Plan:
    source_database: str
    restore_database: str
    app_role: str
    owner_marker: str
    image_id: str
    source_sha256: str
    private_release_root: str
    backup_path: str
    max_table_rows: int = 200_000

    def validate(self) -> None:
        ident(self.source_database)
        ident(self.restore_database)
        ident(self.app_role)
        require(
            re.fullmatch(r"lf_cr_restore_[0-9a-f]{16}", self.restore_database),
            "RESTORE_NAMESPACE_INVALID",
        )
        require(
            self.restore_database != self.source_database, "SOURCE_IS_RESTORE_TARGET"
        )
        require(
            re.fullmatch(r"[0-9a-f]{32}", self.owner_marker),
            "RESTORE_OWNER_MARKER_INVALID",
        )
        require(
            re.fullmatch(r"sha256:[0-9a-f]{64}", self.image_id), "API_IMAGE_ID_INVALID"
        )
        require(re.fullmatch(r"[0-9a-f]{64}", self.source_sha256), "SOURCE_SHA_INVALID")
        root, backup = (
            PurePosixPath(self.private_release_root),
            PurePosixPath(self.backup_path),
        )
        require(root.is_absolute() and ".." not in root.parts, "RELEASE_ROOT_INVALID")
        require(
            root.is_relative_to(PurePosixPath("/opt/lensflow-staging-v3/releases")),
            "RELEASE_ROOT_OUTSIDE_LENSFLOW",
        )
        require(
            root != PurePosixPath("/opt/lensflow-staging-v3/releases"),
            "RELEASE_ROOT_TOO_BROAD",
        )
        require(
            backup.is_relative_to(root / "private-backup")
            and backup.name.endswith(".dump"),
            "BACKUP_PATH_NOT_PRIVATE",
        )
        require(
            ".." not in backup.parts and 1 <= self.max_table_rows <= 1_000_000,
            "SNAPSHOT_RESOURCE_BUDGET_INVALID",
        )

    @property
    def database_comment(self) -> str:
        return "lensflow-cloud-release:" + self.owner_marker


def restore_admission_sql(plan: Plan) -> str:
    plan.validate()
    return (
        "/* lf:restore-admission */ SELECT json_build_object('exists',EXISTS(SELECT 1 FROM pg_database WHERE datname="
        + literal(plan.restore_database)
        + "))"
    )


def restore_identity_sql(plan: Plan) -> str:
    plan.validate()
    return """/* lf:restore-identity */ SELECT json_build_object(
      'database',d.datname,'owner',pg_get_userbyid(d.datdba),
      'comment',shobj_description(d.oid,'pg_database'),
      'encoding',pg_encoding_to_char(d.encoding),'collation',d.datcollate,'ctype',d.datctype)
      FROM pg_database d WHERE d.datname=""" + literal(plan.restore_database)


def create_restore_sql(plan: Plan, source_identity: dict[str, Any]) -> tuple[str, ...]:
    """Driver must execute CREATE DATABASE outside a transaction; never IF NOT EXISTS."""
    plan.validate()
    require(source_identity.get("encoding") == "UTF8", "SOURCE_ENCODING_UNSUPPORTED")
    return (
        "CREATE DATABASE "
        + ident(plan.restore_database)
        + " OWNER "
        + ident(plan.app_role)
        + " TEMPLATE template0 ENCODING 'UTF8' LC_COLLATE "
        + literal(source_identity["collation"])
        + " LC_CTYPE "
        + literal(source_identity["ctype"]),
        "COMMENT ON DATABASE "
        + ident(plan.restore_database)
        + " IS "
        + literal(plan.database_comment),
        "REVOKE CONNECT ON DATABASE " + ident(plan.restore_database) + " FROM PUBLIC",
    )


def catalog_sql() -> str:
    return """/* lf:catalog */ SELECT json_build_object(
      'identity',(SELECT json_build_object('database',d.datname,'role',current_user,
        'server_version_num',current_setting('server_version_num')::int,
        'read_only',current_setting('transaction_read_only')::boolean,
        'encoding',pg_encoding_to_char(d.encoding),'collation',d.datcollate,'ctype',d.datctype,
        'privileged',r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication)
        FROM pg_database d JOIN pg_roles r ON r.rolname=current_user WHERE d.datname=current_database()),
      'revision',(SELECT version_num FROM alembic_version),
      'columns',(SELECT coalesce(json_agg(x ORDER BY x.table_name,x.ordinal),'[]'::json) FROM (
        SELECT c.relname table_name,a.attname column_name,a.attnum ordinal,
          format_type(a.atttypid,a.atttypmod) data_type,a.attnotnull not_null,
          pg_get_expr(d.adbin,d.adrelid) default_expr
        FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
        JOIN pg_namespace n ON n.oid=c.relnamespace
        LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
        WHERE n.nspname='public' AND c.relkind IN ('r','p') AND a.attnum>0 AND NOT a.attisdropped) x),
      'constraints',(SELECT coalesce(json_agg(x ORDER BY x.table_name,x.name),'[]'::json) FROM (
        SELECT t.relname table_name,c.conname name,c.contype type,
          c.convalidated validated,pg_get_constraintdef(c.oid) definition
        FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace
        JOIN pg_class t ON t.oid=c.conrelid
        WHERE n.nspname='public' AND c.conrelid<>0) x),
      'indexes',(SELECT coalesce(json_agg(x ORDER BY x.table_name,x.name),'[]'::json) FROM (
        SELECT t.relname table_name,i.relname name,pg_get_indexdef(ix.indexrelid) definition,
          ix.indisunique is_unique,ix.indisvalid valid,ix.indisready ready
        FROM pg_index ix JOIN pg_class i ON i.oid=ix.indexrelid JOIN pg_class t ON t.oid=ix.indrelid
        JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname='public') x),
      'foreign_keys',(SELECT coalesce(json_agg(x ORDER BY x.table_name,x.name),'[]'::json) FROM (
        SELECT t.relname table_name,c.conname name,rt.relname ref_table,rn.nspname ref_schema,
          c.confmatchtype match_type,
          ARRAY(SELECT a.attname FROM unnest(c.conkey) WITH ORDINALITY k(num,pos)
            JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum=k.num ORDER BY k.pos) columns,
          ARRAY(SELECT a.attname FROM unnest(c.confkey) WITH ORDINALITY k(num,pos)
            JOIN pg_attribute a ON a.attrelid=rt.oid AND a.attnum=k.num ORDER BY k.pos) ref_columns
        FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid
        JOIN pg_namespace n ON n.oid=t.relnamespace JOIN pg_class rt ON rt.oid=c.confrelid
        JOIN pg_namespace rn ON rn.oid=rt.relnamespace WHERE n.nspname='public' AND c.contype='f') x),
      'sequences',(SELECT coalesce(json_agg(x ORDER BY x.name),'[]'::json) FROM (
        SELECT sequencename name,increment_by,min_value,max_value,cache_size,last_value
        FROM pg_sequences WHERE schemaname='public') x))"""


def table_counts_sql(tables: list[str]) -> str:
    require(bool(tables), "SCHEMA_EMPTY")
    parts = [
        "SELECT " + literal(t) + " name,count(*) n FROM public." + ident(t)
        for t in tables
    ]
    return (
        "/* lf:counts */ SELECT coalesce(json_object_agg(name,n),'{}'::json) FROM ("
        + " UNION ALL ".join(parts)
        + ") counts"
    )


def fingerprint_sql(
    table: str, columns: list[str], *, expected_f3: bool = False
) -> str:
    """Project f2 columns; only the exact documented old-bookability change is normalized."""
    ident(table)
    require(
        bool(columns) and len(set(columns)) == len(columns), "COLUMN_PROJECTION_INVALID"
    )
    expressions = []
    for column in columns:
        expression = ident(column)
        if expected_f3 and table == "company_memberships" and column == "is_bookable":
            expression = (
                "CASE WHEN role <> 'photographer' THEN FALSE ELSE is_bookable END AS "
                + ident(column)
            )
        expressions.append(expression)
    return (
        "/* lf:fingerprint:"
        + table
        + ":"
        + ("expected-f3" if expected_f3 else "raw")
        + " */ "
        + (
            "SELECT json_build_object('count',count(*),'sha256',"
            "encode(sha256(convert_to(coalesce(string_agg(h,'' ORDER BY h),''),'UTF8')),'hex')) "
            "FROM (SELECT encode(sha256(convert_to(row_to_json(t)::text,'UTF8')),'hex') h "
            "FROM (SELECT "
            + ",".join(expressions)
            + " FROM public."
            + ident(table)
            + ") t) rows"
        )
    )


def foreign_key_violations_sql(fk: dict[str, Any]) -> str:
    require(fk.get("ref_schema") == "public", "CROSS_SCHEMA_FOREIGN_KEY_UNREVIEWED")
    left, right = fk.get("columns", []), fk.get("ref_columns", [])
    require(bool(left) and len(left) == len(right), "FOREIGN_KEY_COLUMNS_INVALID")
    join = " AND ".join("p." + ident(b) + "=c." + ident(a) for a, b in zip(left, right))
    not_null = " AND ".join("c." + ident(c) + " IS NOT NULL" for c in left)
    condition = (
        "("
        + not_null
        + ") AND NOT EXISTS(SELECT 1 FROM public."
        + ident(fk["ref_table"])
        + " p WHERE "
        + join
        + ")"
    )
    if fk.get("match_type") == "f":
        some_null = " OR ".join("c." + ident(c) + " IS NULL" for c in left)
        some_not_null = " OR ".join("c." + ident(c) + " IS NOT NULL" for c in left)
        condition = (
            "(" + condition + ") OR ((" + some_null + ") AND (" + some_not_null + "))"
        )
    else:
        require(fk.get("match_type") == "s", "FOREIGN_KEY_MATCH_UNSUPPORTED")
    return (
        "/* lf:foreign-key */ SELECT json_build_object('violations',count(*)) FROM public."
        + ident(fk["table_name"])
        + " c WHERE "
        + condition
    )


def f3_features_sql() -> str:
    return """/* lf:f3-features */ SELECT json_build_object(
      'membership_backfill_errors',(SELECT count(*) FROM company_memberships
        WHERE (role='photographer' AND NOT is_photographer)
           OR (role<>'photographer' AND (is_photographer OR is_bookable))),
      'phone_source_errors',(SELECT count(*) FROM phone_identities WHERE verification_method<>'trusted_migration'),
      'sms_source_errors',(SELECT count(*) FROM sms_challenges WHERE verification_method<>'sms'),
      'new_email_rows',(SELECT count(*) FROM email_identities)+(SELECT count(*) FROM email_verification_challenges)
          +(SELECT count(*) FROM email_rate_buckets),
      'admin_password_phone_candidates',(SELECT count(*) FROM users u JOIN phone_identities p ON p.user_id=u.id
        WHERE u.role='admin' AND u.is_active AND u.password_hash IS NOT NULL AND p.verified_at IS NOT NULL
          AND p.verification_method IN ('sms','wechat_phone','trusted_migration')))
    """


def constraint_probe_plan(plan: Plan) -> dict[str, Any]:
    """Explicit IDs avoid non-transactional sequence increments during rollback.

    Caller first checks the collision SELECT, opens ONE restore-only transaction,
    runs setup, executes each invalid statement within its own savepoint while
    recording the real SQLSTATE, then ROLLBACKs the whole transaction. Never run
    these statements against the source database or log the statement contents.
    """
    plan.validate()
    first = -(int(plan.owner_marker[:7], 16) + 1)
    second = first - 1
    email = "probe-" + plan.owner_marker + "@example.invalid"
    other_email = "other-" + plan.owner_marker + "@example.invalid"
    phone = "+8613" + str(int(plan.owner_marker[:12], 16) % 1_000_000_000).zfill(9)
    first_id, second_id = (
        "probe-a-" + plan.owner_marker[:24],
        "probe-b-" + plan.owner_marker[:24],
    )
    collision = (
        "SELECT json_build_object('collision',EXISTS(SELECT 1 FROM users WHERE id IN ("
        + str(first)
        + ","
        + str(second)
        + "))"
        + " OR EXISTS(SELECT 1 FROM companies WHERE id="
        + str(first)
        + ")"
        + " OR EXISTS(SELECT 1 FROM company_memberships WHERE id="
        + str(first)
        + ")"
        + " OR EXISTS(SELECT 1 FROM phone_identities WHERE phone="
        + literal(phone)
        + ")"
        + " OR EXISTS(SELECT 1 FROM email_identities WHERE id IN ("
        + literal(first_id)
        + ","
        + literal(second_id)
        + ") OR email IN ("
        + literal(email)
        + ","
        + literal(other_email)
        + "))"
        + " OR EXISTS(SELECT 1 FROM email_verification_challenges WHERE id="
        + literal(first_id)
        + ")"
        + " OR EXISTS(SELECT 1 FROM email_rate_buckets WHERE key="
        + literal(plan.owner_marker)
        + "))"
    )
    setup = (
        "INSERT INTO users(id,name,role,is_active) VALUES("
        + str(first)
        + ",'LF_REHEARSAL_PROBE','client',TRUE),("
        + str(second)
        + ",'LF_REHEARSAL_PROBE','client',TRUE)",
        "INSERT INTO companies(id,name,normalized_name,status,founder_user_id) VALUES("
        + str(first)
        + ",'LF_REHEARSAL_PROBE',"
        + literal("probe-" + plan.owner_marker)
        + ",'approved',"
        + str(first)
        + ")",
        "INSERT INTO company_memberships(id,company_id,user_id,role,status,is_photographer,is_bookable) VALUES("
        + ",".join([str(first)] * 3)
        + ",'company_admin','active',FALSE,FALSE)",
        "INSERT INTO phone_identities(phone,user_id,verified_at,verification_method) VALUES("
        + literal(phone)
        + ","
        + str(first)
        + ",CURRENT_TIMESTAMP,'trusted_migration')",
        "INSERT INTO email_identities(id,email,user_id,verified_at) VALUES("
        + literal(first_id)
        + ","
        + literal(email)
        + ","
        + str(first)
        + ",CURRENT_TIMESTAMP)",
        "INSERT INTO email_verification_challenges(id,user_id,email,code_digest,state,attempts,created_at,expires_at) VALUES("
        + literal(first_id)
        + ","
        + str(first)
        + ","
        + literal(email)
        + ","
        + literal("0" * 64)
        + ",'sent',0,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP+INTERVAL '5 minutes')",
        "INSERT INTO email_rate_buckets(key,count,expires_at) VALUES("
        + literal(plan.owner_marker)
        + ",0,CURRENT_TIMESTAMP+INTERVAL '5 minutes')",
    )
    statements = {
        "non_photographer_bookable": "UPDATE company_memberships SET is_bookable=TRUE WHERE id="
        + str(first),
        "staff_photographer": "UPDATE company_memberships SET role='staff',is_photographer=TRUE WHERE id="
        + str(first),
        "unknown_phone_source": "UPDATE phone_identities SET verification_method='unknown' WHERE user_id="
        + str(first),
        "duplicate_phone": "INSERT INTO phone_identities(phone,user_id,verified_at,verification_method) VALUES("
        + literal(phone)
        + ","
        + str(second)
        + ",CURRENT_TIMESTAMP,'trusted_migration')",
        "duplicate_email": "INSERT INTO email_identities(id,email,user_id,verified_at) VALUES("
        + literal(second_id)
        + ","
        + literal(email)
        + ","
        + str(second)
        + ",CURRENT_TIMESTAMP)",
        "duplicate_email_user": "INSERT INTO email_identities(id,email,user_id,verified_at) VALUES("
        + literal(second_id)
        + ","
        + literal(other_email)
        + ","
        + str(first)
        + ",CURRENT_TIMESTAMP)",
        "email_challenge_invalid_state": "UPDATE email_verification_challenges SET state='invalid' WHERE id="
        + literal(first_id),
        "email_challenge_attempts": "UPDATE email_verification_challenges SET attempts=6 WHERE id="
        + literal(first_id),
        "negative_email_rate": "UPDATE email_rate_buckets SET count=-1 WHERE key="
        + literal(plan.owner_marker),
    }
    return {
        "database": plan.restore_database,
        "collision_sql": collision,
        "setup": setup,
        "statements": statements,
        "expected_sqlstates": dict(PROBE_SQLSTATES),
    }


def canonical_constraint(value: str) -> str:
    # Exactly the same literal-only pg_dump reparse equivalence documented in M2.
    pattern = r"\(ARRAY\[((?:'(?:''|[^'])*'::character varying(?:, )?)+)\]\)::text\[\]"

    def distribute(match):
        items = re.findall(r"'(?:''|[^'])*'::character varying", match.group(1))
        return "ARRAY[" + ", ".join("(" + item + ")::text" for item in items) + "]"

    return re.sub(pattern, distribute, value)


def _signatures(rows: list[dict[str, Any]], *, constraint: bool = False) -> set[str]:
    return {
        json.dumps(
            {
                **row,
                **(
                    {"definition": canonical_constraint(row["definition"])}
                    if constraint
                    else {}
                ),
            },
            sort_keys=True,
        )
        for row in rows
    }


def validate_catalog(
    catalog: dict[str, Any], plan: Plan, database: str, revision: str
) -> dict[str, list[str]]:
    identity = catalog["identity"]
    require(
        identity["database"] == database and identity["role"] == plan.app_role,
        "DATABASE_OR_ROLE_MISMATCH",
    )
    require(160000 <= identity["server_version_num"] < 170000, "POSTGRESQL16_REQUIRED")
    require(
        identity.get("read_only") is True and identity.get("privileged") is False,
        "READONLY_UNPRIVILEGED_QUERY_REQUIRED",
    )
    require(
        identity["encoding"] == "UTF8" and catalog["revision"] == revision,
        "SCHEMA_OR_ENCODING_MISMATCH",
    )
    columns: dict[str, list[str]] = {}
    for row in catalog["columns"]:
        ident(row["table_name"])
        ident(row["column_name"])
        columns.setdefault(row["table_name"], []).append(row["column_name"])
    require(
        {
            "users",
            "company_memberships",
            "phone_identities",
            "sms_challenges",
            "revoked_access_tokens",
        }
        <= columns.keys(),
        "IDENTITY_SCHEMA_INCOMPLETE",
    )
    require(
        all(c["validated"] for c in catalog["constraints"]), "UNVALIDATED_CONSTRAINT"
    )
    require(
        all(i["valid"] and i["ready"] for i in catalog["indexes"]),
        "INVALID_OR_UNREADY_INDEX",
    )
    return columns


@dataclass
class Snapshot:
    catalog: dict[str, Any]
    rows: dict[str, dict[str, Any]]
    expected_f3_rows: dict[str, dict[str, Any]]


class IO(Protocol):
    """Caller must enforce source ownership, private credentials, and bounded timeouts.

    query_json runs generated SELECTs in READ ONLY transactions (UTC, search_path
    public/pg_catalog, statement
    timeout <=30s, lock timeout <=3s).  dump/restore use native PG16 tools.  The
    quiescence check must inspect the stopped/isolated LensFlow API, not guess
    from a zero row count.  No method may reconnect/retry outside approval.
    """

    def source_writes_quiesced(self) -> bool: ...
    def resume_api(self) -> None: ...
    def query_json(self, database: str, sql: str) -> dict[str, Any]: ...
    def dump_custom(self, source_database: str, destination: str) -> dict[str, Any]: ...
    def create_owned_restore(self, statements: tuple[str, ...]) -> None: ...
    def restore_custom(
        self, database: str, backup_path: str, flags: tuple[str, ...]
    ) -> None: ...
    def migrate_frozen_image(
        self, image_id: str, source_sha256: str, overrides: dict[str, str]
    ) -> dict[str, Any]: ...
    def constraint_probes_rolled_back(self, database: str) -> dict[str, Any]: ...
    def verify_administrator_access(self, database: str) -> dict[str, Any]: ...


class _GuardedIO:
    """Do not let a callback's private SQL/config exception escape into evidence."""

    def __init__(self, target: IO):
        self.target = target

    def __getattr__(self, name):
        def call(*args, **kwargs):
            try:
                return getattr(self.target, name)(*args, **kwargs)
            except Exception:  # noqa: BLE001 - callback exceptions may contain SQL or secrets.
                raise RehearsalError("IO_FAILED_" + name.upper()) from None

        return call


def _guard(io):
    return io if isinstance(io, _GuardedIO) else _GuardedIO(io)


def capture(
    io: IO,
    plan: Plan,
    database: str,
    revision: str,
    *,
    projection: dict[str, list[str]] | None = None,
) -> Snapshot:
    io = _guard(io)
    catalog = io.query_json(database, catalog_sql())
    actual = validate_catalog(catalog, plan, database, revision)
    columns = projection if projection is not None else actual
    require(
        all(t in actual and set(cols) <= set(actual[t]) for t, cols in columns.items()),
        "LEGACY_COLUMN_PROJECTION_LOST",
    )
    tables = sorted(set(columns) - {"alembic_version"})
    counts = io.query_json(database, table_counts_sql(tables))
    require(set(counts) == set(tables), "TABLE_COUNT_LIST_INCOMPLETE")
    require(
        all(type(n) is int and 0 <= n <= plan.max_table_rows for n in counts.values()),
        "TABLE_ROW_BUDGET_EXCEEDED",
    )
    rows, expected = {}, {}
    for table in tables:
        for normalized, output in ((False, rows), (True, expected)):
            result = io.query_json(
                database, fingerprint_sql(table, columns[table], expected_f3=normalized)
            )
            require(
                result.get("count") == counts[table]
                and re.fullmatch(r"[0-9a-f]{64}", result.get("sha256", "")),
                "ROW_FINGERPRINT_INCOMPLETE",
            )
            output[table] = result
    for fk in catalog["foreign_keys"]:
        require(
            io.query_json(database, foreign_key_violations_sql(fk)).get("violations")
            == 0,
            "FOREIGN_KEY_VIOLATION",
        )
    return Snapshot(catalog, rows, expected)


def compare_restored(before: Snapshot, restored: Snapshot) -> None:
    require(before.rows == restored.rows, "RESTORED_ROWS_DIFFER")
    for key in ("columns", "indexes", "foreign_keys", "sequences"):
        require(
            _signatures(before.catalog[key], constraint=key == "indexes")
            == _signatures(restored.catalog[key], constraint=key == "indexes"),
            "RESTORED_SCHEMA_DIFFERS_" + key.upper(),
        )
    require(
        _signatures(before.catalog["constraints"], constraint=True)
        == _signatures(restored.catalog["constraints"], constraint=True),
        "RESTORED_CONSTRAINTS_DIFFER",
    )


def compare_migrated(
    before: Snapshot,
    migrated: Snapshot,
    features: dict[str, Any],
    *,
    require_admin: bool = True,
) -> None:
    require(
        before.expected_f3_rows == migrated.rows,
        "LEGACY_ROWS_OR_EXPECTED_BACKFILL_DIFFER",
    )
    require("revoked_access_tokens" in migrated.rows, "REVOCATION_PRESERVATION_MISSING")
    for key in ("columns", "indexes", "foreign_keys"):
        require(
            _signatures(before.catalog[key], constraint=key == "indexes")
            <= _signatures(migrated.catalog[key], constraint=key == "indexes"),
            "ORIGINAL_SCHEMA_LOST_" + key.upper(),
        )
    require(
        _signatures(before.catalog["constraints"], constraint=True)
        <= _signatures(migrated.catalog["constraints"], constraint=True),
        "ORIGINAL_CONSTRAINT_LOST",
    )
    require(
        _signatures(before.catalog["sequences"])
        == _signatures(migrated.catalog["sequences"]),
        "SEQUENCE_STATE_CHANGED",
    )
    columns = {(c["table_name"], c["column_name"]) for c in migrated.catalog["columns"]}
    tables = {c["table_name"] for c in migrated.catalog["columns"]}
    constraints = {
        (c["table_name"], c["name"]) for c in migrated.catalog["constraints"]
    }
    indexes = {(i["table_name"], i["name"]) for i in migrated.catalog["indexes"]}
    require(
        NEW_COLUMNS <= columns and NEW_TABLES <= tables, "F3_COLUMNS_OR_TABLES_MISSING"
    )
    require(
        NEW_CONSTRAINTS <= constraints and NEW_INDEXES <= indexes,
        "F3_CONSTRAINTS_OR_INDEXES_MISSING",
    )
    new_fks = {
        (
            fk["table_name"],
            tuple(fk["columns"]),
            fk["ref_table"],
            tuple(fk["ref_columns"]),
        )
        for fk in migrated.catalog["foreign_keys"]
    }
    require(
        {
            ("email_identities", ("user_id",), "users", ("id",)),
            ("email_verification_challenges", ("user_id",), "users", ("id",)),
        }
        <= new_fks,
        "F3_EMAIL_FOREIGN_KEYS_MISSING",
    )
    for key in (
        "membership_backfill_errors",
        "phone_source_errors",
        "sms_source_errors",
        "new_email_rows",
    ):
        require(features.get(key) == 0, "F3_FEATURE_VALIDATION_FAILED_" + key.upper())
    # Candidate counts alone never prove anyone knows a usable password.
    if require_admin:
        require(
            features.get("admin_password_phone_candidates", 0) > 0,
            "NO_ADMIN_PASSWORD_PHONE_CANDIDATE",
        )


def rehearse(plan: Plan, io: IO, *, schema_only: bool = False) -> dict[str, Any]:
    """Explicitly called by the approved driver; creates only the retained restore DB.

    Never migrates the source DB.  Any failure raises a fixed error and preserves
    the dump/restore resources; there is deliberately no cleanup/drop callback.
    """
    plan.validate()
    io = _guard(io)
    require(io.source_writes_quiesced(), "SOURCE_WRITE_QUIESCENCE_REQUIRED")
    require(
        io.query_json("postgres", restore_admission_sql(plan)).get("exists") is False,
        "RESTORE_DATABASE_ALREADY_EXISTS",
    )
    before = capture(io, plan, plan.source_database, F2)
    backup = io.dump_custom(plan.source_database, plan.backup_path)
    require(
        backup.get("path") == plan.backup_path and backup.get("magic") == "PGDMP",
        "CUSTOM_BACKUP_INVALID",
    )
    require(
        isinstance(backup.get("bytes"), int)
        and backup["bytes"] > 5
        and re.fullmatch(r"[0-9a-f]{64}", backup.get("sha256", "")),
        "BACKUP_SHA_OR_SIZE_INVALID",
    )
    require(
        backup.get("mode") == 0o600
        and backup.get("parent_mode") == 0o700
        and backup.get("regular") is True
        and backup.get("symlink") is False,
        "BACKUP_NOT_PRIVATE_REGULAR_FILE",
    )
    require(io.source_writes_quiesced(), "SOURCE_QUIESCENCE_LOST")
    stable = capture(io, plan, plan.source_database, F2)
    compare_restored(before, stable)
    io.create_owned_restore(create_restore_sql(plan, before.catalog["identity"]))
    owned = io.query_json("postgres", restore_identity_sql(plan))
    require(
        owned.get("database") == plan.restore_database
        and owned.get("owner") == plan.app_role
        and owned.get("comment") == plan.database_comment,
        "RESTORE_OWNERSHIP_NOT_CONFIRMED",
    )
    require(
        all(
            owned.get(k) == before.catalog["identity"][k]
            for k in ("encoding", "collation", "ctype")
        ),
        "RESTORE_LOCALE_MISMATCH",
    )
    io.restore_custom(
        plan.restore_database,
        plan.backup_path,
        ("--single-transaction", "--no-owner", "--no-acl", "--exit-on-error"),
    )
    restored = capture(io, plan, plan.restore_database, F2)
    compare_restored(before, restored)
    return _finish_copy(plan, io, before, backup, schema_only=schema_only)


def resume_schema(plan: Plan, io: IO, backup: dict[str, Any]) -> dict[str, Any]:
    """Reuse only the exact owned f2 copy after fresh source/copy equality checks.

    Never restore over an existing DB, dump again, migrate source, or claim
    administrative readiness. The driver verifies the retained dump bytes/mode.
    """
    plan.validate()
    io = _guard(io)
    require(io.source_writes_quiesced(), "SOURCE_WRITE_QUIESCENCE_REQUIRED")
    owned = io.query_json("postgres", restore_identity_sql(plan))
    require(
        owned.get("database") == plan.restore_database
        and owned.get("owner") == plan.app_role
        and owned.get("comment") == plan.database_comment,
        "RESTORE_OWNERSHIP_NOT_CONFIRMED",
    )
    require(
        backup.get("path") == plan.backup_path
        and backup.get("magic") == "PGDMP"
        and backup.get("mode") == 0o600
        and backup.get("parent_mode") == 0o700,
        "RETAINED_BACKUP_NOT_VERIFIED",
    )
    before = capture(io, plan, plan.source_database, F2)
    restored = capture(io, plan, plan.restore_database, F2)
    compare_restored(before, restored)
    stable = capture(io, plan, plan.source_database, F2)
    compare_restored(before, stable)
    require(io.source_writes_quiesced(), "SOURCE_QUIESCENCE_LOST")
    io.resume_api()
    result = _finish_copy(plan, io, before, backup, schema_only=True)
    result["existing_restore_reused"] = True
    return result


def _finish_copy(
    plan: Plan, io: IO, before: Snapshot, backup: dict[str, Any], *, schema_only: bool
):
    overrides = {
        "DB_PG_NAME": plan.restore_database,
        "SMS_ENABLED": "false",
        "WECHAT_AUTH_ENABLED": "false",
        "EMAIL_ENABLED": "false",
        "NOTIFICATIONS_ENABLED": "false",
        "SMS_ACCESS_KEY_ID": "",
        "SMS_ACCESS_KEY_SECRET": "",
        "SMS_SECURITY_TOKEN": "",
        "WECHAT_APP_SECRET": "",
    }
    receipt = io.migrate_frozen_image(plan.image_id, plan.source_sha256, overrides)
    require(
        receipt.get("database") == plan.restore_database
        and receipt.get("role") == plan.app_role,
        "MIGRATOR_TARGET_OR_ROLE_MISMATCH",
    )
    require(
        receipt.get("image_id") == plan.image_id
        and receipt.get("source_sha256") == plan.source_sha256,
        "MIGRATOR_FROZEN_IDENTITY_MISMATCH",
    )
    require(
        receipt.get("before_revision") == F2
        and receipt.get("after_revision") == F3
        and receipt.get("schema_ready") is True,
        "RESTORE_MIGRATION_NOT_VERIFIED",
    )
    projection: dict[str, list[str]] = {}
    for column in before.catalog["columns"]:
        projection.setdefault(column["table_name"], []).append(column["column_name"])
    migrated = capture(io, plan, plan.restore_database, F3, projection=projection)
    features = io.query_json(plan.restore_database, f3_features_sql())
    compare_migrated(before, migrated, features, require_admin=not schema_only)
    probes = io.constraint_probes_rolled_back(plan.restore_database)
    require(
        probes.get("database") == plan.restore_database
        and probes.get("rolled_back") is True,
        "CONSTRAINT_PROBES_NOT_ROLLED_BACK",
    )
    require(
        probes.get("sqlstates") == PROBE_SQLSTATES, "CONSTRAINT_REJECTION_PROBES_FAILED"
    )
    after_probes = capture(io, plan, plan.restore_database, F3, projection=projection)
    compare_migrated(
        before,
        after_probes,
        io.query_json(plan.restore_database, f3_features_sql()),
        require_admin=not schema_only,
    )
    if schema_only:
        # This deliberately cannot produce a release-ready or full acceptance
        # result. It permits independent technical work while real administrator
        # continuity is awaiting the user decision; source DB is never migrated.
        return {
            "status": "SCHEMA_RESTORE_VERIFIED_ADMIN_ACCESS_NOT_VERIFIED",
            "release_ready": False,
            "administrator_access_verified": False,
            "source_database": plan.source_database,
            "restore_database": plan.restore_database,
            "restore_retained": True,
            "source_migrated": False,
            "revision_before": F2,
            "revision_after": F3,
            "backup": {k: backup[k] for k in ("path", "bytes", "sha256")},
            "original_table_count": len(before.rows),
            "foreign_keys_checked": len(migrated.catalog["foreign_keys"]),
            "api_image_id": plan.image_id,
            "source_sha256": plan.source_sha256,
        }
    admin = io.verify_administrator_access(plan.restore_database)
    require(
        admin.get("database") == plan.restore_database
        and admin.get("role") == "admin"
        and isinstance(admin.get("user_id"), int)
        and admin["user_id"] > 0,
        "ADMIN_ACCESS_IDENTITY_NOT_VERIFIED",
    )
    require(
        admin.get("phone_trusted") is True
        and admin.get("password_login_status") == 200
        and admin.get("me_status") == 200
        and admin.get("me_user_id") == admin["user_id"]
        and admin.get("logout_status") == 200
        and admin.get("old_token_status") == 401,
        "ADMIN_ACCESS_SEQUENCE_NOT_VERIFIED",
    )
    return {
        "status": "RESTORE_REHEARSAL_VERIFIED",
        "source_database": plan.source_database,
        "restore_database": plan.restore_database,
        "restore_retained": True,
        "source_migrated": False,
        "revision_before": F2,
        "revision_after": F3,
        "backup": {k: backup[k] for k in ("path", "bytes", "sha256")},
        "original_table_count": len(before.rows),
        "foreign_keys_checked": len(migrated.catalog["foreign_keys"]),
        "admin_user_id": admin["user_id"],
        "api_image_id": plan.image_id,
        "source_sha256": plan.source_sha256,
    }

# Roadshow B2B2C API contract

Version: roadshow-1 (2026-11-02). Base `/api/v1`. Existing JWT Authorization Bearer, logout revocation, error `{code,message,detail}` and authenticated media Blob/MediaGrant rules remain authoritative. No token in URL. B uses SMS, C uses existing native WeChat / Harmony SMS. No new paid calls are authorized by this document.

## Identity and membership

Global `User.role`: `admin` = platform administrator, `client` = consumer, `photographer` = existing B account category. Actual B permissions derive from persisted membership, never the token role alone. Company membership roles: `company_admin | photographer | staff`; states `pending | active | rejected | disabled`. Company states `pending | approved | rejected | suspended`. One pending/active membership per B user in MVP. Staff can read same-company work, cannot modify, export or administer it. Photographer can access their assigned orders and own/unassigned pending company bookings. Company admin can manage all work in their company. Platform administration is never inherited by a company admin.

`CompanyPublic`: `{id:number,name:string,description:string|null,contact_phone:string|null}`.

`Company`: CompanyPublic plus `{status,founder_user_id,reviewed_by:number|null,reviewed_at:string|null,review_reason:string|null,created_at,updated_at}`. `Membership`: `{id,company_id,user_id,role,status,is_bookable:boolean,name:string,created_at,approved_at:string|null}`. Internal membership responses never contain users' phone/email/password.

`BusinessSession`: `{user:UserResponse, company:Company|null, membership:Membership|null, legacy_access_available:boolean}`. Pending/disabled/suspended members may read their session but not company business. Global admin has null company/membership. Existing customers cannot use B authentication or onboarding. Existing B users with owned NULL-company orders retain access to those orders, without inheriting a company or unassigned legacy bookings.

## SMS B registration and authentication

Use existing `POST /auth/sms/codes` with `{phone,purpose:"register"|"login"}`; same +86 normalization, quotas, error states, pilot gates. Mock is development-only and is not real SMS evidence.

* `POST /business/register` (public, 201): `{phone,challenge_id,code,name,mode:"create",company:{name,description?:string|null,contact_phone?:string|null}}` OR `{phone,challenge_id,code,name,mode:"join",company_id:number}`. Same six-digit code/challenge format as existing SMS. Atomic OTP consumption, PhoneIdentity, B User and pending membership/company. Existing identity => 409, never role conversion. No role field accepted. New company founder role is reserved `company_admin`, inactive until platform approval. Join role starts `staff`, unbookable, pending.
* `POST /business/login` (public, 200): existing SMS login `{phone,challenge_id,code}` -> existing `TokenResponse`. Only active global B user, pending membership can log in to review page. Client => 403. Existing platform admin password access remains `POST /auth/login`, not public admin signup.
* `GET /business/session` (authenticated B/admin) -> BusinessSession.
* Existing `POST /auth/sms/link-login` retains dual password+OTP proof for legacy B users. It never converts a client into a B user. A fresh reviewed Roadshow B phone scope is required in public Staging; the old M2-R2 C-only pilot remains unable to grant this access.
* `POST /business/company` (B, 201): company create payload above; for legacy B onboarding or after rejected/disabled membership. Duplicate live membership/name =>409.
* `POST /business/join` (B, 201): `{company_id}`; only approved company. Pending staff membership.
* `POST /business/company/resubmit` (founder, 200): company create payload; own rejected company only, pending founder membership, new review cycle; audit retained.

## Directory and approvals

* `GET /companies?q=<optional>&limit=50&offset=0` (public) -> `CompanyPublic[]`, approved only, limit1..100.
* `GET /companies/{company_id}` (public) -> CompanyPublic; non-approved/not-found404.
* `GET /companies/{company_id}/photographers` (public) -> `{id:number,name:string}[]`: active global B users, active membership in this company, role photographer or company_admin, `is_bookable=true`; approved company only. No private member details.
* `GET /platform/companies?status=<optional>` (platform admin only) -> Company[].
* `PATCH /platform/companies/{id}/review` (platform admin): `{status:"approved"|"rejected"|"suspended",expected_status:<current>,reason?:string}` -> Company. CAS409 stale; pending→approved activates founder in same transaction; pending→rejected rejects founder; approved→suspended/suspended→approved; rejection reason required. Review audit persisted. Suspension blocks B data and new C bookings.
* `GET /company/members` (active company admin) -> Membership[].
* `PATCH /company/members/{membership_id}` (active same-company admin): `{status:"active"|"rejected"|"disabled",role:"photographer"|"staff",is_bookable:boolean}` -> Membership. No public company_admin promotion. Active photographer may be bookable; staff cannot. Founder company_admin cannot be demoted/disabled by this endpoint. Membership reviews are conditional and serialized; stale/illegal transition409.
* **Bookability patch DEPLOYED 2026-11-03 under separately approved scope:** `PATCH /company/members/{membership_id}/bookability` (active same-company admin): `{is_bookable:boolean}` -> Membership. A strict JSON boolean is required; all additional fields are rejected422. Only active `photographer` or `company_admin` memberships can be updated; includes the caller's founder membership. No role/status/approval timestamp changes. Inactive membership409, staff422, inactive target account cannot be enabled409, foreign member404, non-admin403, anonymous/inactive caller401. Enabling exposes the member through the shared photographer directory; disabling prevents new booking/confirmation selection but does not revoke existing orders or administrator access. No database migration. Approval: `deploy/roadshow/BOOKABILITY_PATCH_APPROVAL.md`; executed result: `docs/handoff/roadshow-evidence/bookability-patch-01/result.json`. User6 later saved the setting and confirmed visibility in B Web and phone WeChat; independent public directory readback contains User6. Handset evidence is user-confirmed, not an operator capture.

## Booking and order extension

Existing C `POST /bookings` now requires positive `company_id`; other existing fields/date/idempotency stay unchanged. `photographer_id` nullable/omitted means no preference. Backend validates approved company and active/bookable photographer of the same company; never chooses another company. Response adds nullable `company_id` (NULL denotes preserved legacy data). `/bookings` lists only own C bookings or authorized B scope.

`PATCH /bookings/{id}/confirm` retains `{photographer_id:number}`; company admin may assign an active/bookable same-company photographer, photographer only self. Creates Order with same company_id atomically with existing pending-state CAS. No approval of unassigned historical NULL-company booking by arbitrary B accounts.

Existing `OrderResponse` adds nullable `company_id`. Photo, rendition, selection, delivery and MediaGrant authorization inherit the authoritative persisted Order relationship. No request-supplied company/order/storage key substitutes authorization.

## Compatibility and rollout

New migration `f2b4c6d8e090` after `e1a3b5c7d989`: additive companies/memberships/review audit and nullable Booking/Order company foreign keys. No historical tenant assignment, no User/Identity/Pepper/JWT changes. User5 and Booking2 stay intact. The separately approved Roadshow API is deployed on 2026-11-03; see `deploy/roadshow/DEPLOYMENT_STATUS.json` for exact image, migration, bounded authentication deadline and remaining real-user checks. The old M2-R2 pilot was not extended or reused. Public Web publication remains separate.

A separately approved `roadshow-<16 hex>` pilot may use the same strict public-Staging profile, with a NEW immutable ID and absolute UTC window of at most four hours. `STAGING_AUTH_ROADSHOW_BUSINESS_PHONES` must be a nonempty proper subset of the two private approved B/C participants. B registration/login/linking rechecks this scope; the old `m2r2-*` ID rejects any B subset. Existing cumulative SMS/request reservations remain in the database. A Roadshow grant may explicitly set WeChat phone-exchange budget to ZERO while allowing existing bound customers' native wx.login; zero-budget exchanges are refused before the provider call. No public Mock, auto-renewal, role conversion or new phone-exchange authorization is implied.

Web removes `/client*` consumer routes; preserves photographer workflow routes and design system. New company/session gates precede business access. WeChat/Harmony keep all C workflows and add company + optional photographer selection. Development isolated API tests are not official WeChat/SMS or device integration proof.

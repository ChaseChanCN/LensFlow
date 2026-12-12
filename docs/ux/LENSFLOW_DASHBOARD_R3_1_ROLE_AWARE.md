# LensFlow Dashboard R3.1 Role-Aware Candidate

Date: 2026-11-08

## Scope

R3.1 refines the existing local preview at `/dev/dashboard-r3`. The production-facing `/dashboard` remains the R2 implementation. No authentication, backend source, Orders, PhotoWorkbench, tenant permissions, or database schema was changed. This candidate is not deployed and no commit or push was made.

The browser used isolated synthetic accounts and copied local demo data. Names, order numbers, dates, and totals in the images are fixture data, not live business results.

## Role composition and focus selection

- Company administrators see actionable company bookings and orders first. A company-owned, active, editable photo order appears as a secondary “Continue creating” panel. A newer NULL-company history order cannot take this focus.
- Photographers see the “Continue creating” panel first. The candidate must be an active company order assigned to the current photographer, in an editable stage, and pass the existing `hasOrderWriteAccess` check.
- Staff see the company order and booking progress in a read-only list. No retouch, upload, delivery publishing, member approval, or photographer administration action is exposed in the candidate task area.
- NULL-company personal history stays in “本人历史 · 未关联公司”, outside company overview counts and task focus. Existing history access and return context remain available.
- When a company has no eligible order with a readable photo, the candidate omits the photo focus and keeps the task layout. Order 711 in the no-photo fixture demonstrated this fallback.
- Platform administrators and pending company identities remain on their existing separate workspaces/status flow.

Selection reuses the existing dashboard classifier, write-access rule, recent-order ordering, bounded six-order candidate set, and private thumbnail metadata pool. It does not create new image requests or infer editability from the UI role alone.

## Activity history

The heatmap counts only events returned by the existing, authorized order timeline reads. It does not infer past activity from `updated_at` and does not add draft, photo-edit, rendition, or delivery events that are not present in those timelines. The displayed scope identifies company events versus personal activity and excludes NULL-company history from the company view. The UI labels the current calendar basis as Shanghai time.

The candidate retains “最近90天” and “近一年”. A browser check selected the 90-day range and showed `2026-08-11 — 2026-11-08`. The fixture populated visible days for interaction checks; all figures in that local run are synthetic. The isolated API was also made to return HTTP 503 for the timeline endpoint; the page displayed “活动记录读取失败。重试活动记录” rather than a zero-activity state. The temporary failure marker was removed after the check. No production database or migration was involved.

## Browser evidence

Screenshots are stored in [dashboard-r3-1-evidence](dashboard-r3-1-evidence/). The R3 and R3.1 admin images use 1440×1000 and the same copied fixture data. Other preserved images are labelled by the actual screenshot dimensions.

| Evidence | What it demonstrates |
| --- | --- |
| `dashboard-r3-1-evidence/r3-admin-1440-light.png` | R3 baseline: company admin showed history order 710 as the large project focus and placed the project before tasks. |
| `dashboard-r3-1-evidence/r31-admin-1440-light.jpg` | R3.1 admin: tasks precede company focus 705; personal history 710 is separately grouped. |
| `dashboard-r3-1-evidence/r31-admin-1280-light.png` and `dashboard-r3-1-evidence/r31-admin-1280-dark.png` | 1280-pixel admin layout in light and dark themes. |
| `dashboard-r3-1-evidence/r31-photographer-1440-light.jpg` | Photographer focus order 705 precedes tasks. |
| `dashboard-r3-1-evidence/r31-staff-1280-light.png` | Staff company progress is read-only, with no featured editor project. |
| `dashboard-r3-1-evidence/r31-staff-1440-light.jpg` | Staff read-only company progress at 1440×1000. |
| `dashboard-r3-1-evidence/r31-no-photo-1440-light.png` | No-photo company fallback: compact task list, no forced historical photo focus. |
| `dashboard-r3-1-evidence/admin-390-light.jpg`, `dashboard-r3-1-evidence/photographer-390-light.jpg`, `dashboard-r3-1-evidence/staff-390-light.jpg` | 390×844 light-theme first-screen views for all three roles. |

The R3 baseline image is 1440×1000. The separately captured R3.1 1440×1000 administrator image is the direct same-size comparison. Saved 1280 screenshots are 1280×950 captures. A complete screenshot set for every role × viewport × theme was not produced; the omitted combinations were checked through browser layout state and overflow measurements, not represented as screenshot evidence. Existing pointer-glow hooks and styles were left in place, but a multi-position pointer-hover matrix was not captured as separate acceptance evidence.

## Interaction checks

- Administrator preview showed task area before the project; order 705 was in the company scope and order 710 was in personal history.
- Photographer preview showed order 705 first, assigned to the current photographer. The user could open `/orders/705/photos/1705/edit?from=order&returnTo=...`; the real PhotoWorkbench loaded with the private preview. Returning through the order brought the user back to the R3 preview. No business change was submitted.
- Staff preview exposed no edit/admin links. The “订单管理” resource opened `/orders?returnTo=%2Fdev%2Fdashboard-r3` and an authorized order detail opened from that list with read-only copy.
- The activity range switch and timeline failure/retry state were exercised in the browser. The isolated failure switch was removed afterwards.
- Browser DOM checks at 1440, 1280, and 390 CSS pixels reported no document-width overflow in the tested role states. All three 390-pixel light screenshots are 390×844. Existing private thumbnail resources rendered for the selected project. The no-photo fixture had no project focus.

## Changes

- `frontend/src/components/workspace/useR3Project.ts` — restrict featured projects to company scope and, for photographers, their assigned editable orders; wait for higher-ranked pending metadata before selecting a lower-ranked candidate.
- `frontend/src/pages/photographer/DashboardR3Preview.tsx` — role-ordered task/project layout; separate personal NULL-company history; company-scoped overview and booking-failure notice.
- `frontend/src/pages/photographer/dashboard-r3.css` — candidate-only layout ordering and controlled photo/copy proportions, retaining the existing brand variables and effects.
- `frontend/src/pages/photographer/DashboardR3Preview.test.tsx` — four role/history/focus regressions in addition to the original candidate tests.

The test changes were made in files that were already untracked in the user's working tree; they remain uncommitted. The repository's pre-existing working-tree state was preserved.

## Verification

- Targeted Vitest: **5 files, 55 tests passed** (Dashboard R3 preview, dashboard navigation/tasks, Orders page, PhotoEditor page).
- TypeScript and Vite production build: **passed**, 319 modules transformed.
- Oxlint: **passed**, with 6 existing warnings in DarkroomVideoBackground, ParticlePortrait, Checkbox, and AssetGrid; none came from the R3.1 files.
- Browser: all three roles, the 90-day activity switch, 503 failure state, order resource/detail route, actual PhotoWorkbench route, and return path were exercised against the local React application.
- Repository source/hash review found four changed application files listed above. The existing backend, formal R2 page, Layout, Orders, PhotoWorkbench, LandingPage, and all 19 `.demo/data` files were unchanged from the captured baseline. HEAD remained `02eeb17bf3e7c35be9486bf84e0d854098450e81`. The report and R3.1 evidence screenshots are additional untracked files from this continuation; pre-existing status entries were preserved.

## Running preview

Local preview: [http://127.0.0.1:5173/dev/dashboard-r3](http://127.0.0.1:5173/dev/dashboard-r3). It runs on Vite port 5173 and an isolated local FastAPI fixture service on port 8001. The preview remains on the role-aware candidate; the formal `/dashboard` route remains R2. The preview should be treated as a local comparison environment, not a production or live-account view.

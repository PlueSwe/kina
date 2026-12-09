# HANDOFF — Kina / Shanghai jobs

Updated: 2026-12-09 20:08 Europe/Stockholm
Current computer: Samsung-Galaxy-Book4
Project folder: `G:\Min enhet\Dokument\ai-projekt\codex\kina`
Latest verified GitHub commit before local work: `31153ee` (`Refresh Shanghai IT job listings`)

## Current objective
Keep Kina as a standalone project and publish a broader, accurate Shanghai IT-job list without changing the separate TechCareer project.

## Work completed locally
- Reconciled the stale Drive checkout with the latest GitHub `main` (13 commits behind) before continuing.
- Merged the current GitHub list (114 ads) with the separately researched, same-day checked list and the extra Drive records: 216 unique job URLs, 198 retained in `curated_jobs.json` for direct checking.
- Restored the role/language filters, desktop heading sorting, and mobile sort control. Mobile headings are `Tjänst / företag`, `EN`, `CN`.
- Added Cargill, Siemens, and ABL Jobs to the page source list; the register now has 43 sources.
- Updated the standalone GitHub Actions schedule to once daily, with change-triggered runs for source, collector, curated-data, and page changes. It discovers new ads from ChinaJob and SmartShanghai, checks stored original job URLs, removes explicit 404/410 or closed listings, marks temporary blocks as unknown, and expires ads after 14 days without successful verification.
- Clarified in the page and README that account/member-limited and other manual sources are not automatically searched for new ads. The separate TechCareer deployment workflow publishes the Kina `site/` folder three times daily; no personal computer needs to stay on.

## Verification
- `python -m py_compile scripts/update_jobs.py` — passed.
- Inline page JavaScript `node --check` — passed.
- Mocked open, expired, 404, blocked, login-page, and 14-day expiry checks — passed.
- Data validation — 216 unique URLs; 198 curated records; all 43 registered sources listed; required job fields and HTTPS links present.
- `git diff --check` — passed.
- Tracked-file scan for `.env`, secrets, credentials, and tokens — no matches.
- A change-triggered Actions run is being started by this workflow update; post-publish mobile/laptop verification is still pending.

## Blockers / limitations
- New-role discovery is automated only for ChinaJob and SmartShanghai. The other public, account-limited, member-limited, recruiter, and employer sources are listed for manual discovery; their existing saved ad URLs are checked by the scheduled workflow.
- FTP deployment has not yet been confirmed from this checkout.

## Next concrete steps
1. Review the final diff, commit the Kina-only changes, and push to `PlueSwe/kina:main`.
2. Confirm the change-triggered collection workflow succeeds and the TechCareer `publish-kina.yml` deployment succeeds.
3. Open `https://techcareer.se/kina/` and verify the live count, filters, desktop sorting, and portrait mobile headings/sorting before reporting completion.

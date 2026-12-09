# Kina — Shanghai IT jobs

This is a standalone project and repository for Shanghai-based IT jobs where English or Swedish may be workable. It owns its source catalogue, collection code, data, and publication workflow; it does not reuse TechCareer job sources or its importer.

Public destination: https://techcareer.se/kina/

## Sources

The project tracks ChinaJob, SmartShanghai, eChinacities, HiredChina, LinkedIn, BOSS直聘, Liepin, Zhaopin, 51job, SwedCham China, Business Sweden, Shanghai Government Jobs Opportunities, and employer career pages for Scania, Ericsson, ABB, Atlas Copco, SKF, IKEA, and Volvo Cars. `sources.json` marks public automated feeds separately from account/member-limited manual sources; manual sources are not represented as automatically scraped.

## Daily publishing

GitHub Actions refreshes the public listings three times a day and publishes only `site/` to `/public_html/kina/`. The repository needs Actions secrets `FTP_SERVER`, `FTP_USERNAME`, and `FTP_PASSWORD`, configured for the same hosting account as the existing TechCareer site.

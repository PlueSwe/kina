# Kina — Shanghai IT jobs

This is a standalone project and repository for Shanghai-based IT jobs where English or Swedish may be workable. It owns its source catalogue, collection code, data, and publication workflow; it does not reuse TechCareer job sources or its importer.

Public destination: https://techcareer.se/kina/

## Sources

The project tracks ChinaJob, SmartShanghai, eChinacities, HiredChina, LinkedIn, BOSS直聘, Liepin, Zhaopin, 51job, SwedCham China, Business Sweden, Shanghai Government Jobs Opportunities, and employer career pages for Scania, Ericsson, ABB, Atlas Copco, SKF, IKEA, and Volvo Cars. `sources.json` marks public automated feeds separately from account/member-limited manual sources; manual sources are not represented as automatically scraped.

## Automatic updates and publishing

GitHub Actions runs without a personal computer once daily, and also runs when the collector, curated job list, source catalogue, or page is changed. It collects new listings from the ChinaJob and SmartShanghai public feeds, checks the original URLs for the curated listings in `curated_jobs.json`, drops ads that return 404/410 or explicit closure text, and keeps temporarily unreachable ads marked as unknown for another attempt. An ad that cannot be verified expires after 14 days since its last successful check. The account- and member-limited sources remain manual discovery sources; they are not claimed as automatically searched.

The standalone repository collects job data once daily. The separate TechCareer repository publishes only this project’s `site/` directory to `/public_html/kina/` three times daily, so the daily collection is published in the next deploy. Both workflows use GitHub Actions and the existing FTP configuration; no PC needs to stay on.

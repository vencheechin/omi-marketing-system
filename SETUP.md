# Setting up the weekly connection (for IT)

The page is at https://vencheechin.github.io/omi-marketing-system/ (turn on Settings > Pages > Deploy from a branch > main / root).
Every Monday the workflow in `.github/workflows/weekly.yml` refreshes it. Add keys under
**Settings > Secrets and variables > Actions > New repository secret**. Never paste keys into chat, code or config files.

| Secret | What it is | Needed for |
|---|---|---|
| `ANTHROPIC_API_KEY` | API key from console.anthropic.com (OMI's organisation) | Everything: analysis, brand checks, PK watch |
| `META_ACCESS_TOKEN` | System User token for OMI's Meta app (below) | Instagram and Facebook: Live posts, Monthly plan, PK target photos |
| `APIFY_TOKEN`, `YOUTUBE_API_KEY`, `TIKHUB_TOKEN` | Social listening providers (optional) | Real posts in Marketing Radar |
| `SMTP_*`, `LARK_WEBHOOK_URL`, `SLACK_WEBHOOK_URL` | Delivery (optional) | Weekly email or chat message |

## Meta (free)
1. Each brand's Instagram is a **Business** account, linked to the brand's Facebook Page, in OMI's Meta Business portfolio.
2. developers.facebook.com > Create app > type **Business**, connected to OMI's business portfolio.
3. Meta Business Settings > Users > **System users** > Add (Admin) > assign the app and each brand's Page and Instagram account.
4. Generate token for that system user with: `instagram_basic`, `instagram_manage_insights`, `pages_show_list`, `pages_read_engagement`, `business_management`. Expiry: Never.
5. Save it as the `META_ACCESS_TOKEN` secret.
6. To find the account ids: run `META_ACCESS_TOKEN=... python -m radar.meta discover` inside `system/`, then put the brands OMI wants under `meta.accounts` in `system/config.yaml` (or ask Claude to).

Reach, saves and views stay off the public page unless `meta.public_metrics` is set to `true`.
Run it any time from the **Actions** tab > OMI Marketing System weekly > Run workflow.

# lviv-waiter-bot

Telegram vacancy monitor for waiter / waiter assistant / runner jobs in Lviv.

## Automated sources

### Telegram public previews

The bot checks public Telegram web previews:

- `@waiters_lviv` — waiter-specific Lviv vacancies
- `@lvivjob`, `@jobslviv` — Lviv vacancy channels
- `@yerobotalv`, `@rabota_lvovq`, `@lvov_rabota_robotaq`
- `@joblviv`, `@work_job_lviv`, `@Robota_Lviv_Jobs`
- `@Lviv_robota`, `@lvivrobota_ua`, `@lvivworkup`
- `@rob0ta_Lviv`, `@LVIVCITY_robota`, `@robota_lviv_vacancy`

Some group links may not expose a public message preview. A configured source is not counted as readable until the scheduled run confirms it; see the Actions logs for `ДІАГНОСТИКА` and `ПОМИЛКА ЧИТАННЯ`.

### Public job-board pages

The bot also checks public search result pages for fresh waiter-related posts:

- [Work.ua — waiter jobs in Lviv](https://www.work.ua/jobs-lviv-%D0%BE%D1%84%D0%B8%D1%86%D0%B8%D0%B0%D0%BD%D1%82/)
- [Robota.ua — waiter jobs in Lviv](https://robota.ua/ua/zapros/ofitsiant/lviv)
- [RobotaV — Lviv HoReCa vacancies](https://robotav.lviv.ua/vacancies/c/hrf/)

These are public-page parsers, not authenticated integrations. Job-board markup can change; source errors are logged and do not stop other sources from being scanned. The bot uses a conservative freshness check to avoid sending old search results.

Jooble offers an official REST API, but requires a separate API key. It is not activated unless `JOOBLE_API_KEY` is configured and the API adapter is added.

## Filtering and delivery

- Waiter, waiter assistant and runner role terms are matched in Ukrainian, Russian and English.
- A post mentioning another city is not rejected if it also clearly mentions Lviv.
- Posts are checked for freshness, then deduplicated by source ID / URL and normalized text.
- Telegram delivery is recorded only after Telegram's API accepts the message.
- If every source is unavailable, the workflow fails instead of silently reporting zero vacancies.
- The workflow validates Python syntax before running and limits each job to 10 minutes.

## Schedule and state

GitHub Actions runs every 20 minutes (GitHub may delay scheduled workflows) and supports manual `workflow_dispatch`. A concurrency group prevents overlapping runs. Deduplication state is restored and saved with GitHub Actions cache.

Required repository secrets:

- `BOT_TOKEN`
- `CHAT_ID` (one destination) or `CHAT_IDS` (comma-separated destinations)

The bot no longer contains a hard-coded recipient ID.

## Viber

Viber invite links do not grant this Telegram bot access to community messages. Private communities require a supported integration and administrator permissions. Do not provide personal account passwords, session files, or authentication codes. Viber is not represented as an automated source until a supported, authorized integration exists.

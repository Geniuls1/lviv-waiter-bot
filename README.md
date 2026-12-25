# lviv-waiter-bot

Freelance waiter job finder in Lviv.

## Sources scanned automatically

The bot reads public Telegram previews (last 24 hours) from the following sources:

- `@waiters_lviv` — waiter/barista/bartender vacancies
- `@lvivjob`, `@jobslviv`
- `@yerobotalv`
- `@rabota_lvovq`
- `@lvov_rabota_robotaq`
- `@joblviv` (chat)
- `@work_job_lviv` (chat)
- `@Robota_Lviv_Jobs` (chat)
- `@Lviv_robota` (chat)
- `@lvivrobota_ua` (chat)
- `@lvivworkup` (chat)

Some public Telegram groups do not expose a web preview. The bot logs a read error for those sources; a link in this list does not mean messages are accessible. The bot only sends posts matching waiter-related keywords and the Lviv filter.

## Additional Viber communities (manual join / review)

These public invite links were found for Lviv job communities:

- [Є робота! Львів (Viber)](https://invite.viber.com/?g2=AQA4KcPKJn8dKEwV2cuRFneZOr2fRIsnHVnilQ8wDcXh6HR%2Fh%2BFwUO%2BeX9HtG2K9&lang=uk)
- [Робота Львів (Viber)](https://invite.viber.com/?g2=AQBmxL4mRRtkP0lvsH8mf04DEMu94TnILtjJ2PA8fbKaiynCcM2QrdR2YSKXnF7p)
- [Robotalviv / робота Львів (Viber)](https://invite.viber.com/?g2=AQBRdYMAzkjGUkptUO5WFM3fciID8XA%2FS9E%2Fhpvldf0GwSuzrtf2gUetb3KxHeGe&lang=null&mi=1380)
- [UA Вакансії. Львів. Робота (Viber)](https://invite.viber.com/?g2=AQBkFj4kG6%2BA1FJj5yB7Ss1RnNK8k%2FLg9Ibv0ytlXNiW0U%2B4iRMrMyhQ6jYuKZRK)

**Viber limitation:** an invite link only allows a person to join. It does not grant this Telegram bot access to community messages. Automated reading requires a supported Viber bot/community integration and the appropriate administrator permissions; do not share private account credentials or session files.

## Job-board alerts to enable

These sites already provide searchable Lviv waiter vacancies. The most reliable way to include their newest listings is to enable their native saved-search notifications and forward relevant alerts to the bot's Telegram chat:

- [Work.ua — waiter vacancies in Lviv](https://www.work.ua/jobs-lviv-%D0%BE%D1%84%D1%96%D1%86%D1%96%D0%B0%D0%BD%D1%82/)
- [Robota.ua — waiter vacancies in Lviv](https://robota.ua/ua/zapros/ofitsiant/lviv)
- [OLX Робота](https://www.olx.ua/uk/rabota/)
- [Jooble](https://ua.jooble.org/)

Work.ua documents saved-search notifications through email, Telegram, website notifications and push. Configure a saved search for “офіціант” + “Львів”; Robota.ua also offers job-search subscriptions through its service. The bot does not currently scrape authenticated job-board accounts.

## Configuration

GitHub Actions runs the search on a schedule and can also be started manually with `workflow_dispatch`. Required secrets:

- `BOT_TOKEN`
- `CHAT_ID`

The bot reads public Telegram web previews; it does not log in to Telegram user accounts, access private groups, or bypass platform access controls.

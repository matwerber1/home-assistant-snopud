# Privacy

Home Assistant stores the email and password in the config entry and reuses
them after restarts. Session cookies stay in memory. When a session expires,
the integration signs in again and retries the download once. A rejected login
or interactive challenge can still require your help. Protect the configuration
directory and backups. The integration contacts [MySnoPUD](https://my.snopud.com/)
over HTTPS and parses account exports locally. It stores interval history
in `/config/snopud-<entry>.db` and hourly statistics in Recorder.
Usage history can reveal household activity. Keep it private.

[Documentation index](overview.md)

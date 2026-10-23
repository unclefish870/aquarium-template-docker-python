"""The Django interface (UI-04).

Accounts with the administrator role, login, settings, status, backup, the admin, `/health` and
`/llms.txt`. Building block `web-django`. `serve` starts it with Waitress (UI-02), `manage` runs
Django's administration commands; the pages call the same use cases as the CLI, through the wired
program. There is no `manage.py` and no settings module of its own: settings.py translates the
program's `Settings` (FMT-13).
"""

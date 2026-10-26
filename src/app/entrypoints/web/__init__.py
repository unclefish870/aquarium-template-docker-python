"""The web interface (UI-01 to UI-05): Django with the Vue app, served by `serve`.

`serve` starts Django (UI-02), `manage` runs Django's administration commands; the pages and the
JSON endpoints call the same use cases as the CLI, through the wired program. Django renders only
the sign-in and error pages (UI-03); everything else is the Vue app under /app/. There is no
`manage.py` and no settings module of its own: settings.py translates the program's `Settings`
(FMT-13). Also here: the site state, background operations, `/llms.txt`, the protections, the
values of the pages and the styles.
"""

"""The addresses of the program's own pages: a file of the project, not of Aquarium Core (QUA-14).

browsing.py adds them to `APP_PATHS`, so that the checks of every page (CSP, console errors, labels,
names, axe; UI-14) reach them. Each view of `frontend/src/project/routes.ts` with a fixed address
stands here, below `/app`, for example `"/app/invoices"`. A change here or in the project's frontend
runs those browser tests of Aquarium Core even while Aquarium Core is unchanged.
"""

PROJECT_PAGES: tuple[str, ...] = ()

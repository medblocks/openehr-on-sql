# The web page

A page for `ehrsql compile`: choose an example template or upload an operational template, see the ODCS contract,
and convert it into the formats the Data Contract CLI exports (dbt, Great Expectations, DQX, SodaCL, SQL, Excel,
HTML and others). It uses the same compiler as the command line; it does not test data or export to a CDR, and it
keeps nothing.

DQX is the one format the page writes itself (`dqx.py`): the Data Contract CLI's DQX export passes on only rules
already written as DQX checks, and a compiled contract has none. The page translates the contract's rules into DQX
checks, and lists in a comment the few it cannot (rules across rows or tables).

```sh
uv run --group web uvicorn web.app:app --reload --reload-dir web   # http://localhost:8000
```

The page calls the API at paths relative to itself, so it can be served at `/` or under a prefix.

## Container

```sh
docker build -f web/Dockerfile -t openehr-on-sql-web .
docker run -p 8080:8080 openehr-on-sql-web
```

## Where it runs

The page is served at <https://medblocks.com/openehr-on-sql/>. The website (the `medblocks/medblocks.com` repository, `src/middleware.ts`) proxies that path to the Cloud Run service `openehr-on-sql` in `us-central1`, project `our-velocity-330707`. It scales to zero when nobody uses it, and to at most 3 instances.

Every push to `main` that changes `src/`, `web/`, the example templates or the dependencies runs [`.github/workflows/deploy-web.yml`](../.github/workflows/deploy-web.yml): the web tests, then a new image and a new revision. GitHub signs in to Google Cloud through workload identity federation (the `openehr-on-sql` provider of the `github-actions` pool, which accepts only this repository's `main` branch) as `github-openehr-on-sql@`, which can only push images and deploy this one service. The service runs as `openehr-on-sql-run@`, which has no permissions.

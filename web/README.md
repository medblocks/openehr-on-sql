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

## The specification

The page serves the specification at `spec/` (so at <https://medblocks.com/openehr-on-sql/spec/>): the Antora site that `antora-playbook.yml` builds from `docs/`. The image builds it in its first stage. From a checkout, the page serves `build/site` once it is built:

```sh
npx -y -p @antora/cli@3.1 -p @antora/site-generator@3.1 -p asciidoctor-kroki@0.18 antora antora-playbook.yml
```

`/spec` redirects to `spec/`, relative, so that the redirect keeps the `/openehr-on-sql` prefix of the website's proxy.

## Container

```sh
docker build -f web/Dockerfile -t openehr-on-sql-web .
docker run -p 8080:8080 openehr-on-sql-web
```

## Where it runs

The page is served at <https://medblocks.com/openehr-on-sql/>. The website (the `medblocks/medblocks.com` repository, `src/pages/openehr-on-sql/[...path].ts`, running on Cloudflare Workers) splits requests between two origins:

- **Static UI, `/spec/`, `/api/meta`, and `/api/examples/*`** are pre-rendered by [`scripts/prerender_web.py`](../scripts/prerender_web.py) into `gs://medblocks-openehr-on-sql-static` and served through Cloudflare's edge cache (`caches.default`, 60s TTL + stale-while-revalidate). Reading the specification or exploring the example templates never wakes Cloud Run.
- **Dynamic endpoints (`/api/compile`, `/api/export`, `/api/bundle`, `/api/health`)** are proxied to the Cloud Run service `openehr-on-sql` in `us-central1`, project `our-velocity-330707`. When a visitor opens the page, `app.js` fires a low-priority background `GET api/health` so Cloud Run wakes up while they explore.

The Cloud Run service scales to zero when nobody uses it, and to at most 3 instances. It uses instance-based billing (`--no-cpu-throttling`): with request-based billing an instance has almost no CPU once a response is sent, and the thread that keeps uploaded templates (below) would stall. An idle instance is shut down after about 15 minutes.

Every push to `main` that changes `src/`, `web/`, the specification (`docs/`), the example templates or the dependencies runs [`.github/workflows/deploy-web.yml`](../.github/workflows/deploy-web.yml): the web tests, syncing the pre-rendered static site to `gs://medblocks-openehr-on-sql-static`, then a new slim Docker image and a new Cloud Run revision. GitHub signs in to Google Cloud through workload identity federation (the `openehr-on-sql` provider of the `github-actions` pool, which accepts only this repository's `main` branch) as `github-openehr-on-sql@`, which can only sync the static bucket, push images, and deploy this one service. The service runs as `openehr-on-sql-run@`, which has no permissions.

## Uploaded templates

Each uploaded template is kept once in the private bucket `gs://medblocks-openehr-on-sql-uploads`, under `templates/<sha256>.opt`, so a template that fails can be added to `tests/templates`. Its metadata says what compiling it did (`outcome`: compiled, refused or error, with the `detail`), the file name, the template id and the version of `ehrsql`. [`keep.py`](keep.py) writes it on its own thread after compiling, so the page does not wait. It is on only where `UPLOADS_BUCKET` is set (the Cloud Run service); the service may create objects in the bucket, not read or replace them. Examples are not kept.

To list the ones that did not compile:

```sh
gcloud storage objects list 'gs://medblocks-openehr-on-sql-uploads/templates/*' --format='table(name.basename(),custom_fields.outcome,custom_fields.filename,custom_fields.detail)' | grep -v compiled
```

"""Keep each uploaded template once, in a Cloud Storage bucket, to add to the tests when one fails.

The upload runs on its own thread after compiling, so the page never waits for it, and a failure is only logged.
A template is named by the SHA-256 of its bytes, and is written only if that name is new: the same template
uploaded twice is kept once. Its metadata says what compiling it did (compiled, refused, error).

Nothing is kept unless UPLOADS_BUCKET names a bucket (it is set on the Cloud Run service, not locally).
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

log = logging.getLogger("openehr_on_sql.web.keep")

BUCKET = os.environ.get("UPLOADS_BUCKET", "")
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="keep")
_lock = threading.Lock()
_bucket = None


def _get_bucket():
    global _bucket
    with _lock:
        if _bucket is None:
            from google.cloud import storage  # imported here: a cold start without uploads never pays for it

            _bucket = storage.Client().bucket(BUCKET)
        return _bucket


def _clean(value: str, limit: int = 1500) -> str:
    # Metadata values are headers: one line, and not too long.
    return " ".join(str(value).split())[:limit]


def _write(xml: bytes, name: str, outcome: str, detail: str, template_id: str, version: str) -> None:
    from google.api_core.exceptions import Forbidden, PreconditionFailed

    digest = hashlib.sha256(xml).hexdigest()
    blob = _get_bucket().blob(f"templates/{digest}.opt")
    blob.metadata = {
        "filename": _clean(name, 200),
        "outcome": outcome,
        "detail": _clean(detail),
        "template_id": _clean(template_id, 200),
        "ehrsql": version,
        "uploaded": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    try:
        blob.upload_from_string(xml, content_type="application/xml", if_generation_match=0)
        log.info("kept %s (%s, %s)", digest, outcome, name)
    except PreconditionFailed:
        pass  # kept before
    except Forbidden:
        # The service may create objects but not replace them, so an existing name can also come back as 403.
        log.warning("not kept %s: it exists, or the service may not write to %s", digest, BUCKET)


def _write_logged(*args) -> None:
    try:
        _write(*args)
    except Exception:  # noqa: BLE001  keeping a template must never break the page
        log.exception("could not keep an uploaded template")


def keep(xml: bytes, name: str, outcome: str, detail: str = "", template_id: str = "", version: str = "") -> None:
    """Keep the template in the background, if a bucket is set. Returns at once."""
    if BUCKET:
        _pool.submit(_write_logged, xml, name, outcome, detail, template_id, version)

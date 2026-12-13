import hashlib
import os
from datetime import datetime, timezone as dt_timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.contrib.staticfiles import finders
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from apps.ifc_validation_models.models import ValidationRequest
from ..datamodel.report import TaskSummary
from .full import build_full_report
from ..datamodel.load import load_model_summary, load_report

RENDER_VERSION = '1'

# How long after completion, or after a retry was queued, the dashboard still waits for the PDF.
PDF_PENDING_SECONDS = 300


def artifact_path(request):
    # A new validation run has a new identity; an older PDF is never advertised.
    identity = f'{RENDER_VERSION}:{request.pk}:{request.started}:{request.completed}:{request.model_id}'
    digest = hashlib.sha256(identity.encode()).hexdigest()[:20]
    root = Path(getattr(settings, 'VALIDATION_REPORT_ROOT', Path(settings.MEDIA_ROOT) / '.reports'))
    return root / request.public_id / f'{digest}.pdf'


def failure_path(request):
    """Marker written when rendering gave up; next to the PDF, so it shares its identity and lifetime."""
    return artifact_path(request).with_suffix('.failed')


def retry_path(request):
    """Marker written when the owner queued the rendering again; its age bounds the wait."""
    return artifact_path(request).with_suffix('.retry')


def pdf_state(request, now=None):
    """
    'ready', 'pending' or 'failed' for a request that can have a PDF; None while it is still
    being validated or after its file was removed.

    'failed' is final until someone retries. It also covers a rendering that left no marker
    (its worker was killed, or it ran before the marker existed) once the wait is over, so the
    dashboard never waits forever.
    """
    if not request.has_final_status or request.file_removed:
        return None
    if artifact_path(request).is_file():
        return 'ready'
    if failure_path(request).is_file():
        return 'failed'
    try:
        retried = datetime.fromtimestamp(retry_path(request).stat().st_mtime, tz=dt_timezone.utc)
    except FileNotFoundError:
        retried = None
    now = now or timezone.now()
    waiting = any(moment and (now - moment).total_seconds() < PDF_PENDING_SECONDS for moment in (request.completed, retried))
    return 'pending' if waiting else 'failed'


def record_pdf_failure(request_id, reason):
    """Leave the failure marker for the current run of this request. Never raises: it is bookkeeping."""
    try:
        request = ValidationRequest.objects.filter(pk=request_id, deleted=False).first()
        if request is None or not request.has_final_status or request.file_removed:
            return
        marker = failure_path(request)
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(f'{timezone.now().isoformat()} {reason}\n')
    except OSError:
        pass


def request_pdf_retry(request):
    """Clear the failure and note that the rendering was queued again."""
    marker = retry_path(request)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(f'{timezone.now().isoformat()}\n')
    failure_path(request).unlink(missing_ok=True)


def remove_pdf(request):
    folder = artifact_path(request).parent
    if folder.exists():
        for pattern in ('*.pdf', '*.failed', '*.retry'):
            for path in folder.glob(pattern):
                path.unlink(missing_ok=True)


def load_full_report(request):
    inputs = {kind: load_report(request, kind, include_successful_syntax=True)
              for kind in ('file', 'syntax', 'schema', 'normative', 'industry')}
    latest = {}
    for task in request.tasks.order_by('-id'):
        latest.setdefault(task.type, task)
    tasks = tuple(TaskSummary(task.get_type_display(), task.get_status_display())
                  for task in sorted(latest.values(), key=lambda task: task.id))
    summary = load_model_summary(request)
    return build_full_report(inputs, generated_at=timezone.now().strftime('%d %B %Y · %H:%M UTC'),
                             validation_state=request.get_status_display(),
                             tasks=tasks, signature_status=summary.signatures_status, security_status=summary.security_status)


def static_asset_uri(url):
    """Only template-owned static assets can be fetched, never links from IFC data."""
    parsed = urlsplit(url)
    static = urlsplit(settings.STATIC_URL)
    if parsed.scheme not in ('http', 'https') or parsed.netloc not in ('report.invalid', static.netloc) or not parsed.path.startswith(static.path):
        raise ValueError(f'PDF asset is not a local static resource: {url}')
    name = unquote(parsed.path.removeprefix(static.path))
    if '..' in Path(name).parts:
        raise ValueError('Invalid PDF asset path')
    path = finders.find(name)
    if not path:
        raise FileNotFoundError(name)
    return Path(path).resolve().as_uri()


def render_pdf(document):
    from weasyprint import HTML, URLFetcher

    class StaticAssets(URLFetcher):
        """Restrict PDF asset fetching to the report's local static files."""

        def fetch(self, url, headers=None):
            return super().fetch(static_asset_uri(url), headers)

    html = render_to_string('report/page.html', {'pdf': True, 'document': document, 'report': document.file})
    return HTML(string=html, base_url='https://report.invalid/',
                url_fetcher=StaticAssets(allowed_protocols={'file'}, fail_on_errors=True)).write_pdf(
        presentational_hints=True)


def generate_pdf(request_id, *, force=False):
    request = ValidationRequest.objects.select_related('model', 'created_by', 'model__produced_by').get(pk=request_id)
    if request.deleted or request.file_removed or not request.has_final_status:
        return None
    target = artifact_path(request)
    if target.is_file() and not force:
        return target
    payload = render_pdf(load_full_report(request))
    with transaction.atomic():
        current = ValidationRequest.objects.select_for_update().get(pk=request_id)
        if current.deleted or current.file_removed or not current.has_final_status or artifact_path(current) != target:
            return None  # deleted/revalidated while rendering
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with NamedTemporaryFile(dir=target.parent, suffix='.tmp', delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(payload)
            os.replace(temporary, target)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
        for marker in (failure_path(current), retry_path(current)):
            marker.unlink(missing_ok=True)
    return target

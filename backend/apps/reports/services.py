import uuid
from dataclasses import dataclass

from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.permissions import role_codes

from .builders import REPORTS, allowed_params
from .render_pdf import render_pdf
from .render_xlsx import render_xlsx

OUTPUTS = {"pdf": ("application/pdf", "pdf"), "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"), "json": ("application/json", "json")}


@dataclass
class Generated:
    report: object
    content: bytes | None
    content_type: str
    filename: str
    reference: str


def check_request(user, rtype, params, output):
    if rtype not in REPORTS:
        raise NotFound("Unknown report type.")
    if output not in OUTPUTS:
        raise ValidationError({"output": "Use pdf, xlsx or json."})
    if not role_codes(user) & REPORTS[rtype].roles:
        raise PermissionDenied("You do not have access to this report.")
    unknown = sorted(set(params) - allowed_params(rtype) - {"output"})
    if unknown:
        raise ValidationError({"detail": f"Unknown parameter(s): {', '.join(unknown)}."})


def generate(user, rtype, params, output):
    """Build, authorise and render a report. Raises DRF exceptions for bad input or missing access."""
    params = {k: v for k, v in dict(params).items() if v not in (None, "")}
    check_request(user, rtype, params, output)
    report = REPORTS[rtype].build(user, params)
    reference = uuid.uuid4().hex[:12].upper()
    content_type, ext = OUTPUTS[output]
    filename = f"attendance-{rtype}-{timezone.localtime():%Y%m%d-%H%M}.{ext}"
    content = None
    if output == "pdf":
        content = render_pdf(report, user.full_name, reference)
    elif output == "xlsx":
        content = render_xlsx(report, user.full_name, reference)
    return Generated(report, content, content_type, filename, reference)

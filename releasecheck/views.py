from collections import defaultdict

from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import render

from .checks import run_all_checks, summarize


def staff_required(user):
    return user.is_authenticated and user.is_staff


@login_required
@user_passes_test(staff_required)
def release_readiness(request):
    checks = run_all_checks()
    grouped = defaultdict(list)
    for check in checks:
        grouped[check.category].append(check)

    return render(request, "releasecheck/index.html", {
        "checks": checks,
        "grouped_checks": dict(grouped),
        "summary": summarize(checks),
    })

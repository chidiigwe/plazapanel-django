from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect
from django.urls import reverse


@login_required
def dashboard(request):
    """Accounts dashboard route. Currently redirects users to the client portal dashboard."""
    return HttpResponseRedirect(reverse("clientportal:dashboard"))

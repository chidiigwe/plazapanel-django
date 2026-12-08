from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import redirect, render

from .branding import get_branding, save_branding, branding_config_path
from .forms import BrandingForm


def staff_required(user):
    return user.is_authenticated and user.is_staff


@login_required
@user_passes_test(staff_required)
def branding_settings(request):
    current = get_branding()

    if request.method == "POST":
        form = BrandingForm(request.POST)
        if form.is_valid():
            save_branding(form.cleaned_data)
            messages.success(request, "Branding settings updated.")
            return redirect("/dashboard/branding/")
    else:
        form = BrandingForm(initial=current)

    return render(request, "brandkit/settings.html", {
        "form": form,
        "branding": current,
        "config_path": branding_config_path(),
    })

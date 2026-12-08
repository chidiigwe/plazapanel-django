from .branding import get_branding


def brandkit(request):
    return {
        "PLAZAPANEL_BRANDING": get_branding(),
    }

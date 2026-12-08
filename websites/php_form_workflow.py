from websites.php_versions import (
    installed_php_versions,
    php_fpm_socket,
    php_version_choices,
    safe_php_version,
    validate_php_version_or_error,
)
from websites.php_vhost import extract_php_socket_from_vhost


def get_php_form_choices():
    """Return installed PHP versions for form dropdowns."""
    return php_version_choices(include_uninstalled=False)


def php_socket_status_for_website(website):
    """Return selected and detected socket information for display."""
    selected_version = safe_php_version(getattr(website, "php_version", None))
    selected_socket = php_fpm_socket(selected_version)
    ok, detail = validate_php_version_or_error(selected_version)

    detected_sockets = []
    try:
        detected_sockets = extract_php_socket_from_vhost(getattr(website, "domain", ""))
    except Exception:
        detected_sockets = []

    return {
        "selected_version": selected_version,
        "selected_socket": selected_socket,
        "selected_socket_exists": ok,
        "selected_socket_detail": detail,
        "detected_vhost_sockets": detected_sockets,
        "vhost_matches_selected": selected_socket in detected_sockets if detected_sockets else False,
        "installed_versions": installed_php_versions(),
    }


def request_wants_save_and_apply(request):
    """Return True when the submitted form asks to save and apply PHP version."""
    return request.method == "POST" and (
        request.POST.get("_save_apply_php") == "1"
        or request.POST.get("save_apply_php") == "1"
        or "save_apply_php" in request.POST
        or "_save_apply_php" in request.POST
    )

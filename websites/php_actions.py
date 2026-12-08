from websites.php_vhost import apply_php_version_to_vhost, PhpVhostError


def log_php_version_action(user, website, result, success=True, error_message=""):
    message = error_message or (result.get("message", "") if isinstance(result, dict) else "")
    socket = result.get("socket", "") if isinstance(result, dict) else ""
    changed = result.get("changed", []) if isinstance(result, dict) else []

    try:
        from tasklog.services import create_task
        create_task(
            title=f"Apply PHP version for {website.domain}",
            description=f"PHP version: {getattr(website, 'php_version', '')}; socket: {socket}; changed: {changed}; result: {message}",
            status="success" if success else "failed",
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        return True
    except Exception:
        pass

    try:
        from tasklog.models import ServerTask
        fields = {f.name for f in ServerTask._meta.get_fields()}
        kwargs = {}
        if "title" in fields:
            kwargs["title"] = f"Apply PHP version for {website.domain}"
        if "description" in fields:
            kwargs["description"] = f"PHP version: {getattr(website, 'php_version', '')}; socket: {socket}; changed: {changed}; result: {message}"
        if "status" in fields:
            kwargs["status"] = "success" if success else "failed"
        if "created_by" in fields and getattr(user, "is_authenticated", False):
            kwargs["created_by"] = user
        if kwargs:
            ServerTask.objects.create(**kwargs)
            return True
    except Exception:
        pass

    return False


def apply_php_version_for_website(website, user=None, dry_run=False):
    try:
        result = apply_php_version_to_vhost(website, dry_run=dry_run)
        if user is not None and not dry_run:
            log_php_version_action(user, website, result, success=True)
        return True, result
    except PhpVhostError as exc:
        result = {
            "domain": getattr(website, "domain", ""),
            "socket": "",
            "changed": [],
            "inspected": [],
            "nginx_reloaded": False,
            "message": str(exc),
        }
        if user is not None and not dry_run:
            log_php_version_action(user, website, result, success=False, error_message=str(exc))
        return False, result

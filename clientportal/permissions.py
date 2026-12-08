from .models import WebsiteAccess


def websites_for_user(user):
    from websites.models import Website

    if user.is_staff:
        return Website.objects.all().order_by("domain")

    return Website.objects.filter(
        client_accesses__user=user,
        client_accesses__is_active=True,
    ).distinct().order_by("domain")


def user_can_view_website(user, website) -> bool:
    if user.is_staff:
        return True
    return WebsiteAccess.objects.filter(user=user, website=website, is_active=True).exists()


def user_can_create_support_for(user, website) -> bool:
    if user.is_staff:
        return True
    if website is None:
        return True
    return WebsiteAccess.objects.filter(
        user=user,
        website=website,
        is_active=True,
        can_create_support_requests=True,
    ).exists()


def access_for(user, website):
    if user.is_staff:
        return None
    return WebsiteAccess.objects.filter(user=user, website=website, is_active=True).first()

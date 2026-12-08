from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from .models import SupportRequest, WebsiteAccess
from .permissions import websites_for_user
from websites.models import Website


class SupportRequestForm(forms.ModelForm):
    class Meta:
        model = SupportRequest
        fields = ["website", "request_type", "priority", "subject", "message"]
        widgets = {
            "message": forms.Textarea(attrs={"rows": 6}),
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

        qs = websites_for_user(user) if user is not None else Website.objects.none()
        if user is not None and not user.is_staff:
            qs = qs.filter(client_accesses__can_create_support_requests=True).distinct()

        self.fields["website"].queryset = qs
        self.fields["website"].required = False
        self.fields["website"].empty_label = "General account/support request"


class StaffSupportRequestUpdateForm(forms.ModelForm):
    class Meta:
        model = SupportRequest
        fields = ["status", "priority", "admin_response", "client_can_view"]
        widgets = {
            "admin_response": forms.Textarea(attrs={"rows": 6}),
        }


class WebsiteAccessForm(forms.ModelForm):
    class Meta:
        model = WebsiteAccess
        fields = [
            "user",
            "website",
            "role",
            "can_create_support_requests",
            "can_view_technical_summary",
            "is_active",
            "notes",
        ]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
        }


class ClientUserCreateForm(forms.Form):
    username = forms.CharField(max_length=150)
    email = forms.EmailField()
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput)

    website = forms.ModelChoiceField(
        queryset=Website.objects.none(),
        required=False,
        empty_label="Create client without assigning a website yet",
    )
    role = forms.ChoiceField(choices=WebsiteAccess.Role.choices, initial=WebsiteAccess.Role.OWNER)
    can_create_support_requests = forms.BooleanField(required=False, initial=True)
    can_view_technical_summary = forms.BooleanField(required=False, initial=False)
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["website"].queryset = Website.objects.all().order_by("domain")

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        User = get_user_model()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("A user with this username already exists.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        User = get_user_model()
        if email and User.objects.filter(email__iexact=email).exists():
            raise ValidationError("A user with this email already exists.")
        return email

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password1") != cleaned.get("password2"):
            raise ValidationError("The two passwords do not match.")
        return cleaned

    def save(self, *, created_by=None):
        User = get_user_model()
        user = User.objects.create_user(
            username=self.cleaned_data["username"],
            email=self.cleaned_data["email"],
            password=self.cleaned_data["password1"],
            first_name=self.cleaned_data.get("first_name", ""),
            last_name=self.cleaned_data.get("last_name", ""),
            is_staff=False,
            is_superuser=False,
            is_active=True,
        )

        website = self.cleaned_data.get("website")
        access = None
        if website:
            access = WebsiteAccess.objects.create(
                user=user,
                website=website,
                role=self.cleaned_data.get("role") or WebsiteAccess.Role.OWNER,
                can_create_support_requests=self.cleaned_data.get("can_create_support_requests", True),
                can_view_technical_summary=self.cleaned_data.get("can_view_technical_summary", False),
                notes=self.cleaned_data.get("notes", ""),
                granted_by=created_by,
            )

        return user, access

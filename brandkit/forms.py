from django import forms

from .branding import DEFAULT_BRANDING


class BrandingForm(forms.Form):
    product_name = forms.CharField(max_length=80, initial=DEFAULT_BRANDING["product_name"])
    product_version = forms.CharField(max_length=40, initial=DEFAULT_BRANDING["product_version"])
    product_stage = forms.CharField(max_length=80, initial=DEFAULT_BRANDING["product_stage"])
    product_tagline = forms.CharField(max_length=120, initial=DEFAULT_BRANDING["product_tagline"])
    company_name = forms.CharField(max_length=120, required=False, initial=DEFAULT_BRANDING["company_name"])
    support_email = forms.EmailField(required=False)
    support_url = forms.URLField(required=False)
    primary_domain = forms.CharField(max_length=180, required=False)
    footer_note = forms.CharField(
        max_length=220,
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        initial=DEFAULT_BRANDING["footer_note"],
    )

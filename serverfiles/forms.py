from django import forms


class PathForm(forms.Form):
    path = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "/home"}))


class EditFileForm(forms.Form):
    path = forms.CharField(widget=forms.HiddenInput)
    content = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "server-code-editor", "spellcheck": "false"}))


class CreateForm(forms.Form):
    current_path = forms.CharField(widget=forms.HiddenInput)
    name = forms.CharField(widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "new-file.txt or new-folder"}))
    kind = forms.ChoiceField(choices=(("file", "File"), ("folder", "Folder")), widget=forms.Select(attrs={"class": "form-input"}))


class UploadForm(forms.Form):
    current_path = forms.CharField(widget=forms.HiddenInput)
    file = forms.FileField(widget=forms.ClearableFileInput(attrs={"class": "form-input"}))
    destination_name = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "form-input", "placeholder": "Leave blank to keep uploaded filename"}))

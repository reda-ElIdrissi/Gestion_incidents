from django import forms
from django_recaptcha.fields import ReCaptchaField
from django_recaptcha.widgets import ReCaptchaV2Checkbox


class LoginCaptchaForm(forms.Form):
    username = forms.CharField(
        label="Identifiant",
        max_length=150,
        widget=forms.TextInput(attrs={
            'class':       'form-control',
            'placeholder': 'Votre identifiant',
            'autofocus':   True,
        })
    )
    password = forms.CharField(
        label="Mot de passe",
        widget=forms.PasswordInput(attrs={
            'class':       'form-control',
            'placeholder': 'Votre mot de passe',
        })
    )
    captcha = ReCaptchaField(
        widget=ReCaptchaV2Checkbox()
    )


class CodeOTPForm(forms.Form):
    code = forms.CharField(
        label="Code A2F",
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={
            'class':          'form-control text-center',
            'placeholder':    '000000',
            'maxlength':      '6',
            'inputmode':      'numeric',
            'pattern':        '[0-9]*',
            'autocomplete':   'one-time-code',
            'style':          'font-size:1.8rem;letter-spacing:.4em;font-weight:700;',
        })
    )

    def clean_code(self):
        code = self.cleaned_data.get('code', '').strip().replace(' ', '')
        if not code.isdigit():
            raise forms.ValidationError("Le code doit contenir uniquement des chiffres.")
        if len(code) != 6:
            raise forms.ValidationError("Le code doit contenir exactement 6 chiffres.")
        return code
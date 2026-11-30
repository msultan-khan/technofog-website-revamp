from django import forms
from django.apps import apps as django_apps
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.utils.text import capfirst

from . import throttle
from .models import CustomUser, RoleProfile, UserProfile
from .permissions import (
    active_super_admin_count,
    assignable_roles,
    grantable_permissions,
    is_super_admin,
)
from .roles import SUPER_ADMIN


class BootstrapFormMixin:
    """Adds Bootstrap 5 classes to widgets so templates can render fields generically."""

    def _apply_bootstrap(self):
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput,)):
                widget.attrs.setdefault("class", "form-check-input")
            elif isinstance(widget, forms.CheckboxSelectMultiple):
                widget.attrs.setdefault("class", "form-check-input")
            elif isinstance(widget, forms.Select):
                widget.attrs.setdefault("class", "form-select")
            else:
                widget.attrs.setdefault("class", "form-control")

    def full_clean(self):
        super().full_clean()
        for name in self.errors:
            if name in self.fields:
                widget = self.fields[name].widget
                classes = widget.attrs.get("class", "")
                if "is-invalid" not in classes:
                    widget.attrs["class"] = f"{classes} is-invalid".strip()


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    username = forms.EmailField(label="Email address", widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}))

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "The email address or password is incorrect. Passwords are case-sensitive.",
        "locked": "Too many failed sign-in attempts. Try again in %(minutes)s minutes or reset your password.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap()

    def _ip(self):
        return self.request.META.get("REMOTE_ADDR", "") if self.request else ""

    def clean(self):
        from django.conf import settings

        email = (self.data.get("username") or "").strip().lower()
        if throttle.is_locked(email, self._ip()):
            raise ValidationError(
                self.error_messages["locked"],
                code="locked",
                params={"minutes": max(1, settings.LOGIN_LOCKOUT_SECONDS // 60)},
            )
        try:
            cleaned = super().clean()
        except ValidationError:
            throttle.register_failure(email, self._ip())
            raise
        throttle.reset(email, self._ip())
        return cleaned


class StyledPasswordResetForm(BootstrapFormMixin, PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap()


class StyledSetPasswordForm(BootstrapFormMixin, SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap()


class StyledPasswordChangeForm(BootstrapFormMixin, PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap()


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=False)

    class Meta:
        model = UserProfile
        fields = ["job_title", "phone", "bio"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["first_name"].initial = user.first_name
        self.fields["last_name"].initial = user.last_name
        self.order_fields(["first_name", "last_name", "job_title", "phone", "bio"])
        self._apply_bootstrap()

    def save(self, commit=True):
        profile = super().save(commit=commit)
        self.user.first_name = self.cleaned_data["first_name"]
        self.user.last_name = self.cleaned_data["last_name"]
        if commit:
            self.user.save(update_fields=["first_name", "last_name"])
        return profile


class UserForm(BootstrapFormMixin, forms.ModelForm):
    """Create or edit a user. Enforces role-escalation and last-super-admin rules."""

    roles = forms.ModelMultipleChoiceField(
        queryset=Group.objects.none(), required=False, widget=forms.CheckboxSelectMultiple
    )
    job_title = forms.CharField(max_length=150, required=False)
    phone = forms.CharField(max_length=40, required=False)
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}), required=False)
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}), required=False)

    class Meta:
        model = CustomUser
        fields = ["email", "first_name", "last_name", "is_active"]

    def __init__(self, *args, actor, **kwargs):
        self.actor = actor
        super().__init__(*args, **kwargs)
        self.is_create = self.instance.pk is None
        self.assignable = assignable_roles(actor)
        self.fields["roles"].queryset = self.assignable
        self.fields["first_name"].required = True
        if self.is_create:
            self.fields["password1"].required = True
            self.fields["password2"].required = True
            self.fields["is_active"].initial = True
        else:
            del self.fields["password1"]
            del self.fields["password2"]
            self.fields["roles"].initial = self.instance.groups.filter(pk__in=self.assignable.values("pk"))
            profile = getattr(self.instance, "profile", None)
            if profile:
                self.fields["job_title"].initial = profile.job_title
                self.fields["phone"].initial = profile.phone
        if not self.is_create and self.instance.pk == actor.pk:
            # Nobody edits their own roles or deactivates themselves.
            self.fields["roles"].disabled = True
            self.fields["is_active"].disabled = True
        self.fields["is_active"].help_text = "Inactive users cannot sign in."
        self._apply_bootstrap()

    def clean_email(self):
        email = CustomUser.objects.normalize_email(self.cleaned_data["email"]).lower()
        qs = CustomUser.objects.filter(email__iexact=email)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("A user with this email address already exists.")
        return email

    def _final_roles(self):
        selected = set(self.cleaned_data.get("roles") or [])
        if self.is_create:
            return selected
        # Keep roles the actor is not allowed to touch.
        untouchable = set(self.instance.groups.exclude(pk__in=self.assignable.values("pk")))
        return selected | untouchable

    def clean(self):
        cleaned = super().clean()
        if self.is_create:
            p1, p2 = cleaned.get("password1"), cleaned.get("password2")
            if p1 and p2 and p1 != p2:
                self.add_error("password2", "The two passwords do not match.")
            elif p1:
                probe = CustomUser(email=cleaned.get("email", ""), first_name=cleaned.get("first_name", ""))
                try:
                    password_validation.validate_password(p1, probe)
                except ValidationError as exc:
                    self.add_error("password1", exc)
        elif self.instance.is_super_administrator and "roles" in self.fields and not self.fields["roles"].disabled:
            keeps_role = any(getattr(getattr(g, "role_profile", None), "key", None) == SUPER_ADMIN for g in self._final_roles())
            stays_active = cleaned.get("is_active", self.instance.is_active)
            if (not keeps_role or not stays_active) and active_super_admin_count(exclude_pk=self.instance.pk) == 0:
                raise ValidationError("This is the last active Super Administrator. Assign another one first.")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.is_create:
            user.set_password(self.cleaned_data["password1"])
        user.save()
        if not self.fields["roles"].disabled:
            user.groups.set(self._final_roles())
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.job_title = self.cleaned_data.get("job_title", "")
        profile.phone = self.cleaned_data.get("phone", "")
        profile.save()
        return user


class AdminSetPasswordForm(StyledSetPasswordForm):
    pass


class PermissionGroupedWidget(forms.CheckboxSelectMultiple):
    template_name = "dashboard/widgets/grouped_permissions.html"

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        selected = {str(v) for v in (value or [])}
        groups = {}
        for perm in self.choices.queryset.order_by("content_type__app_label", "content_type__model", "codename"):
            app = perm.content_type.app_label
            try:
                label = django_apps.get_app_config(app).verbose_name
            except LookupError:
                label = capfirst(app.replace("_", " "))
            groups.setdefault(app, {"label": label, "perms": []})
            groups[app]["perms"].append({"value": str(perm.pk), "label": perm.name, "codename": perm.codename, "checked": str(perm.pk) in selected})
        context["permission_groups"] = list(groups.values())
        context["field_name"] = name
        context["disabled"] = self.attrs.get("disabled", False)
        return context


class RoleForm(BootstrapFormMixin, forms.ModelForm):
    description = forms.CharField(max_length=255, required=False)

    class Meta:
        model = Group
        fields = ["name", "permissions"]

    def __init__(self, *args, actor, **kwargs):
        self.actor = actor
        super().__init__(*args, **kwargs)
        self.profile = getattr(self.instance, "role_profile", None) if self.instance.pk else None
        grantable = grantable_permissions(actor)
        self.fields["permissions"].queryset = grantable
        self.fields["permissions"].required = False
        self.fields["permissions"].widget = PermissionGroupedWidget()
        self.fields["permissions"].widget.choices = self.fields["permissions"].choices
        if self.profile:
            self.fields["description"].initial = self.profile.description
        if self.profile and self.profile.is_system:
            self.fields["name"].disabled = True
            self.fields["name"].help_text = "System role names are fixed."
        if self.profile and self.profile.key == SUPER_ADMIN:
            self.fields["permissions"].disabled = True
            self.fields["permissions"].widget.attrs["disabled"] = True
            self.fields["permissions"].help_text = "The Super Administrator role always has every permission."
        self._apply_bootstrap()

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        qs = Group.objects.filter(name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("A role with this name already exists.")
        return name

    def clean_permissions(self):
        perms = self.cleaned_data.get("permissions")
        if self.fields["permissions"].disabled:
            return self.instance.permissions.all()
        if not is_super_admin(self.actor):
            allowed = set(self.fields["permissions"].queryset.values_list("pk", flat=True))
            if any(p.pk not in allowed for p in perms):
                raise ValidationError("You cannot grant permissions you do not have.")
        return perms

    def save(self, commit=True):
        group = super().save(commit=False)
        group.save()
        if not self.fields["permissions"].disabled:
            # Preserve permissions outside the actor's grantable scope (hidden or not held).
            outside = set(group.permissions.exclude(pk__in=self.fields["permissions"].queryset.values("pk")))
            group.permissions.set(set(self.cleaned_data["permissions"]) | outside)
        profile = self.profile or RoleProfile(group=group, is_system=False)
        profile.description = self.cleaned_data.get("description", "")
        profile.save()
        return group

"""Authentication views (public) and user/role management views (dashboard)."""
import logging
from urllib.parse import urlparse

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import CreateView, DetailView, FormView, ListView, UpdateView

from apps.dashboard.mixins import DashboardAccessMixin, DashboardPermissionMixin

from . import forms
from .models import CustomUser, UserProfile
from .permissions import active_super_admin_count, can_manage_user, is_super_admin
from .roles import DEFAULT_ROLES, reset_role_to_defaults

audit = logging.getLogger("security")


# ---------------------------------------------------------------- authentication

class LoginView(auth_views.LoginView):
    template_name = "registration/login.html"
    authentication_form = forms.LoginForm
    redirect_authenticated_user = True


class LogoutView(auth_views.LogoutView):
    """POST only (Django 5 default). Templates submit a small form."""


class PasswordResetView(auth_views.PasswordResetView):
    template_name = "registration/password_reset_form.html"
    email_template_name = "registration/password_reset_email.txt"
    subject_template_name = "registration/password_reset_subject.txt"
    form_class = forms.StyledPasswordResetForm
    success_url = reverse_lazy("accounts:password_reset_done")
    extra_email_context = {"SITE_NAME": settings.SITE_NAME}

    def form_valid(self, form):
        # Build reset links from SITE_URL, never from the incoming Host header.
        site = urlparse(settings.SITE_URL)
        form.save(
            domain_override=site.netloc or None,
            use_https=site.scheme == "https",
            token_generator=self.token_generator,
            from_email=self.from_email,
            email_template_name=self.email_template_name,
            subject_template_name=self.subject_template_name,
            request=self.request,
            html_email_template_name=self.html_email_template_name,
            extra_email_context=self.extra_email_context,
        )
        return HttpResponseRedirect(self.get_success_url())


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = "registration/password_reset_done.html"


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "registration/password_reset_confirm.html"
    form_class = forms.StyledSetPasswordForm
    success_url = reverse_lazy("accounts:password_reset_complete")


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = "registration/password_reset_complete.html"


# ---------------------------------------------------------------- own account

class ProfileView(DashboardAccessMixin, FormView):
    template_name = "dashboard/accounts/profile.html"
    form_class = forms.ProfileForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        profile, _ = UserProfile.objects.get_or_create(user=self.request.user)
        kwargs.update(instance=profile, user=self.request.user)
        return kwargs

    def form_valid(self, form):
        form.save()
        messages.success(self.request, "Your profile has been updated.")
        return redirect("manage:profile")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["breadcrumbs"] = [("Dashboard", reverse("dashboard:home")), ("My profile", None)]
        return ctx


@method_decorator(sensitive_post_parameters(), name="dispatch")
class PasswordChangeView(DashboardAccessMixin, FormView):
    template_name = "dashboard/accounts/password_change.html"
    form_class = forms.StyledPasswordChangeForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        user = form.save()
        update_session_auth_hash(self.request, user)
        audit.info("password changed user_id=%s", user.pk)
        messages.success(self.request, "Your password has been changed.")
        return redirect("manage:profile")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["breadcrumbs"] = [("Dashboard", reverse("dashboard:home")), ("My profile", reverse("manage:profile")), ("Change password", None)]
        return ctx


# ---------------------------------------------------------------- user management

class UserManagementMixin(DashboardPermissionMixin):
    required_permissions = ("core.manage_users",)


class UserListView(UserManagementMixin, ListView):
    template_name = "dashboard/accounts/user_list.html"
    context_object_name = "users"
    paginate_by = 20
    SORTS = {
        "name": ("first_name", "last_name"), "-name": ("-first_name", "-last_name"),
        "email": ("email",), "-email": ("-email",),
        "joined": ("date_joined",), "-joined": ("-date_joined",),
        "login": ("last_login",), "-login": ("-last_login",),
    }

    def get_queryset(self):
        qs = CustomUser.objects.prefetch_related("groups")
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
        role = self.request.GET.get("role", "")
        if role.isdigit():
            qs = qs.filter(groups__pk=int(role))
        status = self.request.GET.get("status", "")
        if status == "active":
            qs = qs.filter(is_active=True)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        sort = self.request.GET.get("sort", "name")
        return qs.order_by(*self.SORTS.get(sort, self.SORTS["name"])).distinct()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["roles"] = Group.objects.order_by("name")
        ctx["filters"] = {k: self.request.GET.get(k, "") for k in ("q", "role", "status", "sort")}
        params = self.request.GET.copy()
        params.pop("page", None)
        ctx["querystring"] = params.urlencode()
        params.pop("sort", None)
        ctx["sort_base"] = params.urlencode()
        ctx["breadcrumbs"] = [("Dashboard", reverse("dashboard:home")), ("Users", None)]
        return ctx


class UserCreateView(UserManagementMixin, CreateView):
    template_name = "dashboard/accounts/user_form.html"
    form_class = forms.UserForm
    model = CustomUser

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["actor"] = self.request.user
        return kwargs

    def form_valid(self, form):
        user = form.save()
        audit.info("user created target_id=%s by=%s", user.pk, self.request.user.pk)
        messages.success(self.request, f"User {user.email} has been created.")
        return HttpResponseRedirect(reverse("manage:user_detail", args=[user.pk]))

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["breadcrumbs"] = [("Dashboard", reverse("dashboard:home")), ("Users", reverse("manage:user_list")), ("New user", None)]
        return ctx


class ManagedUserMixin(UserManagementMixin):
    """Loads the target user and blocks non-super-admins from touching super admin accounts."""

    def get_target(self):
        target = get_object_or_404(CustomUser, pk=self.kwargs["pk"])
        if not can_manage_user(self.request.user, target):
            raise PermissionDenied("Only a Super Administrator can change this account.")
        return target


class UserDetailView(UserManagementMixin, DetailView):
    template_name = "dashboard/accounts/user_detail.html"
    model = CustomUser
    context_object_name = "target"

    def get_queryset(self):
        return CustomUser.objects.select_related("profile").prefetch_related("groups")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        target = self.object
        ctx["can_manage"] = can_manage_user(self.request.user, target)
        ctx["is_self"] = target.pk == self.request.user.pk
        ctx["permission_count"] = len(target.get_all_permissions())
        ctx["breadcrumbs"] = [("Dashboard", reverse("dashboard:home")), ("Users", reverse("manage:user_list")), (str(target), None)]
        return ctx


class UserUpdateView(ManagedUserMixin, UpdateView):
    template_name = "dashboard/accounts/user_form.html"
    form_class = forms.UserForm
    context_object_name = "target"

    def get_object(self, queryset=None):
        return self.get_target()

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["actor"] = self.request.user
        return kwargs

    def form_valid(self, form):
        user = form.save()
        audit.info("user updated target_id=%s by=%s", user.pk, self.request.user.pk)
        messages.success(self.request, f"Changes to {user.email} have been saved.")
        return HttpResponseRedirect(reverse("manage:user_detail", args=[user.pk]))

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["breadcrumbs"] = [
            ("Dashboard", reverse("dashboard:home")), ("Users", reverse("manage:user_list")),
            (str(self.object), reverse("manage:user_detail", args=[self.object.pk])), ("Edit", None),
        ]
        return ctx


class UserToggleActiveView(ManagedUserMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        target = self.get_target()
        if target.pk == request.user.pk:
            messages.error(request, "You cannot deactivate your own account.")
        elif target.is_active and target.is_super_administrator and active_super_admin_count(exclude_pk=target.pk) == 0:
            messages.error(request, "This is the last active Super Administrator and cannot be deactivated.")
        else:
            target.is_active = not target.is_active
            target.save(update_fields=["is_active"])
            state = "activated" if target.is_active else "deactivated"
            audit.info("user %s target_id=%s by=%s", state, target.pk, request.user.pk)
            messages.success(request, f"{target.email} has been {state}.")
        return redirect("manage:user_detail", pk=target.pk)


@method_decorator(sensitive_post_parameters(), name="dispatch")
class UserSetPasswordView(ManagedUserMixin, FormView):
    template_name = "dashboard/accounts/user_set_password.html"
    form_class = forms.AdminSetPasswordForm

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and str(kwargs.get("pk")) == str(request.user.pk):
            return redirect("manage:password_change")
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        self.target = self.get_target()
        kwargs["user"] = self.target
        return kwargs

    def form_valid(self, form):
        form.save()
        audit.info("password set by admin target_id=%s by=%s", self.target.pk, self.request.user.pk)
        messages.success(self.request, f"A new password has been set for {self.target.email}.")
        return redirect("manage:user_detail", pk=self.target.pk)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["target"] = self.target
        ctx["breadcrumbs"] = [
            ("Dashboard", reverse("dashboard:home")), ("Users", reverse("manage:user_list")),
            (str(self.target), reverse("manage:user_detail", args=[self.target.pk])), ("Set password", None),
        ]
        return ctx


# ---------------------------------------------------------------- roles and permissions

class RoleManagementMixin(DashboardPermissionMixin):
    required_permissions = ("core.manage_roles",)


class RoleListView(RoleManagementMixin, ListView):
    template_name = "dashboard/accounts/role_list.html"
    context_object_name = "roles"

    def get_queryset(self):
        return (
            Group.objects.select_related("role_profile")
            .annotate(member_count=Count("user", distinct=True), permission_count=Count("permissions", distinct=True))
            .order_by("role_profile__position", "name")
        )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["breadcrumbs"] = [("Dashboard", reverse("dashboard:home")), ("Roles & Permissions", None)]
        return ctx


class RoleCreateView(RoleManagementMixin, CreateView):
    template_name = "dashboard/accounts/role_form.html"
    form_class = forms.RoleForm
    model = Group

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["actor"] = self.request.user
        return kwargs

    def form_valid(self, form):
        group = form.save()
        audit.info("role created role_id=%s by=%s", group.pk, self.request.user.pk)
        messages.success(self.request, f"Role {group.name} has been created.")
        return redirect("manage:role_list")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["breadcrumbs"] = [("Dashboard", reverse("dashboard:home")), ("Roles & Permissions", reverse("manage:role_list")), ("New role", None)]
        return ctx


class RoleUpdateView(RoleManagementMixin, UpdateView):
    template_name = "dashboard/accounts/role_form.html"
    form_class = forms.RoleForm
    model = Group
    context_object_name = "role"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["actor"] = self.request.user
        return kwargs

    def form_valid(self, form):
        group = form.save()
        audit.info("role updated role_id=%s by=%s", group.pk, self.request.user.pk)
        messages.success(self.request, f"Role {group.name} has been saved.")
        return redirect("manage:role_list")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        profile = getattr(self.object, "role_profile", None)
        ctx["profile"] = profile
        ctx["can_reset"] = bool(profile and profile.key in DEFAULT_ROLES)
        ctx["members"] = self.object.user_set.order_by("first_name", "email")[:50]
        ctx["breadcrumbs"] = [("Dashboard", reverse("dashboard:home")), ("Roles & Permissions", reverse("manage:role_list")), (self.object.name, None)]
        return ctx


class RoleDeleteView(RoleManagementMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        group = get_object_or_404(Group.objects.select_related("role_profile"), pk=pk)
        profile = getattr(group, "role_profile", None)
        if profile and profile.is_system:
            messages.error(request, "System roles cannot be deleted.")
            return redirect("manage:role_list")
        if not is_super_admin(request.user) and group.user_set.filter(groups__role_profile__key="super-administrator").exists():
            raise PermissionDenied
        name = group.name
        group.delete()
        audit.info("role deleted name=%s by=%s", name, request.user.pk)
        messages.success(request, f"Role {name} has been deleted.")
        return redirect("manage:role_list")


class RoleResetView(DashboardPermissionMixin, View):
    """Restoring defaults can grant permissions, so only a Super Administrator may do it."""

    http_method_names = ["post"]
    required_permissions = ("core.manage_roles",)

    def post(self, request, pk):
        if not is_super_admin(request.user):
            raise PermissionDenied
        group = get_object_or_404(Group.objects.select_related("role_profile"), pk=pk)
        profile = getattr(group, "role_profile", None)
        if not profile or profile.key not in DEFAULT_ROLES:
            messages.error(request, "Only system roles have defaults to restore.")
        else:
            reset_role_to_defaults(profile)
            audit.info("role reset role_id=%s by=%s", group.pk, request.user.pk)
            messages.success(request, f"{group.name} has been restored to its default permissions.")
        return redirect("manage:role_edit", pk=group.pk)

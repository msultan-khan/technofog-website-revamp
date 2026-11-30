from django.contrib.auth.models import Group, Permission

from apps.accounts.models import CustomUser, RoleProfile

PASSWORD = "Corr3ct-Horse-Battery!"


def role(key):
    return RoleProfile.objects.get(key=key).group


def make_user(email, *roles, password=PASSWORD, **extra):
    user = CustomUser.objects.create_user(email=email, password=password, first_name=extra.pop("first_name", "Test"), **extra)
    for r in roles:
        user.groups.add(role(r) if isinstance(r, str) else r)
    return user


def make_role(name, *perm_strings):
    group = Group.objects.create(name=name)
    RoleProfile.objects.create(group=group)
    for item in perm_strings:
        app, codename = item.split(".")
        group.permissions.add(Permission.objects.get(content_type__app_label=app, codename=codename))
    return group

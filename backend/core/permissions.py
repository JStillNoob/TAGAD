from rest_framework.permissions import BasePermission


class CanManageUsers(BasePermission):
    message = 'You do not have permission to manage users.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user.is_authenticated
            and user.role in (user.Role.SYSTEM_ADMIN, user.Role.ORG_ADMIN)
        )


class CanAccessClassManagement(BasePermission):
    message = 'You do not have permission to modify classes.'

    def has_permission(self, request, view):
        user = request.user
        if not user.is_authenticated:
            return False
        if request.method in ('GET', 'HEAD', 'OPTIONS'):
            return user.role in (user.Role.ORG_ADMIN, user.Role.TEACHER)
        return user.role == user.Role.ORG_ADMIN


class CanAccessInfrastructure(BasePermission):
    message = 'You do not have permission to modify classroom infrastructure.'

    def has_permission(self, request, view):
        user = request.user
        if not user.is_authenticated or not user.organization_id:
            return False
        if request.method in ('GET', 'HEAD', 'OPTIONS'):
            return user.role in (user.Role.ORG_ADMIN, user.Role.IT_ADMIN, user.Role.TEACHER)
        return user.role in (user.Role.ORG_ADMIN, user.Role.IT_ADMIN)


class CanManageInfrastructure(BasePermission):
    message = 'You do not have permission to manage classroom infrastructure.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user.is_authenticated
            and user.organization_id
            and user.role in (user.Role.ORG_ADMIN, user.Role.IT_ADMIN)
        )


class CanAccessConfigurationLookup(BasePermission):
    message = 'You do not have permission to access configuration lookups.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user.is_authenticated
            and (
                user.role == user.Role.SYSTEM_ADMIN
                or (user.organization_id and user.role in (user.Role.ORG_ADMIN, user.Role.IT_ADMIN))
            )
        )


class IsOrganizationMember(BasePermission):
    message = 'This area is only available to organization members.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user.is_authenticated
            and user.role in (user.Role.ORG_ADMIN, user.Role.IT_ADMIN, user.Role.TEACHER)
            and user.organization_id
        )


class IsOrganizationUser(BasePermission):
    message = 'This area is only available to organization users.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user.is_authenticated
            and user.role in (user.Role.ORG_ADMIN, user.Role.TEACHER)
            and user.organization_id
        )


class IsOrganizationAdmin(IsOrganizationUser):
    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role == request.user.Role.ORG_ADMIN

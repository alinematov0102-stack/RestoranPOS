import json
import os
import re
from datetime import datetime
from pathlib import Path

from django.conf import settings as dj_settings
from django.core.cache import cache
from django.db import connection
from django.http import FileResponse
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from PIL import Image
from rest_framework.parsers import MultiPartParser, FormParser

from ..backup import PREFIX, SUFFIXES, dump_backup, new_backup_path
from ..models import AuditLog, Notification, RestaurantSettings, RestaurantTheme, Role
from ..permissions import IsAdmin, IsPlatformOwner, ModulePermission
from ..serializers import AuditLogSerializer, NotificationSerializer, SettingsSerializer
from ..serializers_tenancy import RestaurantThemeSerializer
from ..theming import template_payload
from ..utils import audit

BACKUP_PATTERN = re.compile(r"^backup-\d{8}-\d{6}\.json(\.enc)?$")


class HealthView(APIView):
    """Unauthenticated readiness probe: database and cache only, no secrets."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "public"

    def get(self, request):
        checks = {"database": "ok", "cache": "ok"}
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            checks["database"] = "error"
        try:
            cache.set("restoran3d:health", "1", 10)
            if cache.get("restoran3d:health") != "1":
                checks["cache"] = "error"
        except Exception:
            checks["cache"] = "error"
        healthy = all(value == "ok" for value in checks.values())
        return Response(
            {"status": "ok" if healthy else "error", **checks},
            status=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class SettingsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(SettingsSerializer(RestaurantSettings.load(), context={"request": request}).data)

    def patch(self, request):
        if request.user.role != Role.ADMIN and not request.user.is_superuser:
            return Response({"detail": "Only administrators can change settings."}, status=403)
        instance = RestaurantSettings.load()
        serializer = SettingsSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        audit(request.user, "settings.updated", "RestaurantSettings", 1, request.data, request)
        return Response(SettingsSerializer(instance, context={"request": request}).data)


class ThemeView(APIView):
    """Read the current tenant's brand palette; only admins may change it."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        payload = RestaurantTheme.load().as_payload
        payload["templates"] = template_payload()
        return Response(payload)

    def patch(self, request):
        if request.user.role != Role.ADMIN and not request.user.is_superuser:
            return Response({"detail": "Only administrators can change the theme."}, status=403)
        instance = RestaurantTheme.load()
        if instance.restaurant_id is None:
            return Response({"detail": "This account has no restaurant to theme."}, status=400)
        serializer = RestaurantThemeSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        theme = serializer.save()
        audit(request.user, "theme.updated", "RestaurantTheme", theme.pk, {"template": theme.template, "mode": theme.mode}, request)
        return Response(theme.as_payload)


class RestaurantLogoView(APIView):
    permission_classes = [IsAdmin]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        uploaded = request.FILES.get("logo")
        if not uploaded:
            return Response({"detail": "Logo file is required."}, status=400)
        if uploaded.size > 5 * 1024 * 1024:
            return Response({"detail": "Logo must be 5 MB or smaller."}, status=400)
        content_type = getattr(uploaded, "content_type", "")
        if content_type not in ("image/png", "image/jpeg", "image/webp"):
            return Response({"detail": "Upload PNG, JPG, WEBP, or SVG logo."}, status=400)
        try:
            image = Image.open(uploaded)
            image.verify()
        except Exception:
            return Response({"detail": "The uploaded file is not a valid image."}, status=400)
        uploaded.seek(0)
        instance = RestaurantSettings.load()
        if instance.logo:
            instance.logo.delete(save=False)
        instance.logo = uploaded
        instance.save(update_fields=["logo", "updated_at"])
        audit(request.user, "settings.logo.updated", "RestaurantSettings", 1, {"filename": uploaded.name}, request)
        return Response(SettingsSerializer(instance, context={"request": request}).data)



class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    module = "audit"
    permission_classes = [IsAuthenticated, ModulePermission]
    serializer_class = AuditLogSerializer
    search_fields = ["action", "entity", "actor__username"]
    ordering = ["-created_at"]

    def get_queryset(self):
        qs = AuditLog.objects.select_related("actor")
        if self.request.query_params.get("action"):
            qs = qs.filter(action=self.request.query_params["action"])
        if self.request.query_params.get("actor"):
            qs = qs.filter(actor_id=self.request.query_params["actor"])
        return qs


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer
    pagination_class = None

    def get_queryset(self):
        from django.db.models import Q

        qs = Notification.objects.filter(Q(user=self.request.user) | Q(user__isnull=True))
        if self.request.query_params.get("unread") == "1":
            qs = qs.filter(is_read=False)
        return qs.order_by("-created_at")[:50]

    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        from django.db.models import Q

        Notification.objects.filter(Q(user=request.user) | Q(user__isnull=True), is_read=False).update(is_read=True)
        return Response({"detail": "ok"})

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        notification = self.get_queryset().get(pk=pk)
        notification.is_read = True
        notification.save(update_fields=["is_read"])
        return Response(NotificationSerializer(notification).data)


def backup_dir():
    path = Path(dj_settings.BACKUP_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


class BackupListCreateView(APIView):
    # A backup dumps every restaurant's rows, so only the platform owner may
    # list, create or download one. A restaurant admin used to reach this.
    permission_classes = [IsPlatformOwner]
    module = "backup"

    def get(self, request):
        files = []
        paths = (
            item
            for item in backup_dir().iterdir()
            if item.name.startswith(PREFIX) and item.name.endswith(SUFFIXES)
        )
        for path in sorted(paths, key=lambda item: item.name, reverse=True):
            stat = path.stat()
            files.append(
                {
                    "name": path.name,
                    "size": stat.st_size,
                    "created_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.get_current_timezone()).isoformat(),
                }
            )
        return Response({"results": files[:100], "count": len(files)})

    def post(self, request):
        path = new_backup_path(backup_dir())
        try:
            dump_backup(path)
        except Exception as exc:
            return Response({"detail": f"Backup failed: {exc}"}, status=500)
        audit(request.user, "backup.created", "Backup", 0, {"name": path.name}, request)
        return Response(
            {"name": path.name, "size": path.stat().st_size, "created_at": timezone.now().isoformat()},
            status=status.HTTP_201_CREATED,
        )


class BackupDownloadView(APIView):
    permission_classes = [IsPlatformOwner]
    module = "backup"

    def get(self, request, name):
        if not BACKUP_PATTERN.match(name):
            return Response({"detail": "Invalid backup name."}, status=400)
        path = backup_dir() / name
        if not path.is_file():
            return Response({"detail": "Backup not found."}, status=404)
        audit(request.user, "backup.downloaded", "Backup", 0, {"name": name}, request)
        content_type = "application/octet-stream" if name.endswith(".enc") else "application/json"
        return FileResponse(open(path, "rb"), as_attachment=True, filename=name, content_type=content_type)

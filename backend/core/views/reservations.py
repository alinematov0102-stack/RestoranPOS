from django.utils.dateparse import parse_date
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from ..models import Reservation, Role
from ..permissions import ModulePermission
from ..serializers import ReservationSerializer
from ..utils import audit


class ReservationViewSet(viewsets.ModelViewSet):
    module = "reservations"
    permission_classes = [IsAuthenticated, ModulePermission]
    serializer_class = ReservationSerializer
    search_fields = ["name", "phone", "note"]
    ordering_fields = ["date", "time", "created_at", "status"]
    ordering = ["date", "time", "id"]

    def get_queryset(self):
        qs = Reservation.objects.select_related("table")
        params = self.request.query_params
        if params.get("status"):
            statuses = [value for value in params["status"].split(",") if value]
            qs = qs.filter(status__in=statuses)
        if params.get("date"):
            date = parse_date(params["date"])
            if date:
                qs = qs.filter(date=date)
        date_from = parse_date(params.get("date_from") or "")
        date_to = parse_date(params.get("date_to") or "")
        if date_from:
            qs = qs.filter(date__gte=date_from)
        if date_to:
            qs = qs.filter(date__lte=date_to)
        if params.get("today") == "1":
            from django.utils import timezone

            qs = qs.filter(date=timezone.localdate())
        return qs

    def perform_create(self, serializer):
        reservation = serializer.save()
        audit(
            self.request.user,
            "reservation.created",
            "Reservation",
            reservation.id,
            {"name": reservation.name, "date": str(reservation.date)},
            self.request,
        )

    def perform_update(self, serializer):
        reservation = serializer.save()
        audit(
            self.request.user,
            "reservation.updated",
            "Reservation",
            reservation.id,
            {"status": reservation.status, "table": reservation.table_id},
            self.request,
        )

    def perform_destroy(self, instance):
        if self.request.user.role not in (Role.ADMIN, Role.MANAGER):
            raise PermissionDenied("Only managers and admins can delete reservations.")
        audit(self.request.user, "reservation.deleted", "Reservation", instance.id, {}, self.request)
        instance.delete()
"""HR: attendance, shift planning and payroll for one restaurant."""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Attendance, Role, SalaryType, Shift, Transaction, User
from ..permissions import ModulePermission
from ..serializers_tenancy import AttendanceSerializer, ShiftSerializer
from ..utils import audit

ZERO = Decimal("0")


def period_range(request, default_days=30):
    today = timezone.localdate()
    date_from = parse_date(request.query_params.get("date_from") or "") or (today - timedelta(days=default_days - 1))
    date_to = parse_date(request.query_params.get("date_to") or "") or today
    return date_from, date_to


class AttendanceViewSet(viewsets.ModelViewSet):
    module = "hr"
    permission_classes = [IsAuthenticated, ModulePermission]
    serializer_class = AttendanceSerializer
    pagination_class = None
    ordering = ["-date", "user__full_name"]

    def get_queryset(self):
        qs = Attendance.objects.select_related("user")
        params = self.request.query_params
        if params.get("user"):
            qs = qs.filter(user_id=params["user"])
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        date_from, date_to = period_range(self.request, default_days=31)
        qs = qs.filter(date__gte=date_from, date__lte=date_to)
        return qs

    def perform_create(self, serializer):
        if self.request.user.role not in (Role.ADMIN, Role.MANAGER) and not self.request.user.is_superuser:
            raise PermissionDenied("Only managers and admins can record attendance.")
        row = serializer.save(created_by=self.request.user)
        audit(self.request.user, "hr.attendance", "Attendance", row.id, {"user": row.user_id, "date": str(row.date)}, self.request)

    @action(detail=False, methods=["post"], url_path="bulk")
    def bulk(self, request):
        """Mark a whole day at once: [{user, status, check_in, check_out}]."""
        if request.user.role not in (Role.ADMIN, Role.MANAGER) and not request.user.is_superuser:
            raise PermissionDenied("Only managers and admins can record attendance.")
        day = parse_date(str(request.data.get("date") or "")) or timezone.localdate()
        rows = request.data.get("rows") or []
        if not isinstance(rows, list):
            raise ValidationError({"rows": "Expected a list of rows."})
        saved = 0
        for row in rows:
            user_id = row.get("user")
            if not user_id:
                continue
            # The manager is tenant-scoped, so a staff member from another
            # restaurant is not found and the row is rejected instead of
            # being written into the current restaurant.
            if not User.objects.filter(pk=user_id).exists():
                raise ValidationError(
                    {"rows": f"Xodim {user_id} bu restoranga tegishli emas."}
                )
            Attendance.objects.update_or_create(
                user_id=user_id,
                date=day,
                defaults={
                    "status": row.get("status") or Attendance.Status.PRESENT,
                    "check_in": row.get("check_in") or None,
                    "check_out": row.get("check_out") or None,
                    "note": (row.get("note") or "")[:255],
                    "created_by": request.user,
                },
            )
            saved += 1
        audit(request.user, "hr.attendance_bulk", "Attendance", 0, {"date": str(day), "rows": saved}, request)
        return Response({"date": day, "saved": saved})


class ShiftViewSet(viewsets.ModelViewSet):
    module = "hr"
    permission_classes = [IsAuthenticated, ModulePermission]
    serializer_class = ShiftSerializer
    pagination_class = None
    ordering = ["date", "start_time"]

    def get_queryset(self):
        qs = Shift.objects.select_related("user")
        params = self.request.query_params
        if params.get("user"):
            qs = qs.filter(user_id=params["user"])
        date_from, date_to = period_range(self.request, default_days=14)
        return qs.filter(date__gte=date_from, date__lte=date_to)

    def perform_create(self, serializer):
        if self.request.user.role not in (Role.ADMIN, Role.MANAGER) and not self.request.user.is_superuser:
            raise PermissionDenied("Only managers and admins can plan shifts.")
        row = serializer.save(created_by=self.request.user)
        audit(self.request.user, "hr.shift", "Shift", row.id, {"user": row.user_id, "date": str(row.date)}, self.request)


class PayrollView(APIView):
    """Payroll for a period: salary rate + attendance hours + paid amounts."""

    module = "hr"
    permission_classes = [IsAuthenticated, ModulePermission]

    def get(self, request):
        date_from, date_to = period_range(request)
        staff = User.objects.filter(is_active=True).order_by("role", "full_name", "username")
        attendance = {
            row["user"]: row
            for row in Attendance.objects.filter(date__gte=date_from, date__lte=date_to)
            .values("user")
            .annotate(
                present=Count("id", filter=Q(status__in=[Attendance.Status.PRESENT, Attendance.Status.LATE])),
                absent=Count("id", filter=Q(status=Attendance.Status.ABSENT)),
                leave=Count("id", filter=Q(status=Attendance.Status.LEAVE)),
            )
        }
        paid = {
            row["employee"]: row["total"]
            for row in Transaction.objects.filter(
                type=Transaction.Type.EXPENSE,
                category="salary",
                employee__isnull=False,
                occurred_on__gte=date_from,
                occurred_on__lte=date_to,
            )
            .values("employee")
            .annotate(total=Sum("amount"))
        }
        rows = []
        for user in staff:
            att = attendance.get(user.id, {"present": 0, "absent": 0, "leave": 0})
            days = att["present"] or 0
            if user.salary_type == SalaryType.DAILY:
                expected = user.salary_amount * days
            elif user.salary_type == SalaryType.WEEKLY:
                expected = user.salary_amount * (Decimal(days) / Decimal("7"))
            else:
                expected = user.salary_amount
            expected = expected.quantize(Decimal("0.01"))
            paid_amount = paid.get(user.id, ZERO).quantize(Decimal("0.01"))
            rows.append(
                {
                    "id": user.id,
                    "name": user.display_name,
                    "role": user.role,
                    "salary_type": user.salary_type,
                    "salary_amount": str(user.salary_amount),
                    "present_days": days,
                    "absent_days": att["absent"] or 0,
                    "leave_days": att["leave"] or 0,
                    "expected": str(expected),
                    "paid": str(paid_amount),
                    "balance": str((expected - paid_amount).quantize(Decimal("0.01"))),
                }
            )
        return Response(
            {
                "date_from": date_from,
                "date_to": date_to,
                "rows": rows,
                "totals": {
                    "expected": str(sum((Decimal(row["expected"]) for row in rows), ZERO)),
                    "paid": str(sum((Decimal(row["paid"]) for row in rows), ZERO).quantize(Decimal("0.01"))),
                    "balance": str(sum((Decimal(row["balance"]) for row in rows), ZERO)),
                },
            }
        )

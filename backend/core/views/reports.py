from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.db.models import Count, DecimalField, F, Q, Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rest_framework.exceptions import PermissionDenied, ValidationError

from ..models import (
    Customer,
    Ingredient,
    Order,
    OrderItem,
    Payment,
    RestaurantTable,
    Role,
    SalaryType,
    Transaction,
    User,
)
from ..permissions import ModulePermission
from ..utils import audit

ZERO = Decimal("0")
MONEY = DecimalField(max_digits=14, decimal_places=2)


def money_sum(expr):
    return Sum(expr, default=ZERO, output_field=MONEY)


def date_range(request):
    today = timezone.localdate()
    date_from = parse_date(request.query_params.get("date_from") or "") or today.replace(day=1)
    date_to = parse_date(request.query_params.get("date_to") or "") or today
    return date_from, date_to


class DashboardView(APIView):
    module = "dashboard"
    permission_classes = [IsAuthenticated, ModulePermission]

    def get(self, request):
        today = timezone.localdate()
        cache_key = f"restoran3d:dashboard:{today}:{timezone.now():%H%M}"
        cached = cache.get(cache_key)
        if cached:
            return Response(cached)

        valid_orders = Order.objects.exclude(status=Order.Status.CANCELLED)
        today_orders = valid_orders.filter(created_at__date=today)
        today_stats = today_orders.aggregate(revenue=money_sum("total"), orders=Count("id"))
        avg_check = (today_stats["revenue"] / today_stats["orders"]) if today_stats["orders"] else ZERO

        week_start = today - timedelta(days=6)
        weekly = (
            valid_orders.filter(created_at__date__gte=week_start)
            .annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(revenue=money_sum("total"), orders=Count("id"))
            .order_by("day")
        )
        weekly_map = {row["day"].isoformat(): row for row in weekly}
        sales_chart = []
        for offset in range(7):
            day = (week_start + timedelta(days=offset)).isoformat()
            row = weekly_map.get(day)
            sales_chart.append(
                {"date": day, "revenue": str(row["revenue"] if row else 0), "orders": row["orders"] if row else 0}
            )

        top_products = (
            OrderItem.objects.filter(order__in=valid_orders)
            .values("name")
            .annotate(
                quantity_sold=Sum("quantity", default=0),
                revenue=Sum(F("price") * F("quantity"), default=ZERO, output_field=MONEY),
            )
            .order_by("-quantity_sold")[:5]
        )

        status_counts = {row["status"]: row["count"] for row in valid_orders.values("status").annotate(count=Count("id"))}
        active_orders = valid_orders.filter(
            status__in=[Order.Status.NEW, Order.Status.ACCEPTED, Order.Status.PREPARING, Order.Status.READY]
        ).count()
        low_stock = Ingredient.objects.filter(is_active=True, stock__lte=F("min_stock")).count()
        table_counts = {row["status"]: row["count"] for row in RestaurantTable.objects.values("status").annotate(count=Count("id"))}
        recent = list(
            valid_orders.select_related("table")
            .values("id", "number", "status", "payment_status", "total", "type", "created_at", "table__number")
            .order_by("-created_at")[:8]
        )
        for row in recent:
            row["total"] = str(row["total"])
            row["created_at"] = row["created_at"].isoformat()

        data = {
            "today": {
                "revenue": str(today_stats["revenue"] or 0),
                "orders": today_stats["orders"] or 0,
                "avg_check": str(round(avg_check, 2)),
                "active_orders": active_orders,
            },
            "sales_chart": sales_chart,
            "top_products": [
                {"name": row["name"], "quantity": row["quantity_sold"], "revenue": str(row["revenue"])}
                for row in top_products
            ],
            "status_counts": status_counts,
            "low_stock_count": low_stock,
            "table_counts": table_counts,
            "customers_count": Customer.objects.count(),
            "recent_orders": recent,
            "currency": "UZS",
            "generated_at": timezone.now().isoformat(),
        }
        cache.set(cache_key, data, timeout=20)
        return Response(data)


class ReportSummaryView(APIView):
    module = "reports"
    permission_classes = [IsAuthenticated, ModulePermission]

    def get(self, request):
        date_from, date_to = date_range(request)
        orders = Order.objects.exclude(status=Order.Status.CANCELLED).filter(
            created_at__date__gte=date_from, created_at__date__lte=date_to
        )
        totals = orders.aggregate(
            revenue=money_sum("total"),
            discount=money_sum("discount_amount"),
            service=money_sum("service_fee"),
            paid=money_sum("paid_amount"),
            orders=Count("id"),
        )
        by_day = (
            orders.annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(revenue=money_sum("total"), orders=Count("id"))
            .order_by("day")
        )
        by_type = orders.values("type").annotate(revenue=money_sum("total"), orders=Count("id")).order_by("-revenue")
        by_payment = (
            Payment.objects.filter(order__in=orders, is_refunded=False)
            .values("method")
            .annotate(revenue=money_sum("amount"), count=Count("id"))
            .order_by("-revenue")
        )
        by_waiter = (
            orders.values("waiter__full_name", "waiter__username")
            .annotate(revenue=money_sum("total"), orders=Count("id"))
            .order_by("-revenue")
        )
        top_products = (
            OrderItem.objects.filter(order__in=orders)
            .values("name")
            .annotate(
                quantity_sold=Sum("quantity", default=0),
                revenue=Sum(F("price") * F("quantity"), default=ZERO, output_field=MONEY),
            )
            .order_by("-revenue")[:10]
        )
        expenses = (
            Transaction.objects.filter(
                type=Transaction.Type.EXPENSE, occurred_on__gte=date_from, occurred_on__lte=date_to
            ).aggregate(total=money_sum("amount"))["total"]
        )
        return Response(
            {
                "date_from": date_from,
                "date_to": date_to,
                "totals": {
                    "revenue": str(totals["revenue"] or 0),
                    "discount": str(totals["discount"] or 0),
                    "service": str(totals["service"] or 0),
                    "paid": str(totals["paid"] or 0),
                    "orders": totals["orders"] or 0,
                    "expenses": str(expenses or 0),
                    "profit": str((totals["revenue"] or ZERO) - (expenses or ZERO)),
                },
                "by_day": [
                    {"date": row["day"].isoformat(), "revenue": str(row["revenue"]), "orders": row["orders"]}
                    for row in by_day
                ],
                "by_type": [
                    {"type": row["type"], "revenue": str(row["revenue"]), "orders": row["orders"]} for row in by_type
                ],
                "by_payment": [
                    {"method": row["method"], "revenue": str(row["revenue"]), "count": row["count"]} for row in by_payment
                ],
                "by_waiter": [
                    {
                        "name": row["waiter__full_name"] or row["waiter__username"] or "-",
                        "revenue": str(row["revenue"]),
                        "orders": row["orders"],
                    }
                    for row in by_waiter
                ],
                "top_products": [
                    {"name": row["name"], "quantity": row["quantity_sold"], "revenue": str(row["revenue"])}
                    for row in top_products
                ],
            }
        )


class ReportExportView(APIView):
    module = "reports"
    permission_classes = [IsAuthenticated, ModulePermission]

    def get(self, request):
        if (request.query_params.get("filetype") or "xlsx").lower() == "pdf":
            return self._pdf(request)

        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill

        date_from, date_to = date_range(request)
        orders = (
            Order.objects.exclude(status=Order.Status.CANCELLED)
            .filter(created_at__date__gte=date_from, created_at__date__lte=date_to)
            .select_related("table", "waiter")
            .prefetch_related("items")
            .order_by("created_at")
        )
        wb = Workbook()
        ws = wb.active
        ws.title = "Orders"
        header = [
            "Order",
            "Date",
            "Type",
            "Status",
            "Payment",
            "Table",
            "Customer",
            "Waiter",
            "Subtotal",
            "Discount",
            "Service",
            "Total",
            "Paid",
        ]
        ws.append(header)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F6F5C")
        for order in orders:
            ws.append(
                [
                    order.number,
                    timezone.localtime(order.created_at).strftime("%Y-%m-%d %H:%M"),
                    order.get_type_display(),
                    order.get_status_display(),
                    order.get_payment_status_display(),
                    order.table.number if order.table else "",
                    order.customer_name,
                    order.waiter.display_name if order.waiter else "",
                    float(order.subtotal),
                    float(order.discount_amount),
                    float(order.service_fee),
                    float(order.total),
                    float(order.paid_amount),
                ]
            )
        items_ws = wb.create_sheet("Items")
        items_ws.append(["Order", "Product", "Qty", "Price", "Line total"])
        for cell in items_ws[1]:
            cell.font = Font(bold=True)
        for order in orders:
            for item in order.items.all():
                items_ws.append([order.number, item.name, item.quantity, float(item.price), float(item.line_total)])
        for sheet in (ws, items_ws):
            for column in sheet.columns:
                letter = column[0].column_letter
                width = max((len(str(cell.value or "")) for cell in column), default=10)
                sheet.column_dimensions[letter].width = min(40, max(12, width + 2))
        response = HttpResponse(
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        response["Content-Disposition"] = (
            f'attachment; filename="report-{date_from}-{date_to}.xlsx"'
        )
        wb.save(response)
        return response

    def _pdf(self, request):
        """Printable PDF with DejaVu so Uzbek/Russian text is embedded correctly."""
        from pathlib import Path

        from django.conf import settings
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        lang = (request.query_params.get("lang") or "uz").lower()[:2]
        if lang not in ("uz", "ru", "en"):
            lang = "en"
        text = {
            "uz": {
                "title": "Sotuv hisoboti",
                "period": "Davr",
                "generated": "Yaratilgan",
                "orders": "Buyurtmalar",
                "revenue": "Tushum",
                "paid": "To‘langan",
                "expenses": "Xarajatlar",
                "profit": "Foyda",
                "number": "Raqam",
                "date": "Sana",
                "type": "Turi",
                "status": "Holat",
                "payment": "To‘lov",
                "table": "Stol",
                "total": "Jami",
                "empty": "Bu davrda buyurtma yo‘q",
                "statuses": {
                    "new": "Yangi",
                    "accepted": "Qabul qilindi",
                    "preparing": "Tayyorlanmoqda",
                    "ready": "Tayyor",
                    "delivering": "Yetkazilmoqda",
                    "completed": "Yakunlandi",
                    "cancelled": "Bekor qilindi",
                },
                "types": {"dine_in": "Zalda", "takeaway": "Olib ketish", "delivery": "Yetkazib berish"},
                "methods": {"cash": "Naqd", "card": "Karta", "other": "Boshqa"},
                "payment_statuses": {"unpaid": "To‘lanmagan", "paid": "To‘langan", "refunded": "Qaytarilgan"},
            },
            "ru": {
                "title": "Отчёт по продажам",
                "period": "Период",
                "generated": "Создан",
                "orders": "Заказы",
                "revenue": "Выручка",
                "paid": "Оплачено",
                "expenses": "Расходы",
                "profit": "Прибыль",
                "number": "Номер",
                "date": "Дата",
                "type": "Тип",
                "status": "Статус",
                "payment": "Оплата",
                "table": "Стол",
                "total": "Итого",
                "empty": "За этот период заказов нет",
                "statuses": {
                    "new": "Новый",
                    "accepted": "Принят",
                    "preparing": "Готовится",
                    "ready": "Готов",
                    "delivering": "Доставляется",
                    "completed": "Завершён",
                    "cancelled": "Отменён",
                },
                "types": {"dine_in": "В зале", "takeaway": "С собой", "delivery": "Доставка"},
                "methods": {"cash": "Наличные", "card": "Карта", "other": "Другое"},
                "payment_statuses": {"unpaid": "Не оплачен", "paid": "Оплачен", "refunded": "Возврат"},
            },
            "en": {
                "title": "Sales report",
                "period": "Period",
                "generated": "Generated",
                "orders": "Orders",
                "revenue": "Revenue",
                "paid": "Paid",
                "expenses": "Expenses",
                "profit": "Profit",
                "number": "Number",
                "date": "Date",
                "type": "Type",
                "status": "Status",
                "payment": "Payment",
                "table": "Table",
                "total": "Total",
                "empty": "No orders in this period",
                "statuses": {
                    "new": "New",
                    "accepted": "Accepted",
                    "preparing": "Preparing",
                    "ready": "Ready",
                    "delivering": "Delivering",
                    "completed": "Completed",
                    "cancelled": "Cancelled",
                },
                "types": {"dine_in": "Dine in", "takeaway": "Takeaway", "delivery": "Delivery"},
                "methods": {"cash": "Cash", "card": "Card", "other": "Other"},
                "payment_statuses": {"unpaid": "Unpaid", "paid": "Paid", "refunded": "Refunded"},
            },
        }.get(lang) or {}

        date_from, date_to = date_range(request)
        orders = list(
            Order.objects.exclude(status=Order.Status.CANCELLED)
            .filter(created_at__date__gte=date_from, created_at__date__lte=date_to)
            .select_related("table")
            .prefetch_related("payments")
            .order_by("created_at")
        )
        revenue = sum((order.total for order in orders), Decimal("0"))
        paid = sum((order.paid_amount for order in orders), Decimal("0"))
        expenses = (
            Transaction.objects.filter(
                type=Transaction.Type.EXPENSE, occurred_on__gte=date_from, occurred_on__lte=date_to
            ).aggregate(total=money_sum("amount"))["total"]
            or Decimal("0")
        )
        profit = revenue - expenses

        font_dir = Path(settings.BASE_DIR) / "core" / "static" / "fonts"
        regular, bold = "Helvetica", "Helvetica-Bold"
        try:
            pdfmetrics.registerFont(TTFont("ReportSans", str(font_dir / "DejaVuSans.ttf")))
            pdfmetrics.registerFont(TTFont("ReportSans-Bold", str(font_dir / "DejaVuSans-Bold.ttf")))
            regular, bold = "ReportSans", "ReportSans-Bold"
        except Exception:
            # The built-in fonts still produce a valid PDF for Latin-only data.
            pass

        def fmt(value):
            return f"{Decimal(value or 0):,.2f}".replace(",", " ")

        title_style = ParagraphStyle("ReportTitle", fontName=bold, fontSize=16, leading=20, spaceAfter=2)
        meta_style = ParagraphStyle(
            "ReportMeta", fontName=regular, fontSize=8.5, leading=12, textColor=colors.HexColor("#555555")
        )

        response = HttpResponse(content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="report-{date_from}-{date_to}.pdf"'
        response["Cache-Control"] = "no-store"

        document = SimpleDocTemplate(
            response,
            pagesize=landscape(A4),
            leftMargin=12 * mm,
            rightMargin=12 * mm,
            topMargin=12 * mm,
            bottomMargin=12 * mm,
            title=f"{text['title']} {date_from} — {date_to}",
        )

        summary = Table(
            [
                [text["orders"], str(len(orders)), text["revenue"], fmt(revenue)],
                [text["paid"], fmt(paid), text["expenses"], fmt(expenses)],
                [text["profit"], fmt(profit), text["period"], f"{date_from} — {date_to}"],
            ],
            colWidths=[35 * mm, 45 * mm, 35 * mm, 60 * mm],
        )
        summary.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), regular),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#6b7280")),
                    ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#6b7280")),
                    ("FONTNAME", (1, 0), (1, -1), bold),
                    ("FONTNAME", (3, 0), (3, -1), bold),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("LINEBELOW", (0, 0), (-1, -2), 0.25, colors.HexColor("#e5e7eb")),
                ]
            )
        )

        story = [
            Paragraph(text["title"], title_style),
            Paragraph(
                f"{text['period']}: {date_from} — {date_to} · {text['generated']}: "
                f"{timezone.localtime():%Y-%m-%d %H:%M}",
                meta_style,
            ),
            Spacer(1, 8),
            summary,
            Spacer(1, 12),
        ]

        if orders:
            rows = [[
                text["number"],
                text["date"],
                text["type"],
                text["status"],
                text["payment"],
                text["table"],
                text["total"],
            ]]
            for order in orders:
                payment = next((row for row in order.payments.all() if not row.is_refunded), None)
                if payment:
                    payment_label = text["methods"].get(payment.method, payment.method)
                else:
                    payment_label = text["payment_statuses"].get(order.payment_status, order.payment_status)
                rows.append(
                    [
                        order.number,
                        timezone.localtime(order.created_at).strftime("%d.%m.%Y %H:%M"),
                        text["types"].get(order.type, order.type),
                        text["statuses"].get(order.status, order.status),
                        payment_label,
                        order.table.number if order.table else "—",
                        fmt(order.total),
                    ]
                )
            orders_table = Table(
                rows,
                colWidths=[34 * mm, 32 * mm, 28 * mm, 32 * mm, 28 * mm, 18 * mm, 30 * mm],
                repeatRows=1,
            )
            orders_table.setStyle(
                TableStyle(
                    [
                        ("FONTNAME", (0, 0), (-1, -1), regular),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("FONTNAME", (0, 0), (-1, 0), bold),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f6f5c")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f7f7")]),
                        ("ALIGN", (6, 1), (6, -1), "RIGHT"),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                        ("LINEBELOW", (0, 1), (-1, -1), 0.2, colors.HexColor("#e5e7eb")),
                    ]
                )
            )
            story.append(orders_table)
        else:
            story.append(Paragraph(text["empty"], meta_style))

        document.build(story)
        return response


class SalaryView(APIView):
    """Staff salaries: configured rate (daily/weekly/monthly) and payments.

    Every salary payment is booked as an expense transaction, so it lands in
    finance and sales reports automatically.
    """

    module = "reports"
    permission_classes = [IsAuthenticated, ModulePermission]

    def get(self, request):
        date_from, date_to = date_range(request)
        payments = Transaction.objects.filter(
            type=Transaction.Type.EXPENSE,
            category="salary",
            employee__isnull=False,
            occurred_on__gte=date_from,
            occurred_on__lte=date_to,
        ).select_related("employee")
        paid_by_employee = {
            row["employee"]: row["total"]
            for row in payments.values("employee").annotate(total=money_sum("amount"))
        }
        by_kind = {kind: ZERO for kind in SalaryType.values}
        for row in payments.values("salary_kind").annotate(total=money_sum("amount")):
            if row["salary_kind"] in by_kind:
                by_kind[row["salary_kind"]] = row["total"]
        total_paid = sum(paid_by_employee.values(), ZERO).quantize(Decimal("0.01"))
        staff = User.objects.filter(is_active=True).order_by("role", "full_name", "username")
        return Response(
            {
                "date_from": date_from,
                "date_to": date_to,
                "staff": [
                    {
                        "id": user.id,
                        "name": user.display_name,
                        "username": user.username,
                        "role": user.role,
                        "salary_type": user.salary_type,
                        "salary_amount": str(user.salary_amount),
                        "paid": str(paid_by_employee.get(user.id, ZERO).quantize(Decimal("0.01"))),
                    }
                    for user in staff
                ],
                "totals": {
                    "paid": str(total_paid),
                    "count": payments.count(),
                    "by_kind": {
                        kind: str(value.quantize(Decimal("0.01"))) for kind, value in by_kind.items()
                    },
                },
                "payments": [
                    {
                        "id": row.id,
                        "employee": row.employee_id,
                        "employee_name": row.employee.display_name if row.employee else "",
                        "salary_kind": row.salary_kind,
                        "amount": str(row.amount),
                        "description": row.description,
                        "occurred_on": row.occurred_on.isoformat(),
                        "created_at": row.created_at.isoformat(),
                    }
                    for row in payments.order_by("-occurred_on", "-id")[:200]
                ],
            }
        )

    def post(self, request):
        if request.user.role not in (Role.ADMIN, Role.MANAGER):
            raise PermissionDenied("Only managers and admins can record salary payments.")
        employee = User.objects.filter(pk=request.data.get("employee")).first()
        if not employee:
            raise ValidationError({"employee": "Select a staff member."})
        try:
            amount = Decimal(str(request.data.get("amount") or "0"))
        except Exception:
            raise ValidationError({"amount": "Enter a valid amount."})
        if amount <= 0:
            raise ValidationError({"amount": "Amount must be greater than zero."})
        kind = request.data.get("salary_kind") or employee.salary_type
        if kind not in SalaryType.values:
            raise ValidationError({"salary_kind": "Unknown salary period."})
        occurred_on = parse_date(str(request.data.get("occurred_on") or "")) or timezone.localdate()
        note = (request.data.get("description") or "").strip()
        labels = {"daily": "kunlik maosh", "weekly": "haftalik maosh", "monthly": "oylik maosh"}
        transaction = Transaction.objects.create(
            type=Transaction.Type.EXPENSE,
            amount=amount,
            category="salary",
            salary_kind=kind,
            employee=employee,
            description=note or f"{employee.display_name} — {labels[kind]}",
            created_by=request.user,
            occurred_on=occurred_on,
        )
        audit(
            request.user,
            "staff.salary_paid",
            "Transaction",
            transaction.id,
            {"employee": employee.id, "amount": str(amount), "kind": kind},
            request,
        )
        return Response({"id": transaction.id, "amount": str(transaction.amount)}, status=201)


class SalaryDetailView(APIView):
    module = "reports"
    permission_classes = [IsAuthenticated, ModulePermission]

    def delete(self, request, pk):
        if request.user.role not in (Role.ADMIN, Role.MANAGER):
            raise PermissionDenied("Only managers and admins can delete salary payments.")
        payment = Transaction.objects.filter(
            pk=pk,
            type=Transaction.Type.EXPENSE,
            category="salary",
            employee__isnull=False,
        ).first()
        if not payment:
            raise ValidationError({"detail": "Salary payment not found."})
        audit(
            request.user,
            "staff.salary_deleted",
            "Transaction",
            payment.id,
            {"employee": payment.employee_id, "amount": str(payment.amount)},
            request,
        )
        payment.delete()
        return Response(status=204)

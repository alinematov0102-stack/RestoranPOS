"""Payroll rules: every salary period, absence and already-paid amount."""
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from core.models import (
    Attendance,
    Restaurant,
    Role,
    SalaryType,
    Subscription,
    SubscriptionPlan,
    Transaction,
    User,
)
from core.tenancy import clear_current_restaurant, set_current_restaurant


class TenantAPIClient(APIClient):
    """Select the fixture's restaurant before every request."""

    restaurant = None

    def request(self, *args, **kwargs):
        set_current_restaurant(self.restaurant)
        return super().request(*args, **kwargs)


class PayrollRulesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.restaurant = Restaurant.objects.create(name="Payroll Restoran")
        plan = SubscriptionPlan.objects.filter(code="premium").first()
        Subscription.objects.update_or_create(
            restaurant=cls.restaurant,
            defaults={
                "plan": plan,
                "status": Subscription.Status.ACTIVE,
                "current_period_end": timezone.localdate() + timedelta(days=365),
                "license_key": "R3D-TEST-PAYROLL",
            },
        )
        cls.admin = User.objects.create_user(
            username="payroll_admin",
            password="Admin12345!",
            role=Role.ADMIN,
            full_name="Payroll Admin",
            restaurant=cls.restaurant,
        )
        cls.daily = cls.staff("Daily Worker", SalaryType.DAILY, "100000")
        cls.weekly = cls.staff("Weekly Worker", SalaryType.WEEKLY, "700000")
        cls.monthly = cls.staff("Monthly Worker", SalaryType.MONTHLY, "3000000")

    @classmethod
    def staff(cls, name, salary_type, amount):
        return User.objects.create_user(
            username=name.lower().replace(" ", "_"),
            password="Admin12345!",
            role=Role.WAITER,
            full_name=name,
            salary_type=salary_type,
            salary_amount=Decimal(amount),
            restaurant=cls.restaurant,
        )

    def setUp(self):
        self.client = TenantAPIClient()
        self.client.restaurant = self.restaurant
        self.client.force_authenticate(user=self.admin)
        set_current_restaurant(self.restaurant)

    def tearDown(self):
        clear_current_restaurant()

    def mark(self, user, days_ago, status=Attendance.Status.PRESENT):
        return Attendance.objects.create(
            restaurant=self.restaurant,
            user=user,
            date=timezone.localdate() - timedelta(days=days_ago),
            status=status,
        )

    def payroll(self):
        response = self.client.get("/api/hr/payroll/")
        self.assertEqual(response.status_code, 200, response.data)
        return {row["id"]: row for row in response.data["rows"]}

    def test_daily_salary_counts_present_and_late_days(self):
        for days_ago, status in (
            (1, Attendance.Status.PRESENT),
            (2, Attendance.Status.PRESENT),
            (3, Attendance.Status.PRESENT),
            (4, Attendance.Status.PRESENT),
            (5, Attendance.Status.PRESENT),
            (6, Attendance.Status.LATE),
            (7, Attendance.Status.ABSENT),
            (8, Attendance.Status.LEAVE),
        ):
            self.mark(self.daily, days_ago, status)

        row = self.payroll()[self.daily.id]
        self.assertEqual(row["present_days"], 6)
        self.assertEqual(row["absent_days"], 1)
        self.assertEqual(row["leave_days"], 1)
        self.assertEqual(row["expected"], "600000.00")
        self.assertEqual(row["paid"], "0.00")
        self.assertEqual(row["balance"], "600000.00")

    def test_weekly_salary_is_prorated_by_attended_days(self):
        for days_ago in range(1, 4):
            self.mark(self.weekly, days_ago)

        row = self.payroll()[self.weekly.id]
        self.assertEqual(row["present_days"], 3)
        self.assertEqual(row["expected"], "300000.00")

    def test_monthly_salary_is_fixed_and_absences_are_reported(self):
        self.mark(self.monthly, 1)
        self.mark(self.monthly, 2, Attendance.Status.ABSENT)
        self.mark(self.monthly, 3, Attendance.Status.LEAVE)

        row = self.payroll()[self.monthly.id]
        self.assertEqual(row["present_days"], 1)
        self.assertEqual(row["absent_days"], 1)
        self.assertEqual(row["leave_days"], 1)
        self.assertEqual(row["expected"], "3000000.00")

    def test_paid_only_counts_salary_expenses(self):
        self.mark(self.daily, 1)
        self.mark(self.daily, 2)
        Transaction.objects.create(
            restaurant=self.restaurant,
            type=Transaction.Type.EXPENSE,
            category="salary",
            salary_kind=SalaryType.DAILY,
            employee=self.daily,
            amount=Decimal("150000"),
        )
        # Income that merely mentions the employee must not reduce the balance.
        Transaction.objects.create(
            restaurant=self.restaurant,
            type=Transaction.Type.INCOME,
            category="order",
            employee=self.daily,
            amount=Decimal("999999"),
        )

        row = self.payroll()[self.daily.id]
        self.assertEqual(row["expected"], "200000.00")
        self.assertEqual(row["paid"], "150000.00")
        self.assertEqual(row["balance"], "50000.00")

        totals = self.client.get("/api/hr/payroll/").data["totals"]
        self.assertEqual(totals["paid"], "150000.00")
        # Other staff still owe their own expected salary in the same total.
        self.assertEqual(totals["balance"], "3050000.00")

    def test_salary_report_matches_payroll_and_ignores_income(self):
        self.mark(self.weekly, 1)
        Transaction.objects.create(
            restaurant=self.restaurant,
            type=Transaction.Type.EXPENSE,
            category="salary",
            salary_kind=SalaryType.WEEKLY,
            employee=self.weekly,
            amount=Decimal("100000"),
        )
        Transaction.objects.create(
            restaurant=self.restaurant,
            type=Transaction.Type.INCOME,
            category="order",
            employee=self.weekly,
            amount=Decimal("777777"),
        )

        response = self.client.get("/api/reports/salaries/")
        self.assertEqual(response.status_code, 200, response.data)
        row = next(item for item in response.data["staff"] if item["id"] == self.weekly.id)
        self.assertEqual(row["paid"], "100000.00")
        self.assertEqual(response.data["totals"]["paid"], "100000.00")
        self.assertEqual(response.data["totals"]["by_kind"]["weekly"], "100000.00")

        payroll_row = self.payroll()[self.weekly.id]
        self.assertEqual(payroll_row["paid"], "100000.00")
        self.assertEqual(payroll_row["balance"], "0.00")

    def test_salary_payment_requires_valid_amount_and_period(self):
        url = "/api/reports/salaries/"
        zero = self.client.post(
            url,
            {"employee": self.daily.id, "amount": "0", "salary_kind": "daily"},
            format="json",
        )
        self.assertEqual(zero.status_code, 400)
        unknown = self.client.post(
            url,
            {"employee": self.daily.id, "amount": "100000", "salary_kind": "yearly"},
            format="json",
        )
        self.assertEqual(unknown.status_code, 400)
        self.assertIn("salary_kind", unknown.data["fields"])

    def test_deleting_salary_payment_only_removes_salary_expense(self):
        income = Transaction.objects.create(
            restaurant=self.restaurant,
            type=Transaction.Type.INCOME,
            category="order",
            employee=self.daily,
            amount=Decimal("50000"),
        )
        response = self.client.delete(f"/api/reports/salaries/{income.id}/")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertTrue(Transaction.objects.filter(pk=income.id).exists())

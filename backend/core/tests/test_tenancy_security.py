"""Cross-tenant isolation: no request may read or write another restaurant."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from core.models import Attendance, Restaurant, Role, Shift, Subscription, SubscriptionPlan, User
from core.tenancy import clear_current_restaurant, set_current_restaurant


class TenantAPIClient(APIClient):
    """Select the fixture's restaurant before every request."""

    restaurant = None

    def request(self, *args, **kwargs):
        set_current_restaurant(self.restaurant)
        return super().request(*args, **kwargs)


class MultiTenantSecurityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alpha = Restaurant.objects.create(name="Alpha Restoran")
        cls.beta = Restaurant.objects.create(name="Beta Restoran")
        plan = SubscriptionPlan.objects.filter(code="premium").first()
        for restaurant in (cls.alpha, cls.beta):
            Subscription.objects.update_or_create(
                restaurant=restaurant,
                defaults={
                    "plan": plan,
                    "status": Subscription.Status.ACTIVE,
                    "current_period_end": timezone.localdate() + timedelta(days=365),
                    "license_key": f"R3D-TEST-{restaurant.slug.upper()}",
                },
            )

        def staff(username, restaurant, role=Role.WAITER):
            return User.objects.create_user(
                username=username,
                password="Admin12345!",
                role=role,
                full_name=username.replace("_", " ").title(),
                restaurant=restaurant,
            )

        cls.alpha_admin = staff("alpha_admin", cls.alpha, Role.ADMIN)
        cls.beta_admin = staff("beta_admin", cls.beta, Role.ADMIN)
        cls.alpha_waiter = staff("alpha_waiter", cls.alpha)
        cls.beta_waiter = staff("beta_waiter", cls.beta)
        cls.platform = User.objects.create_superuser(
            username="platform_test", password="Admin12345!", full_name="Platform Owner"
        )
        cls.platform.restaurant = None
        cls.platform.save(update_fields=["restaurant"])

    def setUp(self):
        self.client = TenantAPIClient()
        self.client.restaurant = self.alpha

    def tearDown(self):
        clear_current_restaurant()

    def api(self, user, restaurant, method, path, data=None):
        self.client.force_authenticate(user=user)
        self.client.restaurant = restaurant
        set_current_restaurant(restaurant)
        if method == "delete":
            return self.client.delete(path)
        if method == "get":
            return self.client.get(path)
        return getattr(self.client, method)(path, data or {}, format="json")

    def usernames(self, response):
        rows = response.data
        if isinstance(rows, dict):
            rows = rows.get("results", [])
        return {row["username"] for row in rows}

    def test_staff_list_only_contains_active_restaurant(self):
        response = self.api(self.alpha_admin, self.alpha, "get", "/api/staff/")
        self.assertEqual(response.status_code, 200, response.data)
        names = self.usernames(response)
        self.assertEqual(names, {"alpha_admin", "alpha_waiter"})

        response = self.api(self.beta_admin, self.beta, "get", "/api/staff/")
        self.assertEqual(self.usernames(response), {"beta_admin", "beta_waiter"})

    def test_platform_admin_without_restaurant_sees_no_tenant_rows(self):
        response = self.api(self.platform, None, "get", "/api/staff/")
        self.assertEqual(response.status_code, 200, response.data)
        # Only unassigned accounts may appear; never another tenant's staff.
        names = self.usernames(response)
        self.assertFalse(names & {"alpha_admin", "alpha_waiter", "beta_admin", "beta_waiter"})

    def test_login_resolves_user_then_scopes_the_request(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "beta_admin", "password": "Admin12345!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        token = response.data["tokens"]["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        listing = self.client.get("/api/staff/")
        self.assertEqual(listing.status_code, 200, listing.data)
        self.assertEqual(self.usernames(listing), {"beta_admin", "beta_waiter"})

    def test_attendance_bulk_rejects_other_restaurants_staff(self):
        response = self.api(
            self.alpha_admin,
            self.alpha,
            "post",
            "/api/attendance/bulk/",
            {
                "date": timezone.localdate().isoformat(),
                "rows": [{"user": self.beta_waiter.id, "status": "present"}],
            },
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(
            Attendance._base_manager.filter(restaurant=self.alpha, user=self.beta_waiter).exists()
        )
        self.assertFalse(
            Attendance._base_manager.filter(restaurant=self.beta, user=self.beta_waiter).exists()
        )

    def test_attendance_bulk_accepts_own_staff(self):
        response = self.api(
            self.alpha_admin,
            self.alpha,
            "post",
            "/api/attendance/bulk/",
            {
                "date": timezone.localdate().isoformat(),
                "rows": [{"user": self.alpha_waiter.id, "status": "present"}],
            },
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["saved"], 1)

    def test_shift_cannot_be_planned_for_other_restaurants_staff(self):
        response = self.api(
            self.alpha_admin,
            self.alpha,
            "post",
            "/api/shifts/",
            {"user": self.beta_waiter.id, "date": timezone.localdate().isoformat()},
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(
            Shift._base_manager.filter(restaurant=self.alpha, user=self.beta_waiter).exists()
        )

    def test_payroll_only_shows_active_restaurant_staff(self):
        response = self.api(self.alpha_admin, self.alpha, "get", "/api/hr/payroll/")
        self.assertEqual(response.status_code, 200, response.data)
        names = {row["name"] for row in response.data["rows"]}
        self.assertEqual(names, {"Alpha Admin", "Alpha Waiter"})

    def test_salary_payment_rejects_other_restaurants_employee(self):
        response = self.api(
            self.alpha_admin,
            self.alpha,
            "post",
            "/api/reports/salaries/",
            {
                "employee": self.beta_waiter.id,
                "salary_kind": "monthly",
                "amount": "1000000",
            },
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("employee", response.data["fields"])

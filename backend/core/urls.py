from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AttendanceViewSet,
    AuditLogViewSet,
    BackupDownloadView,
    BackupListCreateView,
    CategoryViewSet,
    CustomerViewSet,
    DailyCloseView,
    DashboardView,
    FinanceSummaryView,
    HealthView,
    HelpView,
    IngredientViewSet,
    KitchenQueueView,
    LicenseActivateView,
    LoginView,
    LogoutView,
    MeView,
    NotificationViewSet,
    OrderViewSet,
    PasswordChangeView,
    PaymentWebhookView,
    PayrollView,
    WebSocketTicketView,
    PlanViewSet,
    ProductViewSet,
    PublicMenuView,
    PublicOrderCancelView,
    PublicOrderStatusView,
    PublicOrderView,
    PublicReservationView,
    PublicTableView,
    PublicTablesView,
    RefreshView,
    ReportExportView,
    ReportSummaryView,
    SalaryDetailView,
    SalaryView,
    ReservationViewSet,
    RestaurantViewSet,
    SettingsView,
    RestaurantLogoView,
    ThemeView,
    ShiftViewSet,
    StaffViewSet,
    StockMovementViewSet,
    SubscriptionView,
    TableViewSet,
    TransactionViewSet,
)

router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="category")
router.register("products", ProductViewSet, basename="product")
router.register("tables", TableViewSet, basename="table")
router.register("reservations", ReservationViewSet, basename="reservation")
router.register("orders", OrderViewSet, basename="order")
router.register("customers", CustomerViewSet, basename="customer")
router.register("staff", StaffViewSet, basename="staff")
router.register("ingredients", IngredientViewSet, basename="ingredient")
router.register("stock-movements", StockMovementViewSet, basename="stock-movement")
router.register("transactions", TransactionViewSet, basename="transaction")
router.register("audit-logs", AuditLogViewSet, basename="audit-log")
router.register("notifications", NotificationViewSet, basename="notification")
router.register("attendance", AttendanceViewSet, basename="attendance")
router.register("shifts", ShiftViewSet, basename="shift")
router.register("tenants", RestaurantViewSet, basename="tenant")
router.register("plans", PlanViewSet, basename="plan")

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/refresh/", RefreshView.as_view(), name="token-refresh"),
    path("health/", HealthView.as_view(), name="health"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("auth/ws-ticket/", WebSocketTicketView.as_view(), name="ws-ticket"),
    path("auth/me/", MeView.as_view(), name="me"),
    path("auth/password/", PasswordChangeView.as_view(), name="password-change"),
    path("kitchen/queue/", KitchenQueueView.as_view(), name="kitchen-queue"),
    path("reports/dashboard/", DashboardView.as_view(), name="dashboard"),
    path("reports/summary/", ReportSummaryView.as_view(), name="report-summary"),
    path("reports/export/", ReportExportView.as_view(), name="report-export"),
    path("reports/salaries/", SalaryView.as_view(), name="report-salaries"),
    path("reports/salaries/<int:pk>/", SalaryDetailView.as_view(), name="report-salary-detail"),
    path("finance/summary/", FinanceSummaryView.as_view(), name="finance-summary"),
    path("finance/daily-close/", DailyCloseView.as_view(), name="daily-close"),
    path("system/settings/", SettingsView.as_view(), name="settings"),
    path("system/settings/logo/", RestaurantLogoView.as_view(), name="settings-logo"),
    path("system/theme/", ThemeView.as_view(), name="theme"),
    path("system/backups/", BackupListCreateView.as_view(), name="backups"),
    path("system/backups/<str:name>/", BackupDownloadView.as_view(), name="backup-download"),
    path("public/menu/", PublicMenuView.as_view(), name="public-menu"),
    path("public/tables/", PublicTablesView.as_view(), name="public-tables"),
    path("public/tables/<uuid:token>/", PublicTableView.as_view(), name="public-table"),
    path("public/orders/", PublicOrderView.as_view(), name="public-order"),
    path("public/orders/<uuid:client_uuid>/", PublicOrderStatusView.as_view(), name="public-order-status"),
    path("public/orders/<uuid:client_uuid>/cancel/", PublicOrderCancelView.as_view(), name="public-order-cancel"),
    path("public/reservations/", PublicReservationView.as_view(), name="public-reservation"),
    path("public/payments/webhook/", PaymentWebhookView.as_view(), name="payment-webhook"),
    path("hr/payroll/", PayrollView.as_view(), name="hr-payroll"),
    path("subscription/", SubscriptionView.as_view(), name="subscription"),
    path("subscription/license/", LicenseActivateView.as_view(), name="subscription-license"),
    path("help/", HelpView.as_view(), name="help"),
    path("", include(router.urls)),
]

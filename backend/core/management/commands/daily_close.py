from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_date

from core.closing import close_day, close_pending_days


class Command(BaseCommand):
    help = "Freeze daily sales snapshots for past days (safe to run repeatedly)."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="Close one YYYY-MM-DD date instead of all pending days.")
        parser.add_argument("--force", action="store_true", help="Allow closing today's date.")

    def handle(self, *args, **options):
        if options["date"]:
            day = parse_date(options["date"])
            if not day:
                raise CommandError("Invalid --date, expected YYYY-MM-DD.")
            try:
                closure, created = close_day(day, force=options["force"])
            except ValueError as exc:
                raise CommandError(str(exc)) from exc
            if not closure:
                self.stdout.write("No sales to close for that date.")
            elif created:
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Closed {closure.closing_date}: {closure.orders_count} orders, {closure.amount}."
                    )
                )
            else:
                self.stdout.write(f"{closure.closing_date} is already closed.")
            return

        closed = close_pending_days()
        if not closed:
            self.stdout.write("No pending days to close.")
            return
        total = sum((closure.amount for closure in closed), start=0)
        for closure in closed:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Closed {closure.closing_date}: {closure.orders_count} orders, {closure.amount}."
                )
            )
        self.stdout.write(self.style.SUCCESS(f"Closed {len(closed)} day(s), total {total}."))

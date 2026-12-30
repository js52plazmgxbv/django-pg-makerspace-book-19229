"""Print a plain text shop report for the terminal.

Staff run this at the end of the week to capture utilization and
revenue without opening the dashboard. The output is stable plain
text so it can be pasted into shift notes as it stands."""
import json

from django.core.management.base import BaseCommand

from makerspace import reporting
from makerspace.catalog import catalog_summary
from makerspace.members import directory_summary


class Command(BaseCommand):
    help = "Print utilization, revenue, and catalog counts for the shop."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30)
        parser.add_argument("--json", action="store_true", dest="as_json")

    def handle(self, *args, **options):
        days = max(1, options["days"])
        payload = {
            "catalog": catalog_summary(),
            "members": directory_summary(),
            "revenue": reporting.revenue_report(days=days),
            "utilization": reporting.utilization_report(days=days),
            "materials": reporting.material_usage(limit=10),
        }
        if options["as_json"]:
            self.stdout.write(json.dumps(payload, indent=2, sort_keys=True))
            return
        catalog = payload["catalog"]
        revenue = payload["revenue"]
        self.stdout.write(f"Machines: {catalog['machines']} ({catalog['available']} available)")
        self.stdout.write(f"Active bookings: {catalog['active_bookings']}")
        self.stdout.write(
            f"Revenue window: {days} days, "
            f"{revenue['active_sessions']} active sessions, "
            f"{revenue['credits_charged']} credits, "
            f"{revenue['material_total']} materials"
        )
        for row in payload["utilization"]["machines"][:10]:
            self.stdout.write(
                f"{row['machine']}: {row['sessions']} sessions, "
                f"{row['booked_minutes']} minutes, "
                f"{row['utilization_share']} percent of open hours"
            )

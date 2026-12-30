"""Write one shop export to a file or to standard output."""
from django.core.management.base import BaseCommand, CommandError

from makerspace.exports import build_export

EXPORT_NAMES = ["machines", "members", "bookings", "consumables", "catalog"]


class Command(BaseCommand):
    help = "Export machines, members, bookings, consumables, or the catalog."

    def add_arguments(self, parser):
        parser.add_argument("name", choices=EXPORT_NAMES)
        parser.add_argument("--output", default="")

    def handle(self, *args, **options):
        try:
            filename, _content_type, text = build_export(options["name"])
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        if options["output"]:
            with open(options["output"], "w", encoding="utf-8", newline="") as handle:
                handle.write(text)
            self.stdout.write(f"wrote {filename} to {options['output']}")
        else:
            self.stdout.write(text, ending="")

from django.core.management.base import BaseCommand
import logging
from observations.odk import (
    import_turtle_track_or_nest,
    import_site_visit_start,
    import_site_visit_end,
    import_marine_wildlife_incident,
    import_turtle_sighting,
    import_turtle_track_or_nest_simple,
    import_predator_or_disturbance,
    link_late_track_encounters,
)
from wastd.odk import get_auth_headers


class Command(BaseCommand):
    help = "Runs ETL scripts to download Turtle Monitoring form submissions from ODK Central"

    def add_arguments(self, parser):
        parser.add_argument(
            "--initial-duration",
            action="store",
            default=8,
            type=int,
            help="Initial default duration (hours) to set as the length of new surveys",
            dest="initial_duration",
        )

        parser.add_argument(
            "--duration",
            action="store",
            default=8,
            type=int,
            help="Duration (hours) within which surveys should try to automatically link and claim orphan encounters",
            dest="duration",
        )

    def handle(self, *args, **options):
        logger = logging.getLogger("turtles")
        logger.info("Downloading auth headers")
        auth_headers = get_auth_headers()

        logger.info("Downloading data from Turtle Track or Nest form")
        track_ids = []
        try:
            track_ids = import_turtle_track_or_nest(auth_headers=auth_headers)
        except:
            logger.exception("An error occurred during import of Turtle Track or Nest")

        logger.info("Downloading data from Simple Turtle Track or Nest form")
        try:
            import_turtle_track_or_nest_simple(auth_headers=auth_headers)
        except:
            logger.exception("An error occurred during import of Simple Turtle Track or Nest")

        logger.info("Downloading data from Site Visit Start form")
        visits_available = True
        try:
            import_site_visit_start(initial_duration_hr=options["initial_duration"], auth_headers=auth_headers)
        except:
            visits_available = False
            logger.exception("An error occurred during import of Site Visit Start")

        logger.info("Downloading data from Site Visit End form, linking encounters")
        try:
            import_site_visit_end(duration_hr=options["duration"], auth_headers=auth_headers)
        except:
            visits_available = False
            logger.exception("An error occurred during import of Site Visit End")

        # Current visits take priority. A failed fetch could leave an old estimated end as the only match.
        if visits_available and track_ids:
            try:
                link_late_track_encounters(track_ids)
            except Exception:
                logger.exception("An error occurred linking late Track or Nest encounters to surveys")

        logger.info("Downloading data from Marine Wildlife Incident form")
        try:
            import_marine_wildlife_incident(auth_headers=auth_headers)
        except:
            logger.exception("An error occurred during import of Marine Wildlife Incident")

        logger.info("Downloading data from Turtle Sighting form")
        try:
            import_turtle_sighting(auth_headers=auth_headers)
        except:
            logger.exception("An error occurred during import of Turtle Sighting")

        logger.info("Downloading data from Predator or Disturbance form")
        try:
            import_predator_or_disturbance(auth_headers=auth_headers)
        except:
            logger.exception("An error occurred during import of Predator or Disturbance")

"""Track or Nest imports with real ORM writes and synthetic ODK responses."""

from io import BytesIO
from unittest.mock import patch

import xmltodict
from django.core.files.base import ContentFile, File
from django.core.files.storage import default_storage
from django.db import IntegrityError, connection
from django.test import TransactionTestCase, override_settings

from observations.models import Encounter, LightSourceObservation, MediaAttachment, TurtleHatchlingEmergenceObservation
from observations.odk import _track_photos, import_turtle_track_or_nest
from users.models import User
from wastd.odk import get_form_submission_data


def submission(instance_id, *bearings):
    sources = [
        {
            "light_bearing_manual": value,
            "light_source_type": "natural",
            "light_source_description": "Synthetic light",
            "light_source_photo": f"light-{i}.jpg",
        }
        for i, value in enumerate(bearings)
    ]
    return {
        "meta": {"instanceID": instance_id},
        "reporter": f"Test {instance_id}",
        "device_id": "fixture",
        "details": {
            "survey_start_time": "2026-01-01T00:00:00Z",
            "observed_at": "0 0 0 0",
            "nest_age": "fresh",
            "nest_type": "nest",
            "species": "cheloniidae-fam",
        },
        "fan_angles": {
            "photo_hatchling_tracks_seawards": "sea.jpg",
            "photo_hatchling_tracks_relief": "relief.jpg",
            "bearing_to_water_manual": "45",
            "leftmost_track_manual": "30",
            "rightmost_track_manual": "60",
            "no_tracks_main_group": "3",
            "no_tracks_main_group_min": None,
            "no_tracks_main_group_max": None,
            "hatchling_emergence_time_known": "no",
            "cloud_cover_at_emergence": None,
            "path_to_sea_comments": None,
            "outlier_tracks_present": "no",
            "light_sources_present": "yes",
        },
        "light_sources": {"light_source": sources[0] if len(sources) == 1 else sources},
    }


@override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}})
class TrackOrNestImportTests(TransactionTestCase):
    def setUp(self):
        self.download = self.enterContext(patch("observations.odk.get_submission_attachment"))
        self.download.side_effect = lambda *args: ContentFile(b"synthetic", name=args[-1])
        self.log = self.enterContext(patch("observations.odk.LOGGER.exception"))
        self.records = self.enterContext(patch("observations.odk.get_form_submission_data"))

    def run_import(self, *records):
        self.records.return_value = records
        import_turtle_track_or_nest(auth_headers={"test": "offline"})

    def bearings(self):
        return list(LightSourceObservation.objects.order_by("pk").values_list("bearing_light_degrees", flat=True))

    def test_single_decimal_survives_round_trip(self):
        self.run_import(submission("decimal", "123.5"))
        self.assertEqual(self.bearings(), [123.5])
        self.log.assert_not_called()

    def test_xml_retry_and_metadata_deduplication(self):
        # Exercise both import guards and the actual XML parser without reaching Central.
        self.records.side_effect = get_form_submission_data
        metadata = [{"instanceId": "xml", "reviewState": None}]
        with patch("wastd.odk.get_submissions_metadata", return_value=metadata), patch("wastd.odk.requests.get") as get_xml:
            response = get_xml.return_value
            response.content = xmltodict.unparse({"data": submission("xml", "15", "invalid")}).encode()
            self.run_import()
            self.assertFalse(Encounter.objects.exists())
            self.log.assert_called_once()

            response.content = xmltodict.unparse({"data": submission("xml", "15", "123.5")}).encode()
            self.run_import()
            self.assertEqual(self.bearings(), [15, 123.5])
            self.assertEqual(get_xml.call_count, 2)
            self.download.reset_mock()
            self.run_import()
            self.assertEqual(get_xml.call_count, 2)
            self.download.assert_not_called()
            self.assertEqual(Encounter.objects.count(), 1)
            self.assertEqual(MediaAttachment.objects.count(), 4)
            self.log.assert_called_once()

    def test_integer_zero_and_blank_bearings(self):
        self.run_import(submission("multi", "123", "0", "", None))
        self.assertEqual(self.bearings(), [123.0, 0.0, None, None])
        self.log.assert_not_called()

    def test_bad_second_light_rolls_back_only_that_submission_then_retries_once(self):
        self.run_import(submission("bad", "45", "invalid"), submission("good", "12"))
        self.log.assert_called_once()
        self.assertEqual(list(Encounter.objects.values_list("source_id", flat=True)), ["good"])
        self.assertFalse(User.objects.filter(name="Test bad").exists())
        self.assertEqual(self.bearings(), [12])
        self.assertEqual(TurtleHatchlingEmergenceObservation.objects.count(), 1)
        self.assertEqual(MediaAttachment.objects.count(), 3)
        self.assertFalse(default_storage.exists("encounter/bad/sea.jpg"))

        fixed = submission("bad", "45", "67.25")
        self.run_import(fixed)
        self.assertEqual(self.bearings(), [12, 45, 67.25])
        self.download.reset_mock()
        self.run_import(fixed)
        self.download.assert_not_called()
        self.assertEqual(Encounter.objects.count(), 2)
        self.assertEqual(TurtleHatchlingEmergenceObservation.objects.count(), 2)
        self.assertEqual(LightSourceObservation.objects.count(), 3)
        self.assertEqual(MediaAttachment.objects.count(), 7)
        self.log.assert_called_once()

    def test_nonfinite_bearings_cannot_silently_become_null(self):
        self.run_import(submission("infinite", "inf"), submission("nan", "NaN"))
        self.assertEqual(self.log.call_count, 2)
        self.assertFalse(Encounter.objects.exists())

    def test_no_photos_and_legacy_start_time(self):
        record = submission("legacy", "100")
        del record["fan_angles"], record["light_sources"]
        record["start_time"] = record["details"].pop("survey_start_time")
        self.run_import(record)
        self.download.assert_not_called()
        self.assertEqual(Encounter.objects.get().source_id, "legacy")
        self.log.assert_not_called()

    def test_photo_fields_preserve_titles_and_skip_empty_optional_photos(self):
        record = submission("all", "0", "90")
        record.update(
            nest_photos={"photo_nest_1": "n1", "photo_nest_2": "n2", "photo_nest_3": "n3"},
            egg_count={"photo_eggs": "e"},
            disturbance_observations={"disturbance_observation": [{"photo_disturbance": "d1"}, {"photo_disturbance": "d2"}]},
            track_photos={"photo_track_1": "t1", "photo_track_2": "t2"},
            nest_tag={"photo_tag": "tag"},
            loggers={"logger_details": [{"photo_logger": "logger"}, {"photo_logger": None}]},
            outlier_tracks={"outlier_track": {"outlier_track_photo": "outlier"}},
        )
        self.assertEqual(
            list(_track_photos(record)),
            [
                ("Photo of nest", "n1"),
                ("Photo of nest", "n2"),
                ("Photo of nest", "n3"),
                ("Photo of nest eggs", "e"),
                ("Photo of nest disturbance", "d1"),
                ("Photo of nest disturbance", "d2"),
                ("Photo of track", "t1"),
                ("Photo of track", "t2"),
                ("Photo of nest tag", "tag"),
                ("Photo of logger", "logger"),
                ("Seawards photo of fan angles", "sea.jpg"),
                ("Relief photo of fan angles", "relief.jpg"),
                ("Outlier track of fan angles", "outlier"),
                ("Light source photo", "light-0.jpg"),
                ("Light source photo", "light-1.jpg"),
            ],
        )

    def test_missing_or_empty_optional_photos_are_skipped(self):
        record = submission("optional", "0", "0.5")
        record["nest_photos"] = {"photo_nest_1": None, "photo_nest_2": ""}
        first, second = record["light_sources"]["light_source"]
        del first["light_source_photo"]
        second["light_source_photo"] = None
        self.run_import(record)
        self.log.assert_not_called()
        self.assertEqual(self.bearings(), [0, 0.5])
        self.assertEqual([call.args[-1] for call in self.download.call_args_list], ["sea.jpg", "relief.jpg"])
        self.assertEqual(MediaAttachment.objects.count(), 2)

    def test_missing_required_photo_rejects_record_before_persistence(self):
        record = submission("required", "1")
        record["fan_angles"]["photo_hatchling_tracks_seawards"] = None
        self.run_import(record)
        self.log.assert_called_once()
        self.download.assert_not_called()
        self.assertFalse(Encounter.objects.exists())

    def test_download_precedes_transaction_and_temporary_files_close(self):
        files = []

        def download(*args):
            self.assertFalse(connection.in_atomic_block)
            files.append(File(BytesIO(b"test"), name=args[-1]))
            return files[-1]

        self.download.side_effect = download
        self.run_import(submission("temp", "123"))
        self.log.assert_not_called()
        self.assertEqual(len(files), 3)
        self.assertTrue(all(file.closed for file in files))

    def test_attachment_failure_can_retry(self):
        record = submission("photo", "90")
        download = self.download.side_effect
        self.download.side_effect = [ContentFile(b"sea", name="sea.jpg"), OSError("download failed")]
        self.run_import(record)
        self.log.assert_called_once()
        self.assertFalse(Encounter.objects.exists())
        self.assertFalse(default_storage.exists("encounter/photo/sea.jpg"))
        self.download.side_effect = download
        self.run_import(record)
        self.assertEqual(self.bearings(), [90])
        self.assertEqual(MediaAttachment.objects.count(), 3)

    def test_media_row_failure_does_not_leave_files_or_remove_existing_media(self):
        filename = default_storage.save("encounter/row/sea.jpg", ContentFile(b"existing"))
        original_save = MediaAttachment.save

        def fail_second(photo, *args, **kwargs):
            original_save(photo, *args, **kwargs)
            if photo.attachment.name.endswith("/relief.jpg"):
                raise IntegrityError("synthetic media error")

        with patch.object(MediaAttachment, "save", fail_second):
            self.run_import(submission("row", "45"))
        self.log.assert_called_once()
        self.assertFalse(Encounter.objects.exists())
        self.assertFalse(MediaAttachment.objects.exists())
        self.assertEqual(default_storage.listdir("encounter/row")[1], ["sea.jpg"])
        with default_storage.open(filename) as existing:
            self.assertEqual(existing.read(), b"existing")

    def test_malformed_record_does_not_block_next_submission(self):
        self.run_import([], submission("", "23"), submission("valid", "56"))
        self.assertEqual(self.log.call_count, 2)
        self.assertEqual(list(Encounter.objects.values_list("source_id", flat=True)), ["valid"])
        self.assertEqual(self.bearings(), [56])

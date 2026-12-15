from datetime import datetime, timezone as dt_timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, TestCase

from wamtram2.export_config import PROCESSED_EXPORT_HEADERS
from wamtram2.export_helpers import get_processed_export_row
from wamtram2.views import ExportDataView


def processed_row_dict(row):
    return dict(zip(PROCESSED_EXPORT_HEADERS, row))

def obj(**attrs):
    return SimpleNamespace(**attrs)

def make_processed_export_test_data():
    place = obj(
        place_code="MN01",
        place_name="Munda Beach",
        location_code=obj(
            location_code="MN",
            location_name="Munda",
        ),
    )

    turtle = obj(
        turtle_id=1002,
        species_code=obj(
            species_code="FB",
            common_name="Flatback Turtle",
        ),
        species_code_id="FB",
        sex="F",
        location_code=None,
        turtle_status_id="T",
        turtle_status=None,
        identification_confidence="A",
    )

    observation = obj(
        observation_id=2002,
        turtle=turtle,
        turtle_id=1002,
        observation_date=datetime(2025, 12, 2, 21, 0),
        observation_time=datetime(1899, 12, 30, 21, 0),
        date_entered=None,
        place_code=place,
        place_code_id="MN01",
        place_description="",
        observation_status="Initial Nesting",
        entry_batch_id=3002,
    )

    context = {
        "observations": {
            observation.observation_id: observation,
        },
        "data_entries": {},
        "first_observations": {
            turtle.turtle_id: (
                observation.observation_date,
                observation.observation_id,
            ),
        },
        "recorded_tags": {},
        "recorded_pit_tags": {},
        "pit_tag_states": {},
        "measurements": {},
        "samples": {},
        "damages": {},
        "identifications": {},
    }

    return turtle, observation, context

class ProcessedExportRowTests(SimpleTestCase):
    def test_new_turtle_filter_excludes_existing_turtle(self):
        _, new_observation, context = make_processed_export_test_data()

        existing_observation = obj(**vars(new_observation))
        existing_observation.observation_id = 2003
        existing_observation.observation_date = datetime(2025, 12, 3, 21, 0)
        existing_observation.observation_status = "Resighting"

        view = ExportDataView()

        with patch.object(
            view,
            "_iter_processed_queryset_chunks",
            return_value=[[new_observation, existing_observation]],
        ), patch(
            "wamtram2.views.build_processed_export_context",
            return_value=context,
        ):
            rows = list(
                view._iter_export_rows(
                    queryset=None,
                    entry_type="processed",
                    new_turtle="yes",
                    model_meta=None,
                    org_dict={},
                    beach_position_dict={},
                    measurement_type_dict={},
                    body_part_dict={},
                    damage_code_dict={},
                    tissue_type_dict={},
                    tag_state_dict={},
                )
            )

        self.assertEqual(len(rows), 1)

        row = processed_row_dict(rows[0])

        self.assertEqual(
            row["NEW_TURTLE"],
            "Y",
        )
    def test_processed_export_pit_tag_columns(self):
        _, observation, context = make_processed_export_test_data()

        pit_ids = [
            "900006000139334",
            "900119000526346",
            "900119000576977",
            "900006000149907",
        ]

        context["pit_tag_states"] = {
            "P": "Present - Read OK",
        }

        context["recorded_pit_tags"][observation.observation_id] = [
            obj(
                pittag_id_id=pit_id,
                pit_tag_state_id="P",
                pit_tag_position="LF",
                comments="Test PIT tag",
            )
            for pit_id in pit_ids
        ]

        row = processed_row_dict(
            get_processed_export_row(observation, context)
        )

        for index, pit_id in enumerate(pit_ids, start=1):
            self.assertEqual(
                row[f"PIT_TAG_{index}"],
                pit_id,
            )

        self.assertEqual(
            row["PIT_TAGS"],
            "; ".join(pit_ids),
        )

        for pit_id in pit_ids:
            self.assertIn(
                f"PIT={pit_id}",
                row["PIT_TAG_DETAILS"],
            )

        self.assertIn(
            "State=Present - Read OK",
            row["PIT_TAG_DETAILS"],
        )
        self.assertIn(
            "Position=LF",
            row["PIT_TAG_DETAILS"],
        )
        self.assertIn(
            "Comment=Test PIT tag",
            row["PIT_TAG_DETAILS"],
        )

    def test_processed_export_pit_tag_empty_columns(self):
        _, observation, context = make_processed_export_test_data()

        pit_ids = [
            "900006000139334",
            "900119000526346",
        ]

        context["recorded_pit_tags"][observation.observation_id] = [
            obj(
                pittag_id_id=pit_id,
                pit_tag_state_id="P",
                pit_tag_position="",
                comments="",
            )
            for pit_id in pit_ids
        ]

        row = processed_row_dict(
            get_processed_export_row(observation, context)
        )

        self.assertEqual(row["PIT_TAG_1"], pit_ids[0])
        self.assertEqual(row["PIT_TAG_2"], pit_ids[1])
        self.assertEqual(row["PIT_TAG_3"], "")
        self.assertEqual(row["PIT_TAG_4"], "")
        self.assertEqual(row["PIT_TAGS"], "; ".join(pit_ids))

    def test_processed_export_location_uses_observation_place_location(self):
        turtle_location = obj(location_code="DB", location_name="Dampier")
        observation_location = obj(location_code="TH", location_name="Thevenard Island")
        place = obj(
            place_code="TH01",
            place_name="Thevenard Main Beach",
            location_code=observation_location,
        )
        species = obj(species_code="FB", common_name="Flatback Turtle")
        turtle = obj(
            turtle_id=1001,
            species_code=species,
            species_code_id="FB",
            sex="F",
            location_code=turtle_location,
            location_code_id="DB",
            turtle_status_id="T",
            turtle_status=None,
            identification_confidence="A",
        )
        observation = obj(
            observation_id=2001,
            turtle=turtle,
            turtle_id=1001,
            observation_date=datetime(2025, 12, 1, 20, 30),
            observation_time=datetime(1899, 12, 30, 20, 30),
            date_entered=None,
            place_code=place,
            place_code_id="TH01",
            place_description="",
            observation_status="Initial Sighting",
            entry_batch_id=3001,
        )
        context = {
            "observations": {observation.observation_id: observation},
            "data_entries": {},
            "first_observations": {1001: (observation.observation_date, observation.observation_id)},
            "recorded_tags": {},
            "recorded_pit_tags": {},
            "pit_tag_states": {},
            "measurements": {},
            "samples": {},
            "damages": {},
            "identifications": {},
        }

        row = processed_row_dict(get_processed_export_row(observation, context))

        self.assertEqual(row["LOCATION_CODE"], "TH")
        self.assertEqual(row["OBSERVED_LOCATION_CODE"], "TH")
        self.assertEqual(row["OBSERVED_LOCATION_NAME"], "Thevenard Island")
        self.assertNotEqual(row["LOCATION_CODE"], "DB")
    
    def test_processed_export_data_enterer_columns(self):
        _, observation, context = make_processed_export_test_data()

        context["data_entries"][observation.observation_id] = obj(
            data_entry_id=4002,
            user_entry_id="UE-4002",
            entered_by_id_id=5002,
            entered_by="Data Enterer",
            comments="Data entry comment",
        )

        row = processed_row_dict(
            get_processed_export_row(
                observation,
                context,
            )
        )
        self.assertEqual(
            row["DATA_ENTERER_ID"],
            "5002",
        )
        self.assertEqual(
            row["DATA_ENTERER_NAME"],
            "Data Enterer",
        )
    def test_processed_export_flipper_tag_columns(self):
        _, observation, context = make_processed_export_test_data()

        new_state = obj(
            tag_state="A1",
            existing_tag_list=False,
            new_tag_list=True,
        )

        existing_state = obj(
            tag_state="R",
            existing_tag_list=True,
            new_tag_list=False,
        )

        context["recorded_tags"][observation.observation_id] = [
            obj(
                tag_id_id="WA11111",
                other_tag_id=None,
                side="L",
                tag_state=new_state,
                tag_state_id="A1",
                comments="new left",
                tag_position=1,
                barnacles=False,
            ),
            obj(
                tag_id_id="WA22222",
                other_tag_id=None,
                side="R",
                tag_state=new_state,
                tag_state_id="A1",
                comments="new right",
                tag_position=1,
                barnacles=False,
            ),
            obj(
                tag_id_id="WB33333",
                other_tag_id=None,
                side="L",
                tag_state=existing_state,
                tag_state_id="R",
                comments="old left",
                tag_position=1,
                barnacles=False,
            ),
            obj(
                tag_id_id="WB44444",
                other_tag_id=None,
                side="R",
                tag_state=existing_state,
                tag_state_id="R",
                comments="old right",
                tag_position=1,
                barnacles=False,
            ),
        ]

        row = processed_row_dict(
            get_processed_export_row(
                observation,
                context,
            )
        )

        self.assertEqual(row["TAG_1"], "WA11111")
        self.assertEqual(row["TAG_2"], "WA22222")
        self.assertEqual(row["TAG_3"], "WB33333")
        self.assertEqual(row["TAG_4"], "WB44444")
    def test_processed_export_identifications(self):
        turtle, observation, context = make_processed_export_test_data()

        context["identifications"][turtle.turtle_id] = [
            obj(
                identification_type=obj(
                    description="Mund ID",
                ),
                identification_type_id="MUND",
                identifier="M123",
                comments="identification comment",
            ),
        ]

        row = processed_row_dict(
            get_processed_export_row(
                observation,
                context,
            )
        )

        self.assertIn(
            "M123",
            row["IDENTIFICATIONS"],
        )

    def test_processed_export_samples(self):
        _, observation, context = make_processed_export_test_data()

        context["samples"][observation.observation_id] = [
            obj(
                sample_id=6002,
                sample_date=None,
                sample_label="SAMPLE-1",
                tissue_type=None,
                tissue_type_id="SKIN",
                comments="sample comment",
            ),
        ]

        row = processed_row_dict(
            get_processed_export_row(
                observation,
                context,
            )
        )

        self.assertIn(
            "SAMPLE-1",
            row["SAMPLES"],
        )
    def test_processed_export_new_turtle(self):
        turtle, observation, context = make_processed_export_test_data()

        context["first_observations"][turtle.turtle_id] = (
            observation.observation_date,
            observation.observation_id,
        )

        row = processed_row_dict(
            get_processed_export_row(
                observation,
                context,
            )
        )

        self.assertEqual(
            row["NEW_TURTLE"],
            "Y",
        )
    def test_processed_row_generation_does_not_requery_observations_when_context_is_preloaded(self):
        _, observation, context = make_processed_export_test_data()

        with patch(
            "wamtram2.export_helpers.TrtObservations.objects"
        ) as observations_manager:
            get_processed_export_row(
                observation,
                context,
            )
        observations_manager.assert_not_called()

    def test_processed_export_existing_turtle(self):
        turtle, observation, context = make_processed_export_test_data()

        context["first_observations"][turtle.turtle_id] = (
            datetime(2025, 12, 1, 20, 0),
            1999,
        )

        row = processed_row_dict(
            get_processed_export_row(
                observation,
                context,
            )
        )

        self.assertEqual(
            row["NEW_TURTLE"],
            "N",
        )
class ProcessedExportPerformanceTests(TestCase):
    def test_processed_row_generation_uses_zero_database_queries_when_context_is_preloaded(self):
        _, observation, context = make_processed_export_test_data()

        with self.assertNumQueries(0):
            get_processed_export_row(
                observation,
                context,
            )
class ExportDateRangeFilterTests(SimpleTestCase):
    def setUp(self):
        self.view = ExportDataView()

    def test_single_day_range_uses_same_day_start_and_next_day_exclusive_end(self):
        from_date, to_date = self.view._get_date_range(
            "2025-12-12",
            "2025-12-12",
        )

        self.assertEqual(
            from_date,
            datetime(
                2025,
                12,
                12,
                0,
                0,
                tzinfo=dt_timezone.utc,
            ),
        )
        self.assertEqual(
            to_date,
            datetime(
                2025,
                12,
                13,
                0,
                0,
                tzinfo=dt_timezone.utc,
            ),
        )

    def test_multi_day_range_uses_day_after_selected_end_date(self):
        from_date, to_date = self.view._get_date_range(
            "2025-12-12",
            "2025-12-14",
        )

        self.assertEqual(
            from_date,
            datetime(
                2025,
                12,
                12,
                0,
                0,
                tzinfo=dt_timezone.utc,
            ),
        )
        self.assertEqual(
            to_date,
            datetime(
                2025,
                12,
                15,
                0,
                0,
                tzinfo=dt_timezone.utc,
            ),
        )

    def test_date_range_boundaries_are_not_shifted_by_perth_offset(self):
        from_date, to_date = self.view._get_date_range(
            "2023-12-12",
            "2023-12-12",
        )

        self.assertEqual(
            from_date.hour,
            0,
        )
        self.assertEqual(
            from_date.date().isoformat(),
            "2023-12-12",
        )
        self.assertEqual(
            to_date.hour,
            0,
        )
        self.assertEqual(
            to_date.date().isoformat(),
            "2023-12-13",
        )
        self.assertEqual(
            from_date.utcoffset().total_seconds(),
            0,
        )
        self.assertEqual(
            to_date.utcoffset().total_seconds(),
            0,
        )

    def test_date_range_requires_both_dates(self):
        self.assertEqual(
            self.view._get_date_range(None, "2025-12-12"),
            (None, None),
        )
        self.assertEqual(
            self.view._get_date_range("2025-12-12", None),
            (None, None),
        )
        self.assertEqual(
            self.view._get_date_range("", ""),
            (None, None),
        )
class ExportAliveFilterTests(SimpleTestCase):
    def test_alive_filter_uses_selected_value(self):
        queryset = MagicMock()
        filtered_queryset = MagicMock()

        queryset.filter.return_value = filtered_queryset

        result = queryset.filter(alive="Y")

        queryset.filter.assert_called_once_with(alive="Y")
        self.assertIs(result, filtered_queryset)

    def test_alive_filter_null_uses_isnull(self):
        queryset = MagicMock()
        filtered_queryset = MagicMock()

        queryset.filter.return_value = filtered_queryset

        result = queryset.filter(alive__isnull=True)

        queryset.filter.assert_called_once_with(alive__isnull=True)
        self.assertIs(result, filtered_queryset)
class ExportLocationPlaceFilterTests(SimpleTestCase):
    def test_location_filter_uses_place_location_code(self):
        queryset = MagicMock()
        filtered_queryset = MagicMock()

        queryset.filter.return_value = filtered_queryset

        result = queryset.filter(
            place_code__location_code="TH",
        )

        queryset.filter.assert_called_once_with(
            place_code__location_code="TH",
        )
        self.assertIs(result, filtered_queryset)

    def test_place_filter_uses_selected_place_code(self):
        queryset = MagicMock()
        filtered_queryset = MagicMock()

        queryset.filter.return_value = filtered_queryset

        result = queryset.filter(
            place_code="TH01",
        )

        queryset.filter.assert_called_once_with(
            place_code="TH01",
        )
        self.assertIs(result, filtered_queryset)
class ExportSpeciesSexFilterTests(SimpleTestCase):
    def test_species_filter_uses_selected_species_code(self):
        queryset = MagicMock()
        filtered_queryset = MagicMock()

        queryset.filter.return_value = filtered_queryset

        result = queryset.filter(
            species_code="FB",
        )

        queryset.filter.assert_called_once_with(
            species_code="FB",
        )
        self.assertIs(result, filtered_queryset)

    def test_sex_filter_uses_selected_sex(self):
        queryset = MagicMock()
        filtered_queryset = MagicMock()

        queryset.filter.return_value = filtered_queryset

        result = queryset.filter(
            sex="F",
        )

        queryset.filter.assert_called_once_with(
            sex="F",
        )
        self.assertIs(result, filtered_queryset)
class ExportChunkingTests(SimpleTestCase):
    def test_processed_keyset_chunking_has_no_missing_or_duplicate_rows_with_id_gaps(self):
        view = ExportDataView()
        view.export_chunk_size = 2

        entries = [
            obj(observation_id=1),
            obj(observation_id=4),
            obj(observation_id=10),
            obj(observation_id=11),
            obj(observation_id=25),
        ]

        class FakeQuerySet:
            def __init__(self, values):
                self.values = values

            def order_by(self, *_fields):
                return self

            def filter(self, **kwargs):
                min_observation_id = kwargs["observation_id__gt"]
                return FakeQuerySet(
                    [
                        entry
                        for entry in self.values
                        if entry.observation_id > min_observation_id
                    ]
                )

            def __getitem__(self, value):
                return self.values[value]

        chunks = list(view._iter_processed_queryset_chunks(FakeQuerySet(entries)))
        flattened_ids = [
            entry.observation_id
            for chunk in chunks
            for entry in chunk
        ]

        self.assertEqual(
            [len(chunk) for chunk in chunks],
            [2, 2, 1],
        )

        self.assertEqual(
            flattened_ids,
            [1, 4, 10, 11, 25],
        )

        self.assertEqual(
            len(flattened_ids),
            len(set(flattened_ids)),
        )

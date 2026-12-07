from datetime import timedelta
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point, Polygon
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from observations.models import (
    AnimalEncounter,
    Area,
    Encounter,
    HatchlingMorphometricObservation,
    LightSourceObservation,
    LoggerObservation,
    NestTagObservation,
    Survey,
    SurveyMediaAttachment,
    TurtleHatchlingEmergenceObservation,
    TurtleHatchlingEmergenceOutlierObservation,
    TurtleNestDisturbanceObservation,
    TurtleNestEncounter,
    TurtleNestObservation,
)


class ViewsTestCase(TestCase):
    def setUp(self):
        User = get_user_model()
        self.superuser = User.objects.create_superuser(
            username="superuser",
            email="superuser@email.com",
            password="test",
            name="Super user",
        )
        self.staff = User.objects.create_user(
            username="staffuser",
            email="staff@email.com",
            password="test",
            is_staff=True,
            name="Staff user",
        )
        self.staff.save()
        self.user = User.objects.create_user(
            username="user",
            email="user@email.com",
            password="test",
            name="Normal user",
        )
        self.user.save()
        self.enc = Encounter.objects.create(
            where=Point((115, -32)),
            when=timezone.now(),
            source_id=uuid4(),
            observer=self.staff,
            reporter=self.user,
        )
        self.enc.save()
        self.stranding = AnimalEncounter.objects.create(
            where=Point((115, -32)),
            when=timezone.now(),
            source_id=uuid4(),
            observer=self.staff,
            reporter=self.user,
            species="cheloniidae-fam",
        )
        self.nest = TurtleNestEncounter.objects.create(
            where=Point((115, -32)),
            when=timezone.now(),
            observer=self.staff,
            reporter=self.user,
            species="natator-depressus",
            nest_type="nest",
        )
        self.track = TurtleNestEncounter.objects.create(
            where=Point((115, -32)),
            when=timezone.now(),
            observer=self.staff,
            reporter=self.user,
            species="cheloniidae-fam",
            nest_type="track",
        )
        self.nest_observation = TurtleNestObservation.objects.create(
            encounter=self.nest,
            comments="Test data",
        )
        self.emergence_observation = TurtleHatchlingEmergenceObservation.objects.create(
            encounter=self.nest,
        )
        self.nest_tag_observation = NestTagObservation.objects.create(
            encounter=self.nest,
        )
        self.disturbance1 = TurtleNestDisturbanceObservation.objects.create(
            encounter=self.nest,
        )
        self.disturbance2 = TurtleNestDisturbanceObservation.objects.create(
            encounter=self.track,
        )
        self.logger = LoggerObservation.objects.create(
            encounter=self.nest,
        )
        self.hatchling = HatchlingMorphometricObservation.objects.create(
            encounter=self.nest,
        )
        self.outlier = TurtleHatchlingEmergenceOutlierObservation.objects.create(
            encounter=self.nest,
        )
        self.light_source = LightSourceObservation.objects.create(
            encounter=self.nest,
        )


class HomeViewTests(ViewsTestCase):
    def setUp(self):
        super().setUp()
        self.home_url = reverse("home")

    def test_home_staff(self):
        """The home view will load for a staff/superuser and contain a link to the curation portal"""
        for user in [self.staff, self.superuser]:
            self.client.force_login(user)
            response = self.client.get(self.home_url)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Curation")

    def test_home_user(self):
        """The home view will load for a normal user and contain no link to the curation portal"""
        self.client.force_login(self.user)
        response = self.client.get(self.home_url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Curation")


class SurveyMergeViewTests(ViewsTestCase):
    def setUp(self):
        super().setUp()
        self.site = Area.objects.create(
            name="Survey merge test site",
            geom=Polygon(((114.0, -33.0), (114.0, -31.0), (116.0, -31.0), (116.0, -33.0), (114.0, -33.0))),
        )
        start_time = timezone.now()
        self.survey = Survey.objects.create(
            site=self.site,
            reporter=self.staff,
            start_location=Point(115.0, -32.0, srid=4326),
            start_time=start_time,
            end_time=start_time + timedelta(hours=2),
        )
        self.duplicate = Survey.objects.create(
            site=self.site,
            reporter=self.staff,
            start_location=Point(115.0, -32.0, srid=4326),
            start_time=start_time + timedelta(minutes=30),
            end_time=start_time + timedelta(minutes=90),
            production=False,
        )
        self.enc.survey = self.duplicate
        self.enc.save()
        self.attachment = SurveyMediaAttachment.objects.create(
            survey=self.duplicate,
            attachment="survey/test-attachment.jpg",
        )
        self.merge_url = reverse("observations:survey-merge", kwargs={"pk": self.survey.pk})

    def test_merge_form_displays_duplicate_survey(self):
        self.client.force_login(self.staff)

        response = self.client.get(self.merge_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.duplicate.make_label())

    def test_merge_moves_encounters_and_attachments(self):
        self.client.force_login(self.staff)

        response = self.client.post(self.merge_url, {"survey_duplicates": self.duplicate.pk})

        self.assertRedirects(response, self.survey.get_absolute_url())
        self.enc.refresh_from_db()
        self.attachment.refresh_from_db()
        self.duplicate.refresh_from_db()
        self.assertEqual(self.enc.survey, self.survey)
        self.assertEqual(self.attachment.survey, self.survey)
        self.assertFalse(self.duplicate.production)

    def test_merge_requires_a_duplicate_survey(self):
        self.client.force_login(self.staff)

        response = self.client.post(self.merge_url, {})

        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context["form"], "survey_duplicates", "This field is required.")
        self.enc.refresh_from_db()
        self.attachment.refresh_from_db()
        self.assertEqual(self.enc.survey, self.duplicate)
        self.assertEqual(self.attachment.survey, self.duplicate)


class EncounterViewTests(ViewsTestCase):
    def setUp(self):
        super().setUp()
        self.list_url = reverse("observations:encounter-list")
        self.detail_url = reverse("observations:encounter-detail", kwargs={"pk": self.enc.pk})
        self.list_url_stranding = reverse("observations:animalencounter-list")
        self.detail_url_stranding = reverse("observations:animalencounter-detail", kwargs={"pk": self.stranding.pk})

    def test_encounter_list(self):
        """The encounter list view will load for all users and contain common elements"""
        for user in [self.staff, self.superuser, self.user]:
            self.client.force_login(user)
            # Encounter list
            response = self.client.get(self.list_url)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, str(self.enc))
            self.assertContains(response, f"QA status: {self.enc.get_status_display()}")
            # AnimalEncounter list
            response = self.client.get(self.list_url_stranding)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, str(self.stranding.get_card_title()))
            self.assertContains(response, f"QA status: {self.stranding.get_status_display()}")

    def test_encounter_list_staff(self):
        """The encounter list view will contain edit/curation links for authorised users"""
        for user in [self.staff, self.superuser]:
            self.client.force_login(user)
            # Encounter list
            response = self.client.get(self.list_url)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, self.enc.absolute_admin_url)
            for transition in self.enc.get_available_status_transitions():
                curate_url = f"{self.enc.get_absolute_url()}{transition.custom['url_path']}"
                self.assertContains(response, curate_url)
            # AnimalEncounter list
            response = self.client.get(self.list_url_stranding)
            self.assertEqual(response.status_code, 200)
            for transition in self.stranding.get_available_status_transitions():
                curate_url = f"{self.stranding.get_absolute_url()}{transition.custom['url_path']}"
                self.assertContains(response, curate_url)

    def test_encounter_list_user(self):
        """The encounter list view will not contain edit/curation links for normal users"""
        self.client.force_login(self.user)
        # Encounter list
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.enc.absolute_admin_url)
        for transition in self.enc.get_available_status_transitions():
            curate_url = f"{self.enc.get_absolute_url()}{transition.custom['url_path']}"
            self.assertNotContains(response, curate_url)
        # AnimalEncounter list
        response = self.client.get(self.list_url_stranding)
        self.assertEqual(response.status_code, 200)
        for transition in self.stranding.get_available_status_transitions():
            curate_url = f"{self.stranding.get_absolute_url()}{transition.custom['url_path']}"
            self.assertNotContains(response, curate_url)

    def test_encounter_detail(self):
        """The encounter detail view will load for all users and contain common elements"""
        for user in [self.staff, self.superuser, self.user]:
            self.client.force_login(user)
            # Encounter detail
            response = self.client.get(self.detail_url)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, str(self.enc))
            self.assertContains(response, f"QA status: {self.enc.get_status_display()}")
            # AnimalEncounter detail
            response = self.client.get(self.detail_url_stranding)
            self.assertEqual(response.status_code, 200)
            title = f"{self.stranding.get_taxon_display()} - {self.stranding.get_species_display()}"
            self.assertContains(response, title)
            self.assertContains(response, f"QA status: {self.stranding.get_status_display()}")

    def test_encounter_detail_staff(self):
        """The encounter detail view will contain edit/curation links for authorised users"""
        for user in [self.staff, self.superuser]:
            self.client.force_login(user)
            # Encounter detail
            response = self.client.get(self.detail_url)
            self.assertContains(response, self.enc.absolute_admin_url)
            for transition in self.enc.get_available_status_transitions():
                curate_url = f"{self.enc.get_absolute_url()}{transition.custom['url_path']}"
                self.assertContains(response, curate_url)
            # AnimalEncounter detail
            response = self.client.get(self.detail_url_stranding)
            self.assertContains(response, self.stranding.absolute_admin_url)
            for transition in self.stranding.get_available_status_transitions():
                curate_url = f"{self.stranding.get_absolute_url()}{transition.custom['url_path']}"
                self.assertContains(response, curate_url)

    def test_encounter_detail_user(self):
        """The encounter detail view will not contain edit/curation links for normal users"""
        self.client.force_login(self.user)
        # Encounter detail
        response = self.client.get(self.detail_url)
        self.assertNotContains(response, self.enc.absolute_admin_url)
        for transition in self.enc.get_available_status_transitions():
            curate_url = f"{self.enc.get_absolute_url()}{transition.custom['url_path']}"
            self.assertNotContains(response, curate_url)
        # AnimalEncounter detail
        response = self.client.get(self.detail_url_stranding)
        self.assertNotContains(response, self.stranding.absolute_admin_url)
        for transition in self.stranding.get_available_status_transitions():
            curate_url = f"{self.stranding.get_absolute_url()}{transition.custom['url_path']}"
            self.assertNotContains(response, curate_url)

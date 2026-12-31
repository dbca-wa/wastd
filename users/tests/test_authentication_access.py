from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import resolve, reverse

from users.middleware import ModuleAccessMiddleware, get_current_audit_request
from users.models import User


# The usual test settings omit this middleware. Enable the real gate only for
# the HTTP access tests, leaving the existing view-test assumptions untouched.
ACCESS_MIDDLEWARE = [
    *[item for item in settings.MIDDLEWARE if item != "users.middleware.ModuleAccessMiddleware"],
    "users.middleware.ModuleAccessMiddleware",
]


class ModuleAccessPolicyTests(SimpleTestCase):
    """Use real URL resolution and real user flags without touching any database."""

    exclusive_routes = (
        ("wamtram2:home", None, "can_access_tagging"),
        ("wamtram2:export_data", None, "can_access_tagging"),
        ("marine_mammal_incidents:incident_list", None, "can_access_marine_wildlife"),
        ("observations:animalencounter-list", None, "can_access_marine_wildlife"),
        ("map", None, "can_access_marine_wildlife"),
        ("strandings_geojson", None, "can_access_marine_wildlife"),
        ("observations:turtlenestencounter-list", None, "can_access_tracks_nests"),
        ("observations:linetransectencounter-detail", {"pk": 1}, "can_access_tracks_nests"),
        ("observations:tracktallyobservation-list", None, "can_access_tracks_nests"),
    )
    shared_routes = ("observations:encounter-list", "observations:survey-list")
    flags = ("can_access_tagging", "can_access_marine_wildlife", "can_access_tracks_nests")

    def setUp(self):
        self.factory = RequestFactory()
        self.middleware = ModuleAccessMiddleware(lambda request: HttpResponse("OK"))

    def request(self, name, user, kwargs=None, query=""):
        url = reverse(name, kwargs=kwargs)
        request = self.factory.get(url + query)
        request.user = user
        request.resolver_match = resolve(url)
        return request

    def gate(self, name, user, kwargs=None):
        request = self.request(name, user, kwargs)
        match = request.resolver_match
        return self.middleware.process_view(request, match.func, match.args, match.kwargs)

    def test_module_access_is_denied_by_default_and_requires_matching_flag(self):
        for name, kwargs, required in self.exclusive_routes:
            with self.subTest(route=name, flag="none"):
                with self.assertRaises(PermissionDenied):
                    self.gate(name, User(), kwargs)
            for flag in self.flags:
                user = User(**{flag: True})
                with self.subTest(route=name, flag=flag):
                    if flag == required:
                        self.assertIsNone(self.gate(name, user, kwargs))
                    else:
                        with self.assertRaises(PermissionDenied):
                            self.gate(name, user, kwargs)

    def test_shared_routes_allow_either_tracks_or_marine_access(self):
        for name in self.shared_routes:
            for flag in ("can_access_tracks_nests", "can_access_marine_wildlife"):
                with self.subTest(route=name, flag=flag):
                    self.assertIsNone(self.gate(name, User(**{flag: True})))
            for user in (User(), User(can_access_tagging=True)):
                with self.subTest(route=name, tagging=user.can_access_tagging):
                    with self.assertRaises(PermissionDenied):
                        self.gate(name, user)

    def test_staff_and_superuser_can_access_all_representative_modules(self):
        for user in (User(is_staff=True), User(is_superuser=True)):
            for name, kwargs, _ in self.exclusive_routes:
                with self.subTest(route=name, staff=user.is_staff):
                    self.assertIsNone(self.gate(name, user, kwargs))
            for name in self.shared_routes:
                with self.subTest(route=name, staff=user.is_staff):
                    self.assertIsNone(self.gate(name, user))

    def test_anonymous_module_request_redirects_to_login_with_original_query(self):
        request = self.request("observations:encounter-list", AnonymousUser(), query="?page=2")
        match = request.resolver_match
        response = self.middleware.process_view(request, match.func, match.args, match.kwargs)
        self.assertEqual(response.status_code, 302)
        target = urlsplit(response["Location"])
        self.assertEqual(target.path, reverse("login"))
        self.assertEqual(parse_qs(target.query)["next"], [request.get_full_path()])

    def test_public_routes_are_not_intercepted_by_module_gate(self):
        for name in ("home", "login", "privacy_notice"):
            with self.subTest(route=name):
                self.assertIsNone(self.gate(name, AnonymousUser()))

    def test_audit_request_context_is_cleared_after_success_and_exception(self):
        request = self.request("home", User())
        self.assertIsNone(get_current_audit_request())

        def success(current):
            self.assertIs(get_current_audit_request(), current)
            return HttpResponse("OK")

        self.assertEqual(ModuleAccessMiddleware(success)(request).status_code, 200)
        self.assertIsNone(get_current_audit_request())

        def failure(current):
            self.assertIs(get_current_audit_request(), current)
            raise RuntimeError("synthetic failure")

        with self.assertRaisesRegex(RuntimeError, "synthetic failure"):
            ModuleAccessMiddleware(failure)(request)
        self.assertIsNone(get_current_audit_request())


@override_settings(MIDDLEWARE=ACCESS_MIDDLEWARE)
class AuthenticationAndAccessTests(TestCase):
    """Exercise the actual login/logout URLs and denial before protected views."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="access-regression", password="test-only-password")
        cls.inactive_user = User.objects.create_user(
            username="inactive-regression", password="test-only-password", is_active=False
        )

    def test_login_creates_session_and_logout_clears_session(self):
        response = self.client.post(reverse("login"), {"username": self.user.username, "password": "test-only-password"})
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)
        self.assertEqual(self.client.session[SESSION_KEY], str(self.user.pk))

        response = self.client.post(reverse("logout"))
        self.assertIn(response.status_code, (200, 302))
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertRedirects(
            self.client.get(reverse("observations:encounter-list")),
            reverse("login") + "?next=" + reverse("observations:encounter-list"),
            fetch_redirect_response=False,
        )

    def test_invalid_password_does_not_create_session(self):
        response = self.client.post(reverse("login"), {"username": self.user.username, "password": "incorrect"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_inactive_user_cannot_log_in(self):
        response = self.client.post(
            reverse("login"), {"username": self.inactive_user.username, "password": "test-only-password"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_authenticated_user_without_module_access_gets_http_403(self):
        self.client.force_login(self.user)
        for name in ("wamtram2:home", "marine_mammal_incidents:incident_list", "observations:turtlenestencounter-list"):
            with self.subTest(route=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    def test_anonymous_user_redirects_before_protected_view(self):
        url = reverse("wamtram2:home")
        response = self.client.get(url)
        self.assertRedirects(response, reverse("login") + "?next=" + url, fetch_redirect_response=False)

from django.contrib import admin
from django.test import SimpleTestCase

from apps.ifc_validation.admin import ValidationRequestAdmin
from apps.ifc_validation_models.models import ValidationRequest


class ValidationRequestAdminLookupTests(SimpleTestCase):

    def setUp(self):
        self.model_admin = ValidationRequestAdmin(ValidationRequest, admin.site)

    def test_allows_exact_authoring_tool_filter_used_by_count_link(self):
        self.assertTrue(
            self.model_admin.lookup_allowed("model__produced_by__exact", "1")
        )

    def test_rejects_other_undeclared_authoring_tool_lookups(self):
        self.assertFalse(
            self.model_admin.lookup_allowed("model__produced_by__startswith", "1")
        )

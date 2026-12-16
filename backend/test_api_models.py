"""Model-list checks run beside explicit requests and never submit test generations."""

import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import ai_provider
import api_models
from api_credit_rates import estimate_charge
from api_credits import CreditLedger, observe
from archive import Archive
import main
from source import ArchiveError
from test_ai_provider import EVIDENCE, FakeResponse, MOCK_AUTH_VALUE
from test_api_credits import IMAGE, TEXT


LISTING = {"data": [
    {"id": "gpt-6.2-astra", "created": 999}, {"id": "gpt-6.3-astra", "created": 1},
    {"id": "gpt-6.3-astra-2026-12-10"}, {"id": "gpt-6.2-sol"},
    {"id": "gpt-image-2.5-flare", "shutdown_date": "2099-01-01"},
    {"id": "gpt-image-2.6-flare"}, {"id": "gpt-image-2.6-sunburst"},
    {"id": "gpt-image-1.5", "shutdown_date": "2000-01-01"},
    {"id": "tts-1"}, {"id": "gpt-6-cyber"}, {"id": "gpt-6.4-audio"},
    {"id": "custom:private"}, {"id": "<script>"}, {},
]}


class ModelCatalogueTests(unittest.TestCase):
    def test_matching_series_and_retirement_use_semantics_not_creation_time(self):
        listing = api_models.parse_listing(LISTING)
        menu = api_models.catalogue(listing)
        self.assertEqual([row["id"] for row in menu["text"] if row["latest"]], ["gpt-6.3-astra", "gpt-6.2-sol"])
        self.assertEqual(len(menu["text"]), 4)
        self.assertEqual(len(menu["image"]), 3)
        self.assertNotIn("private", json.dumps(menu))
        self.assertIsNone(api_models.notice("text", "gpt-6.2-sol", listing, menu))
        self.assertIsNone(api_models.notice("text", "gpt-6.3-astra", listing, menu))
        title, message, severity = api_models.notice("image", "gpt-image-2.5-flare", listing, menu)
        self.assertIn("2099-01-01", message)
        self.assertIn("gpt-image-2.6-flare", message)
        self.assertNotIn("sunburst", message)
        self.assertEqual(severity, "warning")
        self.assertIn("$30 out", message)
        self.assertIn("did not list", api_models.notice("text", "unknown", listing, menu)[1])
        self.assertIn("$8 in / $40 out", menu["text"][0]["rates"])
        self.assertEqual(estimate_charge("responses", "gpt-6.3-astra-2026-12-10",
                                         {"usage": {"input_tokens": 1000, "output_tokens": 500}}), 28_000_000_000)

    def test_future_versions_have_no_fabricated_price_and_null_overrides_fallback(self):
        listing = api_models.parse_listing({"data": [
            {"id": "gpt-6.9-sol"}, {"id": "gpt-6.10-sol"}, {"id": "gpt-4.1-mini", "shutdown_date": None},
        ]})
        menu = api_models.catalogue(listing)
        self.assertEqual(menu["text"][0]["id"], "gpt-6.10-sol")
        self.assertIn("Rates unavailable", api_models.notice("text", "gpt-6.9-sol", listing, menu)[1])
        self.assertIsNone(listing["gpt-4.1-mini"])
        self.assertNotIn("owner", json.dumps(menu))


@patch("ai_provider._api_key", return_value=MOCK_AUTH_VALUE)
class ModelSessionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.archive = Archive(self.path)
        self.calls = []

    def transport(self, request, *, timeout):
        self.calls.append(request)
        if request.method == "GET":
            self.assertEqual(request.full_url, "https://api.openai.com/v1/models")
            self.assertIsNone(request.data)
            self.assertEqual(timeout, 4)
            self.assertEqual(request.get_header("Authorization"), "Bearer " + MOCK_AUTH_VALUE)
            return FakeResponse(LISTING)
        return FakeResponse(TEXT if request.full_url.endswith("/responses") else IMAGE)

    def test_first_hosted_text_and_first_image_have_independent_checks(self, _key):
        checks = api_models.ModelChecks(["text", "image"])
        ledger = CreditLedger(self.path)
        ledger.save({"amountUsd": "2.00"})
        with checks.active(), observe(ledger):
            with self.assertRaises(ai_provider.AIProviderError):
                ai_provider.generate_artwork("", model="gpt-image-2.5-flare", transport=self.transport)
            self.assertFalse(self.calls)
            for _ in range(2):
                ai_provider.generate_narrative(EVIDENCE, model="gpt-6.2-astra", transport=self.transport)
            self.assertEqual(checks.checked, ["text"])
            ai_provider.generate_artwork("World", model="gpt-image-2.5-flare", references=[(b"abc", "image/png")],
                                         transport=self.transport)
            ai_provider.generate_artwork("World", model="gpt-image-2.5-flare", transport=self.transport)
        self.assertEqual([req.method for req in self.calls], ["GET", "POST", "POST", "GET", "POST", "POST"])
        self.assertEqual(json.loads(self.calls[1].data)["model"], "gpt-6.2-astra")
        self.assertTrue(self.calls[4].full_url.endswith("images/edits"))
        self.assertEqual(checks.checked, ["text", "image"])
        self.assertEqual(len(checks.notices), 2)
        self.assertEqual(ledger.summary()["spentUsd"], "0.1431")
        self.assertEqual(ledger.summary()["unknownCount"], 0)

    def test_explicit_refresh_is_metadata_only_and_does_not_consume_the_automatic_checks(self, _key):
        checks = api_models.ModelChecks(["text", "image"])
        with checks.active(), patch("ai_provider.build_opener") as opener:
            opener.return_value.open.side_effect = self.transport
            self.assertTrue(self.archive.refreshModels({})["account"])
            self.assertFalse(checks.checked)
            self.assertFalse(self.archive.file.exists())
            self.assertFalse(CreditLedger(self.path).path.exists())
            ai_provider.generate_narrative(EVIDENCE, model="gpt-6.3-astra")
        self.assertEqual([req.method for req in self.calls], ["GET", "GET", "POST"])
        self.assertEqual(json.loads(self.calls[-1].data)["reasoning"], {"effort": "low"})

    def test_unavailable_catalogue_one_attempt_and_no_key_disclosure(self, _key):
        checks = api_models.ModelChecks(["text", "image"])
        with checks.active(), patch("ai_provider.list_models", side_effect=TimeoutError(MOCK_AUTH_VALUE)) as listing:
            for _ in range(2):
                ai_provider.generate_narrative(EVIDENCE, model="gpt-6.3-astra", transport=self.transport)
        self.assertEqual(listing.call_count, 1)
        self.assertEqual(checks.checked, ["text"])
        self.assertNotIn(MOCK_AUTH_VALUE, json.dumps(checks.notices))
        self.assertEqual(len(self.calls), 2)

    def test_worker_returns_flags_and_records_one_notice_even_when_generation_fails(self, _key):
        def failed_generation(_archive, _request):
            ai_provider.generate_narrative(EVIDENCE, model="gpt-6.2-astra", transport=self.transport)
            raise ArchiveError("synthetic_error", "Simulated storage failure")

        with self.archive.connect(write=True):
            pass
        args = ["main", "generateDossier", "--data-dir", str(self.path), "--check-model", "text",
                "--check-model", "image"]
        for _ in range(2):
            output = io.BytesIO()
            with patch.object(Archive, "generateDossier", failed_generation), patch.object(main.sys, "argv", args), \
                    patch.object(main, "read_request", return_value={}), patch.object(main.sys, "stdout") as stdout:
                stdout.buffer = output
                main.run()
            result = json.loads(output.getvalue())
            self.assertFalse(result["ok"])
            self.assertEqual(result["modelChecks"]["checked"], ["text"])
            self.assertNotIn(MOCK_AUTH_VALUE, json.dumps(result))
        items = self.archive.notifications({})["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["action"]["focus"], "ai")
        self.assertIn("gpt-6.3-astra", items[0]["message"])

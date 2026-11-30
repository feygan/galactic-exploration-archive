"""Credit estimates use measured hosted usage and track ambiguous requests."""

import base64
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from ai_provider import AIProviderError, generate_artwork, generate_narrative
from api_credit_rates import estimate_charge
from api_credits import CreditLedger, observe
from source import ArchiveError
from test_ai_provider import EVIDENCE, FakeTransport, PNG, MOCK_AUTH_VALUE, SURVEY_SECTIONS


TEXT = {
    "model": "gpt-5.4-2026-03-05",
    "service_tier": "default",
    "usage": {
        "input_tokens": 1000,
        "output_tokens": 500,
        "input_tokens_details": {"cached_tokens": 200},
        "output_tokens_details": {"reasoning_tokens": 100},
    },
    "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(SURVEY_SECTIONS)}]}],
}
IMAGE = {
    "usage": {"input_tokens": 400, "output_tokens": 2000,
              "input_tokens_details": {"text_tokens": 400, "image_tokens": 0}},
    "data": [{"b64_json": base64.b64encode(PNG).decode("ascii")}],
}


class PriceTests(unittest.TestCase):
    def test_stored_rates_match_usage_and_response_model(self):
        self.assertEqual(estimate_charge("responses", "another-model", TEXT), 9_550_000_000)
        self.assertEqual(estimate_charge("images/generations", "gpt-image-2.5-flare", IMAGE), 62_000_000_000)
        self.assertIsNone(estimate_charge("responses", "another-model", {**TEXT, "model": "unpriced"}))
        self.assertIsNone(estimate_charge("responses", "gpt-5.4", {**TEXT, "service_tier": "scale"}))

    def test_cache_write_retention_and_long_context_use_measured_counts(self):
        text = {"model": "gpt-6.2-sol", "service_tier": "default", "usage": {
            "input_tokens": 300_000,
            "output_tokens": 1000,
            "input_tokens_details": {
                "cached_tokens": 80_000,
                "cache_write_tokens": 40_000,
                "cache_write_tokens_details": {"ttl_30m_tokens": 30_000, "ttl_12h_tokens": 10_000},
            },
        }}
        self.assertEqual(estimate_charge("responses", text["model"], text), 1_001_000_000_000)
        self.assertEqual(estimate_charge("responses", text["model"], {**text, "service_tier": "priority"}), 2_002_000_000_000)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.ledger = CreditLedger(directory.name)
        env = patch.dict(os.environ, {"OPENAI_API_KEY": MOCK_AUTH_VALUE})
        env.start()
        self.addCleanup(env.stop)

    def test_editing_balance_restarts_totals_and_negative_is_preserved(self):
        self.assertIsNone(self.ledger.summary()["remainingUsd"])
        with observe(self.ledger):
            generate_narrative(EVIDENCE, model="gpt-5.4", transport=FakeTransport(TEXT))
        self.assertFalse(self.ledger.path.exists())
        self.ledger.save({"amountUsd": "0"})
        with observe(self.ledger):
            generate_narrative(EVIDENCE, model="gpt-5.4", transport=FakeTransport(TEXT))
        self.assertEqual(self.ledger.summary()["remainingUsd"], "-0.00955")
        result = self.ledger.save({"amountUsd": "-0.02"})
        self.assertEqual(result["remainingUsd"], "-0.02")
        self.assertEqual(result["spentUsd"], "0.00")
        for invalid in (True, 14.25, "1e3", "20.001", "", "9" * 100):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ArchiveError, "Enter an amount"):
                self.ledger.save({"amountUsd": invalid})
        self.assertEqual(self.ledger.summary(), result)

    def test_reports_art_and_unusable_responses_share_one_ledger(self):
        self.ledger.save({"amountUsd": "25.50"})
        with observe(self.ledger):
            generate_narrative(EVIDENCE, model="gpt-5.4", transport=FakeTransport(TEXT))
            generate_artwork("Planet", model="gpt-image-2.5-flare", transport=FakeTransport(IMAGE))
            with self.assertRaisesRegex(AIProviderError, "did not finish"):
                generate_narrative(EVIDENCE, model="gpt-5.4", transport=FakeTransport({**TEXT, "status": "incomplete"}))
            # The response was delivered but its usage or price is unknown.
            generate_narrative(EVIDENCE, model="gpt-5.4", transport=FakeTransport({**TEXT, "usage": None}))
        result = CreditLedger(self.ledger.path.parent).summary()
        self.assertEqual(result["startingUsd"], "25.50")
        self.assertEqual(result["remainingUsd"], "25.4189")
        self.assertEqual(result["spentUsd"], "0.0811")
        self.assertEqual(result["unknownCount"], 1)
        self.assertEqual(result["pendingCount"], 0)
        self.assertEqual(result["lastStatus"], "unknown")
        self.assertNotIn(MOCK_AUTH_VALUE.encode(), self.ledger.path.read_bytes())

    def test_http_rejection_timeout_and_returned_error_usage(self):
        self.ledger.save({"amountUsd": "3"})

        def rejection(request, timeout):
            raise HTTPError(request.full_url, 429, "", {}, io.BytesIO(b"{}"))

        def error_with_usage(request, timeout):
            reply = FakeTransport(TEXT)(request, timeout=timeout)
            raise HTTPError(request.full_url, 500, "", {}, reply)

        def timeout(request, timeout):
            raise TimeoutError

        with observe(self.ledger):
            for transport in (rejection, error_with_usage, timeout):
                with self.assertRaises(AIProviderError):
                    generate_narrative(EVIDENCE, model="gpt-5.4", transport=transport)
        result = self.ledger.summary()
        self.assertEqual(result["spentUsd"], "0.00955")
        self.assertEqual(result["unknownCount"], 1)
        self.assertEqual(result["pendingCount"], 0)
        self.assertEqual(result["lastStatus"], "unknown")

    def test_overlapping_estimates_do_not_double_debit_or_get_lost(self):
        self.ledger.save({"amountUsd": "10"})
        barrier = Barrier(3)

        def account(_):
            attempt = self.ledger.start(30)
            barrier.wait(timeout=10)
            for _ in range(2):
                self.ledger.finish(attempt, "responses", "gpt-5.4", TEXT, None)

        with ThreadPoolExecutor(3) as workers:
            list(workers.map(account, range(3)))
        self.assertEqual(self.ledger.summary()["spentUsd"], "0.02865")

        pending = self.ledger.start(30)
        self.assertEqual(self.ledger.summary()["pendingCount"], 1)
        new_balance = self.ledger.save({"amountUsd": "8"})
        self.assertEqual(new_balance["unknownCount"], 1)
        self.ledger.finish(pending, "responses", "gpt-5.4", TEXT, None)
        self.assertEqual(self.ledger.summary()["remainingUsd"], "8.00")
        with patch("api_credits.time", return_value=1000):
            stale = self.ledger.start(0)
        self.assertEqual(self.ledger.summary()["unknownCount"], 2)
        self.assertIsNotNone(stale)
        self.assertEqual(self.ledger.save({"amountUsd": "7"})["unknownCount"], 0)

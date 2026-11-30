"""Provider contract tests with a fake API key and no network access."""

import base64
import io
import json
import os
from urllib.error import HTTPError, URLError
import unittest
from unittest.mock import patch

from ai_provider import AIProviderError, generate_artwork, generate_narrative, provider_status


SECRET = "fake-key-for-provider-test"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aOXsAAAAASUVORK5CYII="
)
EVIDENCE = {
    "system": {"name": "Local\nSystem", "systemId": 12},
    "star": {"spectralType": "G2 V", "effectiveTemperatureK": 5600, "rawDatabaseString": "hidden"},
    "body": {
        "name": "Quiet Moon",
        "bodyClass": 2,
        "surveyed": True,
        "radiusKm": 1050,
        "surfaceTemperatureC": -55,
        "atmospherePressureAtm": 0,
        "atmosphere": {
            "pressureAtm": 0,
            "gases": [
                {"name": "Nitrogen", "percentage": 80, "frozenOut": False, "hidden": "omit"},
            ],
        },
        "ruins": {"description": "Surface ruins", "remainingRecoverySites": 3, "unseenRaceId": 402},
        "constructs": [
            {"status": "dormant", "researchField": "hidden", "constructTypeCode": 12},
            {"status": "active", "researchField": "Power", "researchBonusMultiplier": 0.1},
        ],
        "minerals": [{"name": "Hidden", "amount": 900}],
        "notes": "Private body note",
        "xKm": 10,
    },
    "gameDate": "2254-09-21",
    "databasePath": "C:\\private.db",
    "notes": "Private archive note",
    "token": "other-credential",
}


class FakeResponse(io.BytesIO):
    def __init__(self, body):
        super().__init__(json.dumps(body).encode("utf-8"))
        self.headers = {"x-request-id": "req_fixture"}


class FakeTransport:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def __call__(self, request, *, timeout):
        self.calls.append((request, timeout))
        return FakeResponse(self.result)

    @property
    def payload(self):
        request, _ = self.calls[0]
        return json.loads(request.data)


def text_transport():
    return FakeTransport({
        "id": "resp_fixture",
        "model": "configured-text-snapshot",
        "status": "completed",
        "output": [
            {"type": "reasoning"},
            {"type": "message", "content": [
                {"type": "output_text", "text": "A dry, cold moon."},
                {"type": "output_text", "text": "Surface deposits require follow-up."},
            ]},
        ],
    })


class ProviderTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ, {"OPENAI_API_KEY": SECRET})
        environment.start()
        self.addCleanup(environment.stop)

    def test_responses_request_minimises_evidence_and_keeps_metadata(self):
        transport = text_transport()
        result = generate_narrative(EVIDENCE, model="configured-text", transport=transport)
        request, timeout = transport.calls[0]
        self.assertEqual(request.full_url, "https://api.openai.com/v1/responses")
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.get_header("Authorization"), f"Bearer {SECRET}")
        self.assertEqual(timeout, 60)
        self.assertFalse(transport.payload["store"])
        self.assertNotIn("tools", transport.payload)
        self.assertNotIn("reasoning", transport.payload)
        self.assertEqual(transport.payload["max_output_tokens"], 768)
        facts = json.loads(transport.payload["input"])
        self.assertEqual(facts, {
            "system": {"name": "Local System"},
            "star": {"spectralType": "G2 V", "effectiveTemperatureK": 5600},
            "body": {
                "name": "Quiet Moon",
                "bodyClass": 2,
                "surveyed": True,
                "radiusKm": 1050,
                "surfaceTemperatureC": -55,
                "atmospherePressureAtm": 0,
                "atmosphere": {
                    "pressureAtm": 0,
                    "gases": [{"name": "Nitrogen", "percentage": 80, "frozenOut": False}],
                },
                "ruins": {"description": "Surface ruins", "remainingRecoverySites": 3},
                "constructs": [
                    {"status": "dormant"},
                    {"status": "active", "researchField": "Power", "researchBonusMultiplier": 0.1},
                ],
            },
            "gameDate": "2254-09-21",
        })
        self.assertEqual(result, {
            "text": "A dry, cold moon.\n\nSurface deposits require follow-up.",
            "model": "configured-text-snapshot",
            "provider": "openai",
            "request_id": "req_fixture",
            "response_id": "resp_fixture",
        })

    def test_selected_reasoning_models_get_room_to_finish_the_note(self):
        for model in ("gpt-6.2-astra", "gpt-6.2-sol", "gpt-6-sol", "gpt-6.2-astra-2026-11-23"):
            with self.subTest(model=model):
                transport = text_transport()
                result = generate_narrative(EVIDENCE, model=model, transport=transport)
                self.assertEqual(transport.payload["model"], model)
                self.assertEqual(transport.payload["reasoning"], {"effort": "low"})
                self.assertEqual(transport.payload["max_output_tokens"], 4096)
                self.assertIn("A dry, cold moon.", result["text"])

    def test_unsurveyed_body_never_passes_ruins_or_construct_information(self):
        transport = text_transport()
        evidence = {"system": EVIDENCE["system"], "body": {**EVIDENCE["body"], "surveyed": False}}
        generate_narrative(evidence, model="configured-text", transport=transport)
        facts = json.loads(transport.payload["input"])
        self.assertEqual(facts["body"]["radiusKm"], 1050)
        self.assertIs(facts["body"]["surveyed"], False)
        self.assertNotIn("ruins", facts["body"])
        self.assertNotIn("constructs", facts["body"])

    def test_artwork_sends_only_the_chosen_prompt_and_returns_image_bytes(self):
        transport = FakeTransport({"data": [{"b64_json": base64.b64encode(PNG).decode("ascii")}], "quality": "high"})
        result = generate_artwork(
            "A quiet moon", model="configured-image", size="1536x1024", quality="auto", transport=transport,
        )
        request, timeout = transport.calls[0]
        self.assertEqual(request.full_url, "https://api.openai.com/v1/images/generations")
        self.assertEqual(timeout, 180)
        self.assertEqual(transport.payload, {
            "model": "configured-image",
            "prompt": "A quiet moon",
            "size": "1536x1024",
            "quality": "auto",
            "output_format": "png",
            "n": 1,
        })
        self.assertEqual(result["image_bytes"], PNG)
        self.assertEqual(result["mime_type"], "image/png")
        self.assertEqual(result["request_id"], "req_fixture")
        self.assertEqual((result["width"], result["height"]), (1, 1))
        self.assertEqual((result["size"], result["requested_size"]), ("1x1", "1536x1024"))
        self.assertEqual((result["quality"], result["requested_quality"]), ("high", "auto"))

    def test_missing_key_and_model_stop_before_network(self):
        transport = text_transport()
        self.assertTrue(provider_status()["configured"])
        self.assertNotIn(SECRET, json.dumps(provider_status()))
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            self.assertFalse(provider_status()["configured"])
            with self.assertRaises(AIProviderError) as missing_key:
                generate_narrative(EVIDENCE, model="configured-text", transport=transport)
        self.assertEqual(missing_key.exception.code, "ai_key_missing")
        with self.assertRaises(AIProviderError) as missing_model:
            generate_narrative(EVIDENCE, model="", transport=transport)
        self.assertEqual(missing_model.exception.code, "ai_model_missing")
        self.assertEqual(transport.calls, [])

    def test_provider_errors_are_safe_and_never_retried(self):
        for error, code in (
            (HTTPError("https://api.openai.com/v1/responses", 429, SECRET, {}, None), "ai_rate_limited"),
            (HTTPError("https://api.openai.com/v1/responses", 401, SECRET, {}, None), "ai_access_denied"),
            (URLError(TimeoutError(SECRET)), "ai_timeout"),
            (URLError(SECRET), "ai_network_error"),
        ):
            with self.subTest(code=code):
                calls = []

                def fail(request, *, timeout):
                    calls.append(request)
                    raise error

                with self.assertRaises(AIProviderError) as failure:
                    generate_narrative(EVIDENCE, model="configured-text", transport=fail)
                self.assertEqual(len(calls), 1)
                self.assertEqual(failure.exception.code, code)
                self.assertNotIn(SECRET, str(failure.exception))

    def test_declined_or_incomplete_text_cannot_be_returned_as_a_report(self):
        for body, code in (
            ({"status": "incomplete"}, "ai_response_incomplete"),
            ({"output": [{"type": "message", "content": [{"type": "refusal", "refusal": SECRET}]}]},
             "ai_response_declined"),
        ):
            with self.subTest(code=code):
                with self.assertRaises(AIProviderError) as failure:
                    generate_narrative(EVIDENCE, model="configured-text", transport=FakeTransport(body))
                self.assertEqual(failure.exception.code, code)
                self.assertNotIn(SECRET, str(failure.exception))

    def test_artwork_rejects_corrupt_or_url_only_payloads(self):
        for image in ({"url": "https://example.test/private"}, {"b64_json": "!!!"}, {"b64_json": "c3VycHJpc2U="}):
            with self.subTest(image=image):
                with self.assertRaises(AIProviderError) as failure:
                    generate_artwork("Quiet moon", model="configured-image", transport=FakeTransport({"data": [image]}))
                self.assertEqual(failure.exception.code, "ai_response_invalid")


if __name__ == "__main__":
    unittest.main()

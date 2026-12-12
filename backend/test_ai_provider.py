"""Provider contract tests using synthetic records and a mock transport."""

import base64
import io
import json
import math
import os
import struct
from urllib.error import HTTPError, URLError
import unittest
from unittest.mock import patch
import zlib

from ai_provider import AIProviderError, generate_artwork, generate_event_narrative, generate_narrative, provider_status


MOCK_AUTH_VALUE = "FIXTURE"
def png_chunk(kind, data):
    content = kind + data
    return struct.pack(">I", len(data)) + content + struct.pack(">I", zlib.crc32(content))


PNG = (
    b"\x89PNG\r\n\x1a\n"
    + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    + png_chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00"))
    + png_chunk(b"IEND", b"")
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
        "notes": "Synthetic body note",
        "xKm": 10,
    },
    "gameDate": "2184-04-20",
    "databasePath": "scratch/synthetic-survey.sqlite",
    "notes": "Synthetic archive note",
    "token": "FIXTURE EXCLUDED FIELD",
}
MEDICAL_RETIREMENT = {
    "title": "Medical retirement", "kind": "commander-health", "source": "save-log", "template": "military",
    "commanderName": "Rear Admiral Inés Ferrer", "healthOutcome": "forced-retirement",
}
SURVEY_SECTIONS = {
    "overview": ["A cold moon with a bright field of ice."],
    "environment": ["Thermal exposures change across the limb."],
    "investigation": ["Compare temperatures around the edge of the illuminated region."],
    "operations": ["A night-side pass would give a second temperature profile."],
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
                {"type": "output_text", "text": json.dumps(SURVEY_SECTIONS)},
            ]},
        ],
    })


class ProviderTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ, {"OPENAI_API_KEY": MOCK_AUTH_VALUE})
        environment.start()
        self.addCleanup(environment.stop)

    def test_responses_request_minimises_evidence_and_keeps_metadata(self):
        transport = text_transport()
        result = generate_narrative(EVIDENCE, model="configured-text", transport=transport)
        request, timeout = transport.calls[0]
        self.assertEqual(request.full_url, "https://api.openai.com/v1/responses")
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.get_header("Authorization"), f"Bearer {MOCK_AUTH_VALUE}")
        self.assertEqual(timeout, 60)
        self.assertFalse(transport.payload["store"])
        self.assertNotIn("tools", transport.payload)
        self.assertNotIn("reasoning", transport.payload)
        self.assertEqual(transport.payload["max_output_tokens"], 3200)
        facts = json.loads(transport.payload["input"])
        self.assertEqual(facts, {
            "system": {"name": "Local System"},
            "star": {"spectralType": "G2 V", "effectiveTemperatureK": 5600},
            "body": {
                "name": "Quiet Moon",
                "bodyClass": 2,
                "isMoon": True,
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
            "gameDate": "2184-04-20",
        })
        self.assertEqual(result, {
            "sections": SURVEY_SECTIONS,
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
                self.assertEqual(result["sections"], SURVEY_SECTIONS)

    def test_survey_narrative_sends_geometry_resurvey_context_and_giant_reference_limits(self):
        transport = text_transport()
        evidence = EVIDENCE | {
            "system": {"name": "Fixture Binary", "ageGyr": 6.1},
            "star": {"name": "Star B", "spectralType": "M4V", "luminositySolar": 0.006},
            "body": {
                "name": "Fixture Giant", "bodyClass": 1, "bodyType": "Superjovian", "bodyTypeId": 5,
                "orbitalDistance": 0.3, "orbitalDistanceUnit": "AU", "eccentricity": 0.1,
                "orbitalPeriodHours": 2900.5, "rotationHours": 2900.5, "tidallyLocked": True,
                "axialTiltDegrees": 0, "magneticFieldEarth": 62, "gravityEarth": 18.5,
                "surfaceTemperatureC": -141.25, "baseTemperatureC": -140.15,
                "dominantTerrain": "Barren", "hydrospherePercent": 0, "hydrosphereType": "None",
                "atmospherePressureAtm": 0, "surveyed": True,
                "atmosphere": {"pressureAtm": 0, "gases": [
                    {"name": "Hydrogen", "percentage": 75, "partialPressureAtm": 0},
                ]},
            },
            "mode": "resurvey",
            "observations": {"gaseousBody": True, "stellarFluxEarth": 0.065, "unauthorised": "discard"},
            "companions": [{"name": "Star A", "spectralType": "M3V", "luminositySolar": 0.012, "xKm": 5}],
            "baseline": {"nativeStatus": "undetermined", "initialDate": "2180-03-02", "rawDatabaseId": 99,
                         "ecologicalBaseline": {"uncertainty": "solvent phase unestablished", "introductions": ["discard"]}},
            "comparison": ["Mean temperature shifted 1.1 degrees.", {"extraFixtureField": "discard"}],
            "fieldBriefs": [{"title": "Orbital context", "paragraphs": ["Repeat each sector at two phases."],
                            "extraFixtureField": "discard"}],
        }
        result = generate_narrative(evidence, model="configured-text", transport=transport)
        facts = json.loads(transport.payload["input"])
        self.assertEqual(result["sections"], SURVEY_SECTIONS)
        self.assertEqual(facts["system"]["ageGyr"], 6.1)
        self.assertIs(facts["body"]["gaseousBody"], True)
        self.assertEqual(facts["body"]["modelledMeanTemperatureC"], -141.25)
        self.assertEqual(facts["body"]["modelledGravityEarth"], 18.5)
        self.assertEqual(facts["body"]["axialTiltDegrees"], 0)
        self.assertIs(facts["body"]["tidallyLocked"], True)
        self.assertFalse({"surfaceTemperatureC", "gravityEarth", "dominantTerrain", "hydrospherePercent",
                          "hydrosphereType", "atmospherePressureAtm"} & facts["body"].keys())
        self.assertEqual(facts["body"]["atmosphere"], {"gases": [{"name": "Hydrogen", "percentage": 75}]})
        self.assertTrue(math.isclose(facts["orbitalEstimates"]["periapsis"], 0.27))
        self.assertTrue(math.isclose(facts["orbitalEstimates"]["apoapsis"], 0.33))
        self.assertAlmostEqual(facts["orbitalEstimates"]["hostFluxPeriapsisToApoapsisRatio"], 1.494, places=3)
        self.assertEqual(facts["companions"], [{"name": "Star A", "spectralType": "M3V", "luminositySolar": 0.012}])
        self.assertEqual(facts["biosphereAssessment"], {"nativeStatus": "undetermined", "initialDate": "2180-03-02",
                                                       "uncertainty": "solvent phase unestablished"})
        self.assertEqual(facts["fieldBriefs"], [{"title": "Orbital context",
                                               "paragraphs": ["Repeat each sector at two phases."]}])
        self.assertEqual(facts["comparison"], ["Mean temperature shifted 1.1 degrees."])
        self.assertNotIn("discard", json.dumps(facts))
        self.assertIn("A moon's distance to its parent", transport.payload["instructions"])

    def test_naturalist_journal_uses_the_saved_community_only(self):
        organism = {"name": "Frost sail", "role": "Producer", "size": "16 m",
                    "appearance": "pleated leaves", "behaviour": "It follows the current."}
        profile = {"chemistry": "Methane", "habitat": "under the ice", "complexity": "Established food webs",
                   "organisms": [organism | {"private": "excluded fixture"}], "private": "excluded fixture"}
        baseline = {"nativeStatus": "native-life", "ecologicalBaseline": {"biosphere": profile}}
        note = "The frost sail folded along the ribs as the current reversed."
        transport = FakeTransport({"output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(SURVEY_SECTIONS | {"naturalistNote": note})}]}]})
        result = generate_narrative(EVIDENCE | {"baseline": baseline}, model="configured-text", transport=transport)
        facts = json.loads(transport.payload["input"])
        self.assertEqual(facts["biosphereAssessment"]["archiveEcology"]["organisms"], [organism])
        self.assertNotIn("excluded fixture", transport.payload["input"])
        self.assertEqual(result["naturalistNote"], note)

    def test_survey_rejects_missing_or_malformed_sections(self):
        for result in ({"overview": ["Only an introduction."]},
                       SURVEY_SECTIONS | {"operations": "An unstructured paragraph."},
                       SURVEY_SECTIONS | {"operations": ["   "]},
                       SURVEY_SECTIONS | {"operations": ["First.", "Second.", "Third."]},
                       SURVEY_SECTIONS | {"headline": ["Unexpected."]}):
            with self.subTest(result=result):
                transport = FakeTransport({"output": [{"type": "message", "content": [
                    {"type": "output_text", "text": json.dumps(result)},
                ]}]})
                with self.assertRaises(AIProviderError) as failure:
                    generate_narrative(EVIDENCE, model="configured-text", transport=transport)
                self.assertEqual(failure.exception.code, "ai_response_invalid")

    def test_medical_retirement_accepts_plain_paragraphs_without_losing_the_incident(self):
        opening = "A severe medical problem forced Rear Admiral Inés Ferrer to retire."
        detail = "Ferrer was serving as academy commandant at the time."
        incident = {"action": "Ferrer tried to fix her gaze on the sight, but the two marks kept drifting apart.",
                    "resolution": "She set the sight down and accepted medical retirement."}
        for value, expected in ((opening, [opening]), (opening + "\n\n" + detail, [opening, detail]),
                                ([opening, detail], [opening, detail])):
            with self.subTest(value=value):
                transport = FakeTransport({"status": "completed", "id": "resp_retirement",
                    "output": [{"type": "message", "content": [{"type": "output_text",
                        "text": json.dumps({"account": value, "incident": incident}, ensure_ascii=False)}]}]})
                result = generate_event_narrative(MEDICAL_RETIREMENT, model="gpt-6.2-astra", transport=transport)
                self.assertEqual(result["account"], expected)
                self.assertEqual(result["vignette"], [incident["action"] + " " + incident["resolution"]])
                self.assertEqual(result["response_id"], "resp_retirement")
                self.assertEqual(len(transport.calls), 1)

    def test_event_requests_a_strict_schema_with_separate_facts_and_nullable_incident(self):
        transport = FakeTransport({"status": "completed", "output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps({"account": ["The admiral retired."], "incident": None})}
        ]}]})
        result = generate_event_narrative(MEDICAL_RETIREMENT, model="gpt-6.2-astra", transport=transport)
        fmt = transport.payload["text"]["format"]
        self.assertEqual(fmt["type"], "json_schema")
        self.assertIs(fmt["strict"], True)
        schema = fmt["schema"]
        self.assertFalse(schema["additionalProperties"])
        self.assertSetEqual(set(schema["required"]), {"account", "incident"})
        account = schema["properties"]["account"]
        self.assertEqual((account["type"], account["items"]["type"]), ("array", "string"))
        incident = schema["properties"]["incident"]
        branches = incident.get("anyOf", [incident])
        types = {kind for branch in branches for kind in (
            branch["type"] if isinstance(branch["type"], list) else [branch["type"]])}
        self.assertEqual(types, {"object", "null"})
        fields = next(branch for branch in branches if "properties" in branch)
        self.assertFalse(fields["additionalProperties"])
        self.assertSetEqual(set(fields["required"]), {"action", "resolution"})
        self.assertIsNone(result["vignette"])
        self.assertEqual(len(transport.calls), 1)

    def test_event_reads_fragmented_final_json_after_model_commentary(self):
        resolution = "Ferrer accepted medical retirement."
        final = json.dumps({"account": ["Ferrer left service."], "incident": {"action": "", "resolution": resolution}})
        split = final.index("left")
        transport = FakeTransport({"status": "completed", "output": [
            {"type": "message", "phase": "commentary", "content": [
                {"type": "output_text", "text": "Preparing the event account."},
            ]},
            {"type": "message", "phase": "final_answer", "content": [
                {"type": "output_text", "text": final[:split]}, {"type": "output_text", "text": final[split:]},
            ]},
        ]})
        result = generate_event_narrative(MEDICAL_RETIREMENT, model="gpt-6.2-astra", transport=transport)
        self.assertEqual(result["account"], ["Ferrer left service."])
        self.assertEqual(result["vignette"], [resolution])
        self.assertEqual(len(transport.calls), 1)

    def test_event_recovers_only_usable_fields_of_a_completed_reply(self):
        resolution = "Ferrer accepted medical retirement."
        incident = {"action": "", "resolution": resolution}
        for text, expected_scene in (
            ("Unexpected free prose.", None),
            ('{"account": ["Unfinished str', None),
            (json.dumps({"account": {"unrelated": "Do not copy this"}, "incident": incident}), [resolution]),
            (json.dumps({"incident": incident}), [resolution]),
        ):
            with self.subTest(text=text):
                transport = FakeTransport({"status": "completed", "output": [{"type": "message", "content": [
                    {"type": "output_text", "text": text},
                ]}]})
                result = generate_event_narrative(MEDICAL_RETIREMENT, model="configured-text", transport=transport)
                self.assertEqual(result["account"], [])
                self.assertEqual(result["vignette"], expected_scene)
                self.assertNotIn("text", transport.payload)
                self.assertEqual(len(transport.calls), 1)

    def test_event_rejects_refusal_and_incomplete_response_even_with_usable_looking_text(self):
        valid = {"type": "output_text", "text": json.dumps({"account": ["Ferrer retired."], "incident": None})}
        for status, content, details, code in (
            ("incomplete", [valid], {"incomplete_details": {"reason": "max_output_tokens"}}, "ai_response_incomplete"),
            ("completed", [valid, {"type": "refusal", "refusal": "fixture"}], {}, "ai_response_declined"),
        ):
            with self.subTest(status=status):
                transport = FakeTransport({"status": status, **details, "output": [{"type": "message", "content": content}]})
                with self.assertRaises(AIProviderError) as failure:
                    generate_event_narrative(MEDICAL_RETIREMENT, model="gpt-6.2-astra", transport=transport)
                self.assertEqual(failure.exception.code, code)
                self.assertEqual(len(transport.calls), 1)

    def test_event_incident_ends_at_its_resolution_with_no_aftermath_field(self):
        evidence = {"title": "Medical retirement", "kind": "commander-health", "source": "save-log",
                    "template": "military", "commanderName": "Ellis Vale", "healthOutcome": "forced-retirement"}
        account = ["Ellis Vale retired on medical grounds."]
        action = "Ellis Vale braced a hand on the desk as the tremor returned."
        resolution = "The surgeon ruled out further duty, and Vale accepted medical retirement."
        incident = {"action": action, "resolution": resolution}
        for fields, expected in [
            ({"incident": incident | {"aftermath": "The next shift unpacked its stationery."}}, [action + " " + resolution]),
            ({"incident": {"action": "", "resolution": resolution}}, [resolution]),
            ({"reconstruction": [action, resolution]}, None),
            ({"reconstruction": [resolution]}, [resolution]),
            ({"incident": {"action": action, "resolution": resolution + " Her staff cleared out the office."}}, None),
            ({"incident": {"action": action}}, None),
            ({"incident": {"action": action * 20, "resolution": resolution}}, None),
            ({"incident": None}, None),
            ({"reconstruction": [action, "Later that afternoon, a colleague caught the ferry."]}, None),
        ]:
            with self.subTest(fields=fields):
                transport = FakeTransport({"output": [{"type": "message", "content": [
                    {"type": "output_text", "text": json.dumps({"account": account, **fields})},
                ]}]})
                reply = generate_event_narrative(evidence, model="configured-text", transport=transport)
                self.assertEqual(reply["account"], account)
                self.assertEqual(reply["vignette"], expected)
                self.assertEqual(len(transport.calls), 1)
                self.assertIn("end with the person leaving service", transport.payload["instructions"])
                self.assertNotIn("for the living", transport.payload["instructions"])

    def test_fatal_event_stops_at_death_even_when_old_model_appends_text_in_same_paragraph(self):
        evidence = {"title": "Fatal accident", "kind": "commander-health", "source": "save-log",
                    "template": "military", "commanderName": "Scientist Ellis Vale", "healthOutcome": "death"}
        incident = "A shower of loose glass struck Vale on the landing. Vale died before the medic reached the stair."
        tail = "A colleague spent the afternoon checking the absent scientist’s figures."
        for field in ({"incident": {"action": incident, "resolution": tail}},
                      {"reconstruction": [incident + " " + tail]}, {"reconstruction": [incident, tail]}):
            with self.subTest(field=field):
                transport = FakeTransport({"output": [{"type": "message", "content": [
                    {"type": "output_text", "text": json.dumps({"account": ["Vale died in an accident."], **field})},
                ]}]})
                reply = generate_event_narrative(evidence, model="configured-text", transport=transport)
                self.assertEqual(reply["vignette"], [incident])
                self.assertEqual(len(transport.calls), 1)
        for ambiguous in (["Vale collapsed beside the stair. The medics could not revive the scientist.", tail],
                          ["The door on the capsule marked as dead refused to budge.", tail],
                          ["The witness remembered the rumour: “I heard something. Vale died this morning. Is that true?”", tail],
                          ["The observer knelt beside their colleague. She died there.", tail]):
            transport = FakeTransport({"output": [{"type": "message", "content": [
                {"type": "output_text", "text": json.dumps({"account": ["Vale died in an accident."],
                                                           "reconstruction": ambiguous})},
            ]}]})
            reply = generate_event_narrative(evidence, model="configured-text", transport=transport)
            self.assertIsNone(reply["vignette"])
            self.assertTrue(reply["account"])

    def test_survey_accepts_a_separate_multi_paragraph_reconstruction(self):
        scene = ["Mara stopped the orbital scan after an incomplete reference frame.",
                 "She fought to keep the receiver slot for a replacement scan.",
                 "The next watch changed its pointing schedule after the repeat."]
        result = SURVEY_SECTIONS | {"reconstruction": scene}
        transport = FakeTransport({"output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(result)},
        ]}]})
        response = generate_narrative(EVIDENCE, model="configured-text", transport=transport)
        self.assertEqual(response["sections"], SURVEY_SECTIONS)
        self.assertEqual(response["reconstruction"], scene)
        self.assertNotIn("Mara", transport.payload["input"])
        self.assertEqual(len(transport.calls), 1)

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
        self.assertNotIn(MOCK_AUTH_VALUE, json.dumps(provider_status()))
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
            (HTTPError("https://api.openai.com/v1/responses", 429, MOCK_AUTH_VALUE, {}, None), "ai_rate_limited"),
            (HTTPError("https://api.openai.com/v1/responses", 401, MOCK_AUTH_VALUE, {}, None), "ai_access_denied"),
            (URLError(TimeoutError(MOCK_AUTH_VALUE)), "ai_timeout"),
            (URLError(MOCK_AUTH_VALUE), "ai_network_error"),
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
                self.assertNotIn(MOCK_AUTH_VALUE, str(failure.exception))

    def test_declined_or_incomplete_text_cannot_be_returned_as_a_report(self):
        for body, code in (
            ({"status": "incomplete"}, "ai_response_incomplete"),
            ({"output": [{"type": "message", "content": [{"type": "refusal", "refusal": MOCK_AUTH_VALUE}]}]},
             "ai_response_declined"),
        ):
            with self.subTest(code=code):
                with self.assertRaises(AIProviderError) as failure:
                    generate_narrative(EVIDENCE, model="configured-text", transport=FakeTransport(body))
                self.assertEqual(failure.exception.code, code)
                self.assertNotIn(MOCK_AUTH_VALUE, str(failure.exception))

    def test_artwork_rejects_corrupt_or_url_only_payloads(self):
        for image in ({"url": "https://example.test/fixture.png"}, {"b64_json": "!!!"}, {"b64_json": base64.b64encode(b"synthetic non-image bytes").decode("ascii")}):
            with self.subTest(image=image):
                with self.assertRaises(AIProviderError) as failure:
                    generate_artwork("Quiet moon", model="configured-image", transport=FakeTransport({"data": [image]}))
                self.assertEqual(failure.exception.code, "ai_response_invalid")


if __name__ == "__main__":
    unittest.main()

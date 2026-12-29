import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator


class TelemetryPayloadTest(unittest.TestCase):
    def test_registered_domains(self):
        schema = json.loads((Path(__file__).parent / "../.agents/skills/telemetry-analyst/resources/telemetry_envelope.schema.json").read_bytes())
        Draft202012Validator.check_schema(schema)
        validate = Draft202012Validator(schema).is_valid
        event = dict(
            schema_version="1.0.0", event_id="00000000-0000-4000-8000-000000000001",
            session_id="s_12345678", player_hash="anon_session:s_12345678", event_seq=0,
            session_mono_ms=1, client_ts_ms=123, build_sha="a123", platform="android",
            ruleset_rev="1", consent_tier="strictly_necessary", source_trust="c2s_unattested", priority=1,
        )
        self.assertTrue(validate(dict(event, event_name="session.resume", payload={})))
        for name, spec in schema["$defs"].items():
            with self.subTest(name=name):
                payload = {}
                for key in spec["required"]:
                    field = spec["properties"][key]
                    value = {"array": [], "string": "ok", "integer": 1, "number": 40}[field["type"]]
                    payload[key] = field.get("enum", [value])[0]
                self.assertTrue(validate(dict(event, event_name=name, payload=payload)))
                self.assertFalse(validate(dict(event, event_name=name, payload={})))


if __name__ == "__main__":
    unittest.main()

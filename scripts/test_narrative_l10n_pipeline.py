import json
from pathlib import Path
import struct
import tempfile
import unittest

from scripts import narrative_l10n_pipeline as nlp


def _build_minimal_ttf(name_records: list[tuple[int, int, int, int, str]]) -> bytes:
    encoded_blobs: list[bytes] = []
    rec_entries: list[bytes] = []
    str_offset = 0
    for plat_id, enc_id, lang_id, name_id, val in name_records:
        raw = val.encode("utf-16-be") if plat_id in (0, 3) else val.encode("mac_roman")
        rec_entries.append(struct.pack(">HHHHHH", plat_id, enc_id, lang_id, name_id, len(raw), str_offset))
        encoded_blobs.append(raw)
        str_offset += len(raw)

    header_len = 6 + 12 * len(name_records)
    name_table = struct.pack(">HHH", 0, len(name_records), header_len) + b"".join(rec_entries) + b"".join(encoded_blobs)
    offset_table = struct.pack(">4sHHHH", b"\x00\x01\x00\x00", 1, 16, 0, 0)
    table_off = 12 + 16
    table_dir = struct.pack(">4sIII", b"name", 0, table_off, len(name_table))
    return offset_table + table_dir + name_table


class NarrativeL10nPipelineTests(unittest.TestCase):
    def test_dialogue_graph_reachability_and_xag104_subtitles(self) -> None:
        good_graph = {
            "entry_nodes": ["n1"],
            "nodes": [
                {
                    "id": "n1",
                    "string_key": "dlg.intro.npc01.001",
                    "speaker": "npc_01",
                    "speaker_gender": "neutral",
                    "sync_mode": "wild_sync",
                    "text": "Watch the ridge.\nStorm front incoming.",
                    "duration_ms": 2500,
                    "next": ["n2"],
                },
                {
                    "id": "n2",
                    "string_key": "dlg.intro.npc01.002",
                    "speaker": "npc_01",
                    "speaker_gender": "neutral",
                    "sync_mode": "wild_sync",
                    "is_combat_bark": True,
                    "text": "Flank left!",
                    "duration_ms": 1100,
                    "terminal": True,
                },
            ],
        }
        self.assertTrue(nlp.audit_dialogue_graph(good_graph)["valid"])

        bad_graph = {
            "entry_nodes": ["n1"],
            "nodes": [
                {
                    "id": "n1",
                    "string_key": "badkey",
                    "speaker": "",
                    "speaker_gender": "",
                    "sync_mode": "",
                    "is_combat_bark": True,
                    "text": "This line is deliberately way longer than forty-two characters per line\nline2\nline3",
                    "duration_ms": 4200,
                    "next": ["missing_node"],
                },
                {
                    "id": "orphan",
                    "string_key": "dlg.intro.npc01.999",
                    "speaker": "npc_01",
                    "speaker_gender": "neutral",
                    "sync_mode": "wild_sync",
                    "text": "Unreachable",
                    "terminal": True,
                },
            ],
        }
        res = nlp.audit_dialogue_graph(bad_graph)
        self.assertFalse(res["valid"])
        joined = "\n".join(res["errors"])
        self.assertIn("exceeds max 2 lines", joined)
        self.assertIn("exceeds <= 42 CPL", joined)
        self.assertIn("combat bark duration", joined)
        self.assertIn("broken target link", joined)
        self.assertIn("Unreachable dialogue node", joined)

    def test_l10n_placeholders_rtl_bidi_kinsoku_and_pseudo_l10n(self) -> None:
        base = {
            "hud.gold": "Earned {count} shards",
            "dlg.greeting": "Hello hero.",
        }
        good_locales = {
            "ar": {
                "hud.gold": "حصلت على \u2068{count}\u2069 شظايا",
                "dlg.greeting": "مرحبا.",
            },
            "ja-JP": {
                "hud.gold": "{count}個の破片を獲得\nしました。",
                "dlg.greeting": "こんにちは。",
            },
        }
        self.assertTrue(nlp.audit_l10n_catalogs(base, good_locales)["valid"])

        bad_locales = {
            "ar": {
                "hud.gold": "حصلت على {count} شظايا",
            },
            "ja-JP": {
                "hud.gold": "{wrong_var}獲得\n。開始",
                "dlg.greeting": "こんにちは。",
            },
        }
        res = nlp.audit_l10n_catalogs(base, bad_locales)
        self.assertFalse(res["valid"])
        joined = "\n".join(res["errors"])
        self.assertIn("missing translation key", joined)
        self.assertIn("BiDi isolate", joined)
        self.assertIn("placeholder mismatch", joined)
        self.assertIn("Kinsoku violation", joined)

        xa = nlp.generate_pseudo_locale(base, mode="en-XA", expansion_pct=40)
        self.assertIn("{count}", xa["hud.gold"])
        self.assertGreater(len(xa["hud.gold"]), int(len(base["hud.gold"]) * 1.4))

        xb = nlp.generate_pseudo_locale(base, mode="ar-XB")
        self.assertIn("\u2068{count}\u2069", xb["hud.gold"])

    def test_nested_icu_plural_select_rtl_repeated_var_and_string_next(self) -> None:
        base = {
            "loot.found": "{count, plural, one {{player} found 1 key} other {{player} found # keys}}",
            "hud.pair": "{a} vs {a}",
        }
        bad_nested = {
            "es": {
                "loot.found": "{count, plural, one {Encontró 1 llave} other {Encontró # llaves}}",
                "hud.pair": "{a} contra {a}",
            },
            "ar": {
                "loot.found": "{count, plural, one {\u2068{player}\u2069 وجد مفتاحا} other {\u2068{player}\u2069 وجد # مفاتيح}}",
                "hud.pair": "\u2068{a}\u2069 ضد {a}",
            },
        }
        rep = nlp.audit_l10n_catalogs(base, bad_nested)
        self.assertFalse(rep["valid"])
        joined = "\n".join(rep["errors"])
        self.assertIn("[es] 'loot.found': placeholder mismatch", joined)
        self.assertIn("[ar] 'hud.pair': RTL placeholder '{a}' missing", joined)

        xa = nlp.generate_pseudo_locale(base, mode="en-XA")
        self.assertIn("{count, plural, one {", xa["loot.found"])
        self.assertIn("{player}", xa["loot.found"])
        self.assertEqual(nlp._extract_placeholders(xa["loot.found"]), {"count", "player"})

        str_next_graph = {
            "entry_nodes": ["n1"],
            "nodes": [
                {"id": "n1", "string_key": "dlg.a.b.1", "speaker": "s", "speaker_gender": "n", "sync_mode": "wild_sync", "text": "Hi", "next": "n2"},
                {"id": "n2", "string_key": "dlg.a.b.2", "speaker": "s", "speaker_gender": "n", "sync_mode": "wild_sync", "text": "Bye", "terminal": True},
            ],
        }
        self.assertTrue(nlp.audit_dialogue_graph(str_next_graph)["valid"])

        storylet_ok = {
            "start": "dlg.start",
            "terminals": ["dlg.end"],
            "nodes": [
                {"id": "dlg.end", "string_key": "dlg.end", "speaker": "npc_01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Clear.", "next": []},
                {"id": "dlg.start", "string_key": "dlg.start", "speaker": "npc_01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Ready.", "next": ["dlg.end"], "terminal": False},
            ],
        }
        s_ok = nlp.audit_dialogue_graph(storylet_ok)
        self.assertTrue(s_ok["valid"], s_ok["errors"])

        storylet_bad = {
            "start": "dlg.start",
            "terminals": ["dlg.end"],
            "nodes": [
                {"id": "dlg.start", "string_key": "dlg.start", "speaker": "npc_01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Ready.", "next": ["dlg.trap"], "terminal": False},
                {"id": "dlg.trap", "string_key": "dlg.trap", "speaker": "npc_01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Stuck.", "next": [], "terminal": False},
                {"id": "dlg.end", "string_key": "dlg.end", "speaker": "npc_01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Unreachable.", "next": [], "terminal": True},
            ],
        }
        s_bad = nlp.audit_dialogue_graph(storylet_bad)
        self.assertFalse(s_bad["valid"])
        sb_join = "\n".join(s_bad["errors"])
        self.assertIn("dead-end", sb_join)
        self.assertIn("Unreachable dialogue node: 'dlg.end'", sb_join)

        self.assertFalse(nlp.audit_dialogue_graph({
            "start": "",
            "nodes": [{"id": "n1", "string_key": "dlg.n1", "speaker": "s", "speaker_gender": "n", "sync_mode": "wild_sync", "text": "Hi", "terminal": True}],
        })["valid"])
        missing_start = nlp.audit_dialogue_graph({
            "start": "dlg.missing",
            "nodes": [{"id": "n1", "string_key": "dlg.n1", "speaker": "s", "speaker_gender": "n", "sync_mode": "wild_sync", "text": "Hi", "terminal": True}],
        })
        self.assertFalse(missing_start["valid"])
        self.assertIn("dlg.missing", "\n".join(missing_start["errors"]))

        contra_term = nlp.audit_dialogue_graph({
            "start": "n1",
            "terminals": ["n1"],
            "nodes": [{"id": "n1", "string_key": "dlg.n1", "speaker": "s", "speaker_gender": "n", "sync_mode": "wild_sync", "text": "Loop", "next": ["n1"], "terminal": False}],
        })
        self.assertFalse(contra_term["valid"])
        self.assertIn("contradicts node-level terminal=false", "\n".join(contra_term["errors"]))

        zero_dur = nlp.audit_dialogue_graph({
            "start": "n1",
            "nodes": [{"id": "n1", "string_key": "dlg.n1", "speaker": "s", "speaker_gender": "n", "sync_mode": "wild_sync", "text": "Hi", "duration_ms": 0, "terminal": True}],
        })
        self.assertFalse(zero_dur["valid"])
        self.assertIn("duration_ms", "\n".join(zero_dur["errors"]))

        for bad_shape in (
            {"start": "n1", "nodes": ["prose_node"]},
            {"start": "n1", "nodes": [{"id": "n1", "string_key": "dlg.n1", "speaker": "s", "speaker_gender": "n", "sync_mode": "wild_sync", "text": "Hi", "next": 123, "terminal": True}]},
            {"start": "n1", "nodes": [{"id": "n1", "string_key": "dlg.n1", "speaker": "s", "speaker_gender": "n", "sync_mode": "wild_sync", "text": "Hi", "duration_ms": "fast", "terminal": True}]},
        ):
            self.assertFalse(nlp.audit_dialogue_graph(bad_shape)["valid"])

    def test_mf2_placeholders_and_cldr_required_plurals(self) -> None:
        mf2_simple = "Score: {$n :number} pts"
        self.assertEqual(nlp._extract_placeholders(mf2_simple), {"$n"})

        mf2_plural = ".input {$n :number} .match $n one {{{$n} shard}} * {{{$n} shards}}"
        self.assertEqual(nlp._extract_placeholders(mf2_plural), {"$n"})

        base = {
            "hud.shards": mf2_plural,
            "dlg.gender": ".match $g male {{He runs}} female {{She runs}} * {{They run}}",
        }
        good = {
            "ru": {
                "hud.shards": ".input {$n :number} .match $n one {{{$n} осколок}} few {{{$n} осколка}} many {{{$n} осколков}} * {{{$n} осколков}}",
                "dlg.gender": ".match $g male {{Он бежит}} female {{Она бежит}} * {{Они бегут}}",
            },
            "ar": {
                "hud.shards": (
                    ".input {$n :number} .match $n "
                    "zero {{لا شظايا}} "
                    "one {{شظية واحدة}} "
                    "two {{شظيتان}} "
                    "few {{\u2068{$n}\u2069 شظايا}} "
                    "many {{\u2068{$n}\u2069 شظية}} "
                    "* {{\u2068{$n}\u2069 شظية}}"
                ),
                "dlg.gender": ".match $g male {{يركض}} female {{تركض}} * {{يركضون}}",
            },
        }
        ok = nlp.audit_l10n_catalogs(base, good)
        self.assertTrue(ok["valid"], ok["errors"])

        bad = {
            "ru": {
                "hud.shards": ".input {$n :number} .match $n one {{{$n} осколок}} * {{{$n} осколков}}",
                "dlg.gender": ".match $g male {{Он}} * {{Они}}",
            },
            "ar": {
                "hud.shards": ".input {$n :number} .match $n one {{شظية}} * {{\u2068{$n}\u2069 شظايا}}",
                "dlg.gender": ".match $g * {{يركض}}",
            },
            "de": {
                "hud.shards": "Nur ein Text ohne Platzhalter",
                "dlg.gender": ".match $g * {{Läuft}}",
            },
        }
        res = nlp.audit_l10n_catalogs(base, bad)
        self.assertFalse(res["valid"])
        joined = "\n".join(res["errors"])
        self.assertIn("[ru] 'hud.shards': missing required CLDR plural categories ['few', 'many']", joined)
        self.assertIn("[ar] 'hud.shards': missing required CLDR plural categories ['few', 'many', 'two', 'zero']", joined)
        self.assertIn("[de] 'hud.shards': placeholder mismatch", joined)
        self.assertIn("[de] 'hud.shards': missing required CLDR plural categories ['one', 'other']", joined)

        nested_base = {
            "g.items": "{gender, select, female {{n, plural, one {1 item} other {# items}}} other {{n, plural, one {1 item} other {# items}}}}"
        }
        nested_bad_ru = {
            "ru": {
                "g.items": "{gender, select, female {{n, plural, one {1 шт} other {# шт}}} other {{n, plural, one {1 шт} other {# шт}}}}"
            }
        }
        nested_res = nlp.audit_l10n_catalogs(nested_base, nested_bad_ru)
        self.assertFalse(nested_res["valid"])
        self.assertIn("['few', 'many']", "\n".join(nested_res["errors"]))

    def test_audit_font_rfn_sfnt_parser_and_audit_kinsoku(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean_ttf = root / "studio_sans.ttf"
            clean_ttf.write_bytes(_build_minimal_ttf([
                (3, 1, 0x0409, 1, "Studio UI Sans"),
                (3, 1, 0x0409, 3, "1.0;STUD;StudioUISans-Regular"),
                (3, 1, 0x0409, 4, "Studio UI Sans Regular"),
                (3, 1, 0x0409, 6, "StudioUISans-Regular"),
                (3, 1, 0x0409, 16, "Studio UI Sans"),
                (1, 0, 0, 21, "Studio UI Sans"),
            ]))
            ok_rfn = nlp.audit_font_rfn(clean_ttf, reserved_names="Fira Sans")
            self.assertTrue(ok_rfn["valid"], ok_rfn["errors"])
            self.assertEqual(ok_rfn["metrics"]["records_decoded"], 6)

            leaked_ttf = root / "leaked.ttf"
            leaked_ttf.write_bytes(_build_minimal_ttf([
                (3, 1, 0x0409, 1, "Studio UI Sans"),
                (3, 1, 0x0409, 6, "FiraSans-Regular"),
                (1, 0, 0, 16, "Fira Sans"),
            ]))
            bad_rfn = nlp.audit_font_rfn(leaked_ttf, reserved_names="Fira Sans")
            self.assertFalse(bad_rfn["valid"])
            self.assertEqual(len(bad_rfn["metrics"]["violations"]), 2)
            self.assertIn("nameID 6", "\n".join(bad_rfn["errors"]))
            self.assertIn("nameID 16", "\n".join(bad_rfn["errors"]))

            good_ja = root / "sub_ok.json"
            good_ja.write_text(json.dumps({
                "subtitles": [
                    {"id": "s1", "text": "前方の塔を\n確認しろ。", "duration_ms": 2000}
                ]
            }, ensure_ascii=False), encoding="utf-8")
            self.assertTrue(nlp.audit_kinsoku(good_ja)["valid"])

            bad_ja_txt = root / "sub_bad.txt"
            bad_ja_txt.write_text("前方の塔を確認しろ「\n。」", encoding="utf-8")
            k_bad = nlp.audit_kinsoku(bad_ja_txt, duration_ms=500.0)
            self.assertFalse(k_bad["valid"])
            k_join = "\n".join(k_bad["errors"])
            self.assertIn("ends with '「'", k_join)
            self.assertIn("starts with '。'", k_join)
            self.assertIn("exceeds <= 10 CPS", k_join)

            zero_ja = root / "zero_dur.json"
            zero_ja.write_text(json.dumps({"subtitles": [{"id": "z1", "text": "確認しろ。", "duration_ms": 0}]}, ensure_ascii=False), encoding="utf-8")
            self.assertFalse(nlp.audit_kinsoku(zero_ja)["valid"])

    def test_delegated_yarn_manuscript_gate_subcommands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            y1 = root / "scene.yarn"
            y1.write_text("title: S1\ntags: main_arc\n---\n<<stage Step → left>>\nGuide: Hello.\n===\n", encoding="utf-8")
            proj = root / "main.yarnproject"
            proj.write_text(json.dumps({"sourceFiles": ["scene.yarn"]}), encoding="utf-8")
            self.assertEqual(nlp.main(["audit-yarn-isolation", str(proj)]), 0)

            y2 = root / "scene_v2.yarn"
            y2.write_text("title: S1\ntags: main_arc\n---\n<<stage Step → left>>\nGuide: Hello again.\n===\n", encoding="utf-8")
            self.assertEqual(nlp.main(["diff-manuscript", str(y1), str(y2), "--max-removals", "1"]), 0)
            self.assertEqual(nlp.main(["diff-manuscript", str(y1), str(y2), "--max-removals", "0"]), 1)

            ysc = root / "compiled.json"
            ysc.write_text(json.dumps({"instructions": [{"opcode": "runLine", "lineID": "dlg_01"}]}), encoding="utf-8")
            self.assertEqual(nlp.main(["verify-ysc-output", str(ysc), "--second", str(ysc)]), 0)


if __name__ == "__main__":
    unittest.main()

import gzip
import json
import re
import unittest
from pathlib import Path
from types import SimpleNamespace as NS


class Queue(list):
    def slice(self, *args):
        return Queue(self[slice(*args)]) if len(args) == 2 else Queue(self[args[0]:])

    def filter(self, fn):
        return Queue(filter(fn, self))

    def __add__(self, other):
        return Queue(super().__add__(other))


def bind(source):
    disk = {}
    sent = []
    state = NS(broken=False, short=False, unreadable=False, tree=True, pending=None, sequence=0)
    def publish(temp, path):
        disk[path] = disk.pop(temp)
        return 0
    def file(path, mode):
        if state.broken or (state.unreadable and mode == "r"):
            return None
        def store(data):
            disk[path] = data[:-1] if state.short else data
        return NS(store_buffer=store, flush=lambda: None, get_length=lambda: len(disk[path]),
                  get_buffer=lambda n: disk[path][:n], get_error=lambda: 0, close=lambda: None)
    def send(url, headers, method, body):
        compressed = "Content-Encoding: gzip" in headers
        raw = gzip.decompress(body) if compressed else body
        assert len(raw) <= 524288, "raw cap"
        if compressed:
            assert len(body) <= 131072 and (len(raw) <= 65536 or len(raw) <= len(body) * 20), "zip ratio"
        sent.append([json.loads(line) for line in raw.splitlines()])
        return 0
    def dispatch(body, path):
        env.update(_in_flight=True, _restrict_in_flight=False, _in_flight_raw_utf8=body, _in_flight_spool_path=path)
        state.pending = gzip.compress(body)
    def unique():
        state.sequence += 1
        return str(state.sequence)
    env = dict(
        _queue=Queue(), _in_flight_items=Queue(), _in_flight=False, _boot_usec=0,
        _in_flight_raw_utf8=bytearray(), _in_flight_spool_path="", _in_flight_tail=bytearray(),
        _http_batch=NS(request_raw=send), _reap_compress_task=lambda: None, _base_url=lambda: "fake",
        _dropped_total=0, _restrict_in_flight=False, _uuid_v4=unique,
        SPOOL_DIR="fake", _dispatch_compressed_upload=dispatch, consent_state=2, bearer_token="fake",
        Time=NS(get_ticks_usec=lambda: 12000, get_unix_time_from_system=lambda: 10),
        ConsentState=NS(OPTED_OUT=0, STRICTLY_NECESSARY_ONLY=1, CONSENTED_ANALYTICS=2),
        JSON=NS(stringify=lambda x: json.dumps(x, ensure_ascii=False), parse_string=json.loads),
        is_node_ready=lambda: False, is_inside_tree=lambda: state.tree,
        PackedByteArray=bytearray, PackedStringArray=list, HTTPClient=NS(METHOD_POST="POST"),
        HTTPRequest=NS(RESULT_SUCCESS=0), OK=0, maxi=max,
        DirAccess=NS(make_dir_recursive_absolute=lambda path: None, rename_absolute=publish,
                     open=lambda path: NS(get_files=lambda: [p.split("/")[-1] for p in disk],
                                          remove=lambda p: disk.pop("fake/" + p)),
                     remove_absolute=disk.pop),
        FileAccess=NS(open=file, WRITE="w", READ="r", get_file_as_bytes=disk.get))
    for key, value in re.findall(r"const (\w+) := (\d+)$", source, re.M):
        env[key] = int(value)
    funcs = ("_segments", "_necessary", "_queue_prefix", "set_consent", "_spool_queue_sync", "_write_spool_segment",
             "_publish_segment", "_drain_next_spool_segment", "_send_compressed_batch", "_finish_batch",
             "_retry_batch", "_on_batch_completed", "flush_async")
    for name in funcs:
        match = re.search(r"^func " + name + r"\((.*?)\).*?\n(.*?)(?=^func |\Z)", source, re.M | re.S)
        args = ", ".join(s.split(":")[0].strip() for s in match[1].split(","))
        text = re.sub(r'var (\w+)(?:: [\w\[\]]+)? :?=', r'\1 =', match[2])
        for a, b in [("true","True"), ("false","False"), ("null","None")]:
            text = re.sub(r"\b" + a + r"\b", b, text)
        text = re.sub(r"(\w+)\.size\(\)", r"len(\1)", text)
        text = re.sub(r"(\w+)\.is_empty\(\)", r"(not \1)", text)
        text = re.sub(r'("[^\n"]*?" % )\[(.*)\]', r'\1(\2)', text)
        for a, b in [(".to_utf8_buffer()", ".encode()"), (".get_string_from_utf8()", ".decode()"),
                     ("not item is Dictionary", "not isinstance(item, dict)"), ("segs: Array[String]", "segs"),
                     (".duplicate()", ".copy()"), (".push_back(", ".append("), (".append_array(", ".extend("),
                     (".remove_at(", ".pop("), (".pop_front()", ".pop(0)"), (".begins_with(", ".startswith("),
                     (".ends_with(", ".endswith("), ('split("\\n", False)', "splitlines()")]:
            text = text.replace(a,b)
        changed = sorted(set(re.findall(r"(?:^\s*|: )(_\w+|consent_state|bearer_token) (?:\+?=) ", text, re.M)))
        header = "\tglobal " + ", ".join(changed) + "\n" if changed else ""
        exec(f"def {name}({args}):\n" + header + text, env)
    return env, disk, sent, state


class Delivery(unittest.TestCase):
    def setUp(self):
        source = (Path(__file__).parent / "../.agents/skills/telemetry-analyst/resources/godot_telemetry_client.gd").read_text(encoding="utf8")
        self.e, self.disk, self.sent, self.state = bind(source)
        self.required = {"consent_tier":"strictly_necessary", "payload":{"data":"é" * 1500}}
        self.optional = {"consent_tier":"consented_analytics", "payload":{"consent_tier":"strictly_necessary"}}

    def dispatch(self):
        self.e["_send_compressed_batch"](self.state.pending)

    def done(self, code):
        self.e["_on_batch_completed"](0, code, None, None)

    def test_downgrade(self):
        for phase in ("queue", "deferred", "retry", "replay"):
            with self.subTest(phase=phase):
                self.e["set_consent"](2)
                self.e["_queue"].extend([self.required,self.optional])
                if phase == "replay":
                    self.e["_spool_queue_sync"]()
                if phase in ("deferred", "retry"):
                    self.e["flush_async"]()
                if phase == "retry":
                    self.dispatch()
                    self.sent.clear()
                self.e["set_consent"](1)
                if phase != "replay":
                    self.e["set_consent"](2)
                if phase == "deferred":
                    self.dispatch()
                if phase == "retry":
                    self.done(503)
                self.e["flush_async"]()
                self.dispatch()
                self.assertEqual(self.sent, [[dict(self.required, **({"persisted_session_flag":True} if phase == "replay" else {"batch_sent_mono_ms":12}))]])
                self.done(202)
                self.sent.clear()

    def test_rotation_and_failures(self):
        self.e["_queue"].extend([self.required] * 400)
        self.disk.update({f"fake/seg_0{i}.jsonl":b"prior" for i in range(8)})
        old = self.disk.copy()
        for mode in ("broken", "short"):
            setattr(self.state,mode,True)
            self.e["_spool_queue_sync"]()
            setattr(self.state,mode,False)
            self.assertEqual(self.disk, old, "old segments")
            self.assertEqual(len(self.e["_queue"]),400,"pending queue")
        self.e["_spool_queue_sync"]()
        self.assertFalse(self.e["_queue"])
        self.assertEqual(len(self.disk),8)
        segments = [b for b in self.disk.values() if b!=b"prior"]
        self.assertEqual(len(segments),2)
        self.assertEqual(sum(b.count(b"\n") for b in segments),400)
        self.disk.clear()
        self.disk["fake/seg_old.jsonl"] = b"".join(segments)
        self.state.unreadable=True
        self.assertFalse(self.e["_drain_next_spool_segment"]())
        self.assertEqual(len(self.disk),1,"unreadable")
        self.state.unreadable=False
        for i in range(3):
            self.assertTrue(self.e["_drain_next_spool_segment"]())
            self.dispatch()
            self.done(202)
        self.assertEqual(sum(map(len,self.sent)),400)
        self.assertFalse(self.disk)
        self.disk["fake/seg_zero.jsonl"]=b""
        self.assertFalse(self.e["_drain_next_spool_segment"]())
        self.assertFalse(self.disk)

    def test_deferred_guard_and_cap(self):
        self.e["_queue"].extend([self.required]*200)
        for _ in range(2):
            self.e["flush_async"]()
            self.dispatch()
            self.done(202)
        self.assertEqual(sum(map(len,self.sent)),200)
        for mode in ("tree","request","consent"):
            self.e["_queue"].append(self.required)
            self.e["flush_async"]()
            req=self.e["_http_batch"]
            if mode=="tree": self.state.tree=False
            if mode=="request": self.e["_http_batch"]=None
            if mode=="consent": self.e["set_consent"](0)
            self.dispatch()
            self.assertFalse(self.e["_in_flight"])
            self.assertEqual(len(self.sent),2,"stale send")
            self.state.tree=True
            self.e["_http_batch"]=req
        self.assertFalse(self.disk)


if __name__=="__main__":
    unittest.main()

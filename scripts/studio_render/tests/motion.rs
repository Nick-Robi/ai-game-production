use base64::{Engine, engine::general_purpose::STANDARD};
use serde_json::{Value, json};
use std::fs;
use std::io::{BufRead, BufReader, Write};
use std::process::{Child, ChildStdout, Command, Stdio};
use tempfile::TempDir;

fn fixture() -> Value {
    let data: Vec<_> = [
        -1f32, -1., 0., 1., -1., 0., 0., 1., 0., 1., 3., 0., 0., 0., 1., 0., 0.,
    ]
    .into_iter()
    .flat_map(f32::to_le_bytes)
    .collect();
    let clips: Vec<_> = ["LINEAR", "STEP"]
        .into_iter()
        .map(|mode| {
            json!({
                "name":"private-label",
                "channels":[{"target":{"node":0,"path":"translation"},"sampler":0}],
                "samplers":[{"input":1,"output":2,"interpolation":mode}]
            })
        })
        .collect();
    json!({
        "asset":{"version":"2.0"},"nodes":[{"mesh":0}],"scenes":[{"nodes":[0]}],
        "meshes":[{"primitives":[{"attributes":{"POSITION":0}}]}],"animations":clips,
        "buffers":[{"uri":format!("data:application/octet-stream;base64,{}",STANDARD.encode(&data)),
                    "byteLength":data.len()}],
        "bufferViews":[{"buffer":0,"byteLength":36},{"buffer":0,"byteOffset":36,"byteLength":8},
                       {"buffer":0,"byteOffset":44,"byteLength":24}],
        "accessors":[{"bufferView":0,"type":"VEC3","count":3,"componentType":5126,"min":[-1,-1,0],"max":[1,1,0]},
                     {"bufferView":1,"type":"SCALAR","count":2,"componentType":5126,"min":[1],"max":[3]},
                     {"bufferView":2,"type":"VEC3","count":2,"componentType":5126}]
    })
}

struct Session {
    child: Child,
    lines: BufReader<ChildStdout>,
    dir: TempDir,
    mcp: bool,
}

impl Session {
    fn open(mcp: bool) -> Self {
        let dir = tempfile::tempdir_in(env!("CARGO_TARGET_TMPDIR")).unwrap();
        let mut doc = fixture();
        fs::write(dir.path().join("scene.gltf"), doc.to_string()).unwrap();
        doc["animations"][0]["channels"][0]["target"]["node"] = json!(100);
        fs::write(dir.path().join("bad.gltf"), doc.to_string()).unwrap();
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_studio-render"));
        cmd.arg("--root").arg(dir.path());
        if mcp {
            cmd.arg("--mcp");
        }
        let mut child = cmd
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        let lines = BufReader::new(child.stdout.take().unwrap());
        let mut session = Self {
            child,
            lines,
            dir,
            mcp,
        };
        if mcp {
            let init = session.rpc(
                "initialize",
                json!({
                    "protocolVersion":"2025-11-25","capabilities":{},
                    "clientInfo":{"name":"motion","version":"1"}
                }),
            );
            assert_eq!(init["result"]["serverInfo"]["version"], "0.2.0");
            session.send(json!({"jsonrpc":"2.0","method":"notifications/initialized"}));
        }
        session
    }

    fn send(&mut self, message: Value) {
        writeln!(self.child.stdin.as_mut().unwrap(), "{message}").unwrap();
    }

    fn receive(&mut self) -> Value {
        let mut line = String::new();
        assert!(self.lines.read_line(&mut line).unwrap() > 0);
        assert!(!line.contains("private-label"));
        serde_json::from_str(&line).unwrap()
    }

    fn rpc(&mut self, method: &str, params: Value) -> Value {
        self.send(json!({"jsonrpc":"2.0","id":7,"method":method,"params":params}));
        let reply = self.receive();
        assert_eq!(reply["id"], 7);
        reply
    }

    fn call(&mut self, op: &str, mut arguments: Value) -> Result<Value, String> {
        if self.mcp {
            let reply = self.rpc("tools/call", json!({"name":op,"arguments":arguments}));
            if reply.get("error").is_some() {
                assert_eq!(reply["error"]["code"], -32602);
                return Err("invalid command or arguments".into());
            }
            let body = &reply["result"];
            let text = body["content"][0]["text"].as_str().unwrap();
            return if body["isError"].as_bool().unwrap() {
                Err(text.into())
            } else {
                Ok(serde_json::from_str(text).unwrap())
            };
        }
        arguments["op"] = json!(op);
        self.send(arguments);
        let mut reply = self.receive();
        if reply["ok"].as_bool().unwrap() {
            Ok(reply["result"].take())
        } else {
            Err(reply["error"].as_str().unwrap().into())
        }
    }

    fn load(&mut self) -> Value {
        self.call("load", json!({"path":"scene.gltf"})).unwrap()
    }
}

impl Drop for Session {
    fn drop(&mut self) {
        self.child.stdin.take();
        let status = self.child.wait().unwrap();
        assert!(status.success() || std::thread::panicking());
    }
}

#[test]
fn schemas_pair_clip_and_time_only_on_sampled_operations() {
    let mut s = Session::open(true);
    let list = s.rpc("tools/list", json!({}));
    let tools = list["result"]["tools"].as_array().unwrap();
    assert_eq!(tools.len(), 5);
    for tool in tools {
        let mut schema = &tool["inputSchema"];
        let op = tool["name"].as_str().unwrap();
        if matches!(op, "load" | "batch") {
            assert!(schema["properties"].get("time").is_none());
            assert!(schema["properties"].get("animation").is_none());
            if op == "load" {
                continue;
            }
            schema = &schema["properties"]["calls"]["items"];
        }
        assert_eq!(schema["additionalProperties"], false);
        assert_eq!(
            schema["dependentRequired"],
            json!({"animation":["time"],"time":["animation"]})
        );
        let prop = &schema["properties"];
        assert_eq!(prop["animation"]["type"], "integer");
        assert_eq!(prop["time"]["type"], "number");
        assert_eq!(prop["animation"]["minimum"], 0);
        assert_eq!(prop["time"]["minimum"], 0);
        assert_eq!(prop.get("mesh_node").is_some(), op == "inspect");
    }
}

#[test]
fn samples_are_resident_and_inspection_is_read_only() {
    for mcp in [false, true] {
        let mut s = Session::open(mcp);
        let loaded = s.load();
        assert_eq!(
            loaded["animations"],
            json!([
                {"index":0,"start":1.0,"end":3.0,"channels":1},
                {"index":1,"start":1.0,"end":3.0,"channels":1}
            ])
        );
        assert_eq!(loaded["mesh_nodes"], json!([0]));
        for key in ["skins", "joints", "morph_targets"] {
            assert_eq!(loaded[key], 0);
        }
        fs::write(s.dir.path().join("scene.gltf"), b"invalid").unwrap();
        let rest = s.call("inspect", json!({"mesh_node":0})).unwrap();
        assert_eq!(rest["mesh"]["positions"][0], json!([-1.0, -1.0, 0.0]));
        assert_eq!(rest["mesh"]["truncated"], false);
        assert!(rest.get("animation").is_none());
        for (clip, x) in [(0, -0.5), (1, -1.0)] {
            let pose = s
                .call("inspect", json!({"animation":clip,"time":2,"mesh_node":0}))
                .unwrap();
            assert_eq!(pose["animation"], clip);
            assert_eq!(pose["time"], 2.0);
            assert!(pose["sample_ms"].as_f64().unwrap() >= 0.0);
            assert_eq!(pose["bounds"][0][0], x);
            assert_eq!(pose["mesh"]["positions"][0][0], x);
        }
        assert!(s.call("inspect", json!({"mesh_node":1})).is_err());
        assert!(s.call("inspect", json!({"animation":2,"time":0})).is_err());
        assert!(s.call("load", json!({"path":"scene.gltf"})).is_err());
        assert_eq!(s.call("inspect", json!({"mesh_node":0})).unwrap(), rest);
    }
}

#[test]
fn half_frame_times_round_trip_exactly() {
    let mut differences = Vec::new();
    for mcp in [false, true] {
        let mut s = Session::open(mcp);
        s.load();
        let key = if mcp { r#"\"time\":"# } else { r#""time":"# };
        let times = ["0.125", "0.10416666666666667", "0.22916666666666666"];
        for (i, literal) in times.into_iter().enumerate() {
            let expected = literal.parse::<f64>().unwrap();
            for op in ["inspect", "render"] {
                let mut args = json!({"animation":0,"time":expected});
                if op == "render" {
                    args["output"] = json!(format!("sample-{i}.png"));
                    args["width"] = json!(16);
                    args["height"] = json!(16);
                }
                let request = if mcp {
                    json!({"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":op,"arguments":args}})
                } else {
                    args["op"] = json!(op);
                    args
                };
                assert!(
                    request
                        .to_string()
                        .contains(&format!(r#""time":{literal}"#))
                );
                s.send(request);
                let mut line = String::new();
                s.lines.read_line(&mut line).unwrap();
                let value = line
                    .split_once(key)
                    .unwrap()
                    .1
                    .split([',', '}'])
                    .next()
                    .unwrap();
                let echoed = value.parse::<f64>().unwrap();
                if expected.to_bits() != echoed.to_bits() {
                    differences.push((mcp, op, expected, echoed));
                }
            }
        }
    }
    assert!(differences.is_empty(), "timestamp drift {differences:?}");
}

#[test]
fn invalid_mixed_batch() {
    for mcp in [false, true] {
        let mut s = Session::open(mcp);
        s.load();
        let rest = s.call("inspect", json!({"mesh_node":0})).unwrap();
        let valid = json!({"output":"ok.png","width":32,"height":32,"animation":0,"time":2});
        let frame = s.call("render", valid).unwrap();
        assert_eq!(frame["animation"], 0);
        assert_eq!(frame["time"], 2.0);
        let mut bad = json!({"output":"bad.png","width":32,"height":32,"animation":999,"time":2});
        let failure = s.call("render", bad.clone()).unwrap_err();
        assert_eq!(failure, "animation out of range");
        bad["op"] = json!("render");
        let first = json!({"op":"render","output":"first.png","width":32,"height":32,"animation":0,"time":1});
        let mixed = s.call("batch", json!({"calls":[first,bad]}));
        assert!(
            !s.dir.path().join("first.png").exists(),
            "invalid batch wrote a frame"
        );
        assert!(!s.dir.path().join("bad.png").exists());
        assert_eq!(mixed.unwrap_err(), failure);
        assert!(s.call("load", json!({"path":"bad.gltf"})).is_err());
        assert_eq!(s.call("inspect", json!({"mesh_node":0})).unwrap(), rest);
    }
}

#[test]
fn strict_arguments_fail_before_output() {
    for mcp in [false, true] {
        let mut s = Session::open(mcp);
        s.load();
        for mut args in [
            json!({"time":0}),
            json!({"animation":0}),
            json!({"time":null,"animation":null}),
            json!({"time":-1e-60,"animation":0}),
            json!({"time":1e100,"animation":0}),
            json!({"time":0,"animation":0.5}),
            json!({"time":"1","animation":0}),
            json!({"time":0,"animation":-1}),
            json!({"mesh_node":null}),
        ] {
            assert!(s.call("inspect", args.clone()).is_err());
            args["output"] = json!("bad.png");
            assert!(s.call("render", args.clone()).is_err());
            args["frames"] = json!(2);
            assert!(s.call("turntable", args).is_err());
        }
        assert!(
            s.call("load", json!({"path":"scene.gltf","time":0,"animation":0}))
                .is_err()
        );
        assert!(
            s.call(
                "batch",
                json!({"calls":[{"op":"render","output":"bad.png","time":0}]})
            )
            .is_err()
        );
        assert!(!s.dir.path().join("bad.png").exists());
        assert!(!s.dir.path().join("bad-000.png").exists());
    }
}

#[test]
fn per_frame_sampling_drives_turntable_and_all_passes() {
    for mcp in [false, true] {
        let mut s = Session::open(mcp);
        s.load();
        let mut calls = vec![];
        let passes = ["color", "depth", "ids", "normals"];
        for pass in passes {
            calls.push(json!({"op":"render","output":format!("{pass}.png"),"width":32,"height":32,"pass":pass}));
            calls.push(
                json!({"op":"render","output":format!("{pass}-pose.png"),"width":32,"height":32,
                "pass":pass,"animation":0,"time":2}),
            );
        }
        let batch = s.call("batch", json!({"calls":calls})).unwrap();
        let image = |name: &str| fs::read(s.dir.path().join(name)).unwrap();
        for (i, pass) in passes.into_iter().enumerate() {
            assert!(batch[2 * i].get("animation").is_none());
            assert_eq!(batch[2 * i + 1]["animation"], 0);
            assert_eq!(batch[2 * i + 1]["time"], 2.0);
            assert!(batch[2 * i + 1]["sample_ms"].as_f64().unwrap() >= 0.0);
            assert_ne!(
                image(&format!("{pass}.png")),
                image(&format!("{pass}-pose.png"))
            );
        }
        let turn = s
            .call(
                "turntable",
                json!({"output":"spin.png","frames":2,"width":32,"height":32,
            "animation":0,"time":2}),
            )
            .unwrap();
        assert_eq!(turn[1]["animation"], 0);
        assert_eq!(turn[1]["time"], 2.0);
        assert_eq!(turn[1]["orbit_deg"], 180.0);
        assert_eq!(
            fs::read(s.dir.path().join("spin-000.png")).unwrap(),
            fs::read(s.dir.path().join("color-pose.png")).unwrap()
        );
    }
}

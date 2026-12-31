use base64::{Engine, engine::general_purpose::STANDARD};
use serde_json::{Value, json};
use std::fs;
use std::io::{BufRead, BufReader, Write};
use std::path::Path;
use std::process::{Child, ChildStdout, Command, Stdio};
use tempfile::TempDir;

const BIN: &str = env!("CARGO_BIN_EXE_studio-render");

fn directory() -> TempDir {
    tempfile::tempdir_in(env!("CARGO_TARGET_TMPDIR")).unwrap()
}

fn fixture(dir: &Path) {
    let mut bytes: Vec<_> = [-1.0f32, -1.0, 0.0, 1.0, -1.0, 0.0, 0.0, 1.0, 0.0]
        .into_iter()
        .flat_map(f32::to_le_bytes)
        .collect();
    bytes.extend([0, 0, 1, 0, 2, 0]);
    let mut model = json!({
        "asset":{"version":"2.0"}, "scene":0, "scenes":[{"nodes":[0]}],
        "nodes":[{"mesh":0}], "meshes":[{"primitives":[{"indices":1,"attributes":{"POSITION":0}}]}],
        "accessors":[{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3",
            "min":[-1,-1,0],"max":[1,1,0]},
            {"bufferView":1,"componentType":5123,"count":3,"type":"SCALAR"}],
        "bufferViews":[{"buffer":0,"byteLength":36},{"buffer":0,"byteOffset":36,"byteLength":6}],
        "buffers":[{"byteLength":42,"uri":"mesh.bin"}]
    });
    fs::write(dir.join("mesh.bin"), &bytes).unwrap();
    fs::write(dir.join("mesh.gltf"), model.to_string()).unwrap();
    model["buffers"][0]["uri"] = format!(
        "data:application/octet-stream;base64,{}",
        STANDARD.encode(bytes)
    )
    .into();
    fs::write(dir.join("inline.gltf"), model.to_string()).unwrap();
}

struct Client {
    process: Child,
    output: BufReader<ChildStdout>,
}

impl Client {
    fn start(root: &Path, mcp: bool) -> Self {
        let mut cmd = Command::new(BIN);
        cmd.arg("--root").arg(root);
        if mcp {
            cmd.arg("--mcp");
        }
        let mut process = cmd
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        let output = BufReader::new(process.stdout.take().unwrap());
        Self { process, output }
    }

    fn send(&mut self, line: &str) {
        writeln!(self.process.stdin.as_mut().unwrap(), "{line}").unwrap();
    }

    fn raw(&mut self, line: &str) -> Value {
        self.send(line);
        let mut response = String::new();
        self.output.read_line(&mut response).unwrap();
        serde_json::from_str(&response).unwrap()
    }

    fn call(&mut self, command: Value) -> Value {
        self.raw(&command.to_string())
    }

    fn ok(&mut self, command: Value) -> Value {
        let mut response = self.call(command);
        assert_eq!(response["ok"], true, "{response}");
        response["result"].take()
    }

    fn rpc(&mut self, method: &str, params: Value) -> Value {
        let response = self.call(json!({"jsonrpc":"2.0","id":"a","method":method,"params":params}));
        assert_eq!(response["jsonrpc"], "2.0");
        assert_eq!(response["id"], "a");
        response
    }

    fn tool(&mut self, name: &str, arguments: Value) -> Value {
        let result = self.rpc("tools/call", json!({"name":name,"arguments":arguments}));
        assert_eq!(result["result"]["isError"], false, "{result}");
        let content = &result["result"]["content"][0];
        assert_eq!(content["type"], "text");
        serde_json::from_str(content["text"].as_str().unwrap()).unwrap()
    }
}

impl Drop for Client {
    fn drop(&mut self) {
        drop(self.process.stdin.take());
        let status = self.process.wait().unwrap();
        assert!(status.success() || std::thread::panicking(), "{status}");
    }
}

#[test]
fn handshake_lists_and_calls_scoped_tools() {
    let root = directory();
    fixture(root.path());
    let mut mcp = Client::start(root.path(), true);
    let ready = r#"{"jsonrpc":"2.0","method":"notifications/initialized"}"#;
    mcp.send(ready);
    assert_eq!(mcp.rpc("tools/list", json!({}))["error"]["code"], -32002);
    assert_eq!(
        mcp.rpc("initialize", json!({"protocolVersion":"2025-11-25"}))["error"]["code"],
        -32602
    );
    let params = json!({"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"1"}});
    let response = mcp.rpc("initialize", params.clone());
    let info = &response["result"];
    assert_eq!(info["protocolVersion"], params["protocolVersion"]);
    assert_eq!(info["serverInfo"]["name"], "studio-render");
    assert!(info["capabilities"]["tools"].is_object());
    assert_eq!(mcp.rpc("initialize", params)["error"]["code"], -32600);
    assert_eq!(mcp.rpc("tools/list", json!({}))["error"]["code"], -32002);
    mcp.send(ready);
    let response = mcp.rpc("tools/list", json!({}));
    let tools = response["result"]["tools"]
        .as_array()
        .expect("missing tools/list");
    let expected = json!({"load":["path"],"inspect":[],"render":["output"],"batch":["calls"],"turntable":["output","frames"]});
    assert_eq!(tools.len(), 5);
    for (name, required) in expected.as_object().unwrap() {
        let schema = &tools.iter().find(|t| t["name"] == *name).unwrap()["inputSchema"];
        assert_eq!(schema["type"], "object");
        assert_eq!(schema["additionalProperties"], false);
        assert_eq!(&schema["required"], required);
        for key in required.as_array().unwrap() {
            assert!(schema["properties"][key.as_str().unwrap()].is_object());
        }
    }
    assert_eq!(
        mcp.tool("load", json!({"path":"mesh.gltf"}))["triangles"],
        1
    );
    assert_eq!(mcp.tool("inspect", json!({}))["vertices"], 3);
    let args = json!({"width":24,"height":32,"output":"frame.png","camera":0,"shading":"flat"});
    assert_eq!(mcp.tool("render", args)["backend"], "cpu");
    let batch = json!({"calls":[{"op":"render","output":"norm.png","pass":"normals","width":32,"height":32}]});
    assert_eq!(mcp.tool("batch", batch)[0]["output"], "norm.png");
    let spin = json!({"frames":3,"output":"spin.png","width":48,"height":32,"orbit_deg":10});
    assert_eq!(mcp.tool("turntable", spin)[1]["orbit_deg"], 130.0);
    for name in [
        "frame.png",
        "norm.png",
        "spin-000.png",
        "spin-001.png",
        "spin-002.png",
    ] {
        assert!(
            fs::read(root.path().join(name))
                .unwrap()
                .starts_with(b"\x89PNG\r\n\x1a\n")
        );
    }
    for invalid in [
        json!({"name":"execute_code","arguments":{}}),
        json!({"name":"inspect","arguments":{"op":"load","path":"mesh.gltf"}}),
        json!({"name":"render","arguments":{"output":"bad.png","code":"sensitive"}}),
    ] {
        let error = mcp.rpc("tools/call", invalid);
        assert_eq!(error["error"]["code"], -32602);
        assert!(!error.to_string().contains("sensitive"));
    }
    let bad = json!({"name":"load","arguments":{"path":"../secret.glb"}});
    assert_eq!(mcp.rpc("tools/call", bad)["result"]["isError"], true);
}

#[test]
fn rejects_traversal_links_and_oversized_assets() {
    let folder = directory();
    let root = folder.path().join("scope");
    fs::create_dir(&root).unwrap();
    fixture(&root);
    let outside = folder.path().join("secret.glb");
    fs::copy(root.join("inline.gltf"), &outside).unwrap();
    fs::hard_link(root.join("inline.gltf"), root.join("linked.gltf")).unwrap();
    fs::File::create(root.join("large.glb"))
        .unwrap()
        .set_len(32 * 1024 * 1024 + 1)
        .unwrap();
    let mut cli = Client::start(&root, false);
    assert_eq!(
        cli.ok(json!({"op":"load","path":"mesh.gltf"}))["triangles"],
        1
    );
    for path in [
        "../secret.glb",
        "..\\secret.glb",
        "linked.gltf",
        "large.glb",
        "mesh.bin",
        "mesh.gltf:secret",
        "https://invalid/a.glb",
        "NUL.gltf",
    ] {
        let result = cli.call(json!({"op":"load","path":path}));
        assert_eq!(result["ok"], false, "accepted {path}");
        assert!(!result.to_string().contains("secret"));
    }
    fs::hard_link(root.join("mesh.bin"), folder.path().join("also.bin")).unwrap();
    assert_eq!(
        cli.call(json!({"op":"load","path":"mesh.gltf"}))["ok"],
        false
    );
    assert_eq!(cli.ok(json!({"op":"inspect"}))["triangles"], 1);
    #[cfg(unix)]
    {
        std::os::unix::fs::symlink(outside, root.join("sym.glb")).unwrap();
        assert_eq!(cli.call(json!({"op":"load","path":"sym.glb"}))["ok"], false);
        std::os::unix::fs::symlink(&root, folder.path().join("alias")).unwrap();
        let status = Command::new(BIN)
            .arg("--root")
            .arg(folder.path().join("alias"))
            .output()
            .unwrap()
            .status;
        assert!(!status.success());
    }
}

#[test]
fn rejects_invalid_input_and_resynchronizes_after_an_oversized_line() {
    for args in [
        vec![],
        vec!["--mcp"],
        vec!["--root", "."],
        vec!["--root", ".."],
        vec!["--eval", "sensitive"],
    ] {
        let result = Command::new(BIN).args(args).output().unwrap();
        assert!(!result.status.success());
        assert!(!String::from_utf8_lossy(&result.stderr).contains("sensitive"));
    }
    let root = directory();
    fixture(root.path());
    let mut cli = Client::start(root.path(), false);
    let load = r#"{"op":"load","path":"inline.gltf"}"#;
    let oversized = format!("{}{load}", " ".repeat(65537));
    assert_eq!(cli.raw(&oversized)["error"], "request exceeds 64 KiB");
    assert_eq!(
        cli.call(json!({"op":"inspect"}))["error"],
        "load a scene first"
    );
    let duplicate = r#"{"op":"load","path":"a.gltf","path":"inline.gltf"}"#;
    for bad in [
        duplicate,
        "[",
        "null",
        "[]",
        r#"{"op":"inspect","token":"sensitive"}"#,
    ] {
        let response = cli.raw(bad);
        assert_eq!(response["ok"], false);
        assert!(!response.to_string().contains("sensitive"));
    }
    let loaded = cli.raw(load);
    assert_eq!(loaded["result"]["triangles"], 1);
    assert!(loaded["result"]["import_ms"].is_number());
    assert_eq!(
        loaded["result"]["bounds"],
        json!([[-1.0, -1.0, 0.0], [1.0, 1.0, 0.0]])
    );
}

#[test]
fn rejects_unknown_render_fields_across_every_operation() {
    let root = directory();
    fixture(root.path());
    let mut cli = Client::start(root.path(), false);
    cli.ok(json!({"op":"load","path":"inline.gltf"}));
    let render = json!({"op":"render","output":"a.png","width":48,"height":32,
        "shading":"flat","pass":"color","orbit_deg":1.5,"camera":0,"backend":"cpu"});
    let mut extra = render.clone();
    extra["code"] = "sensitive".into();
    for bad in [
        extra.clone(),
        json!({"op":"batch","calls":[extra]}),
        json!({"op":"batch","calls":[render],"code":"sensitive"}),
        json!({"op":"turntable","frames":2,"output":"a.png","width":32,"code":"sensitive"}),
        json!({"op":"batch","calls":[{"op":"inspect"}]}),
        json!({"op":"batch","calls":[{"op":"load","path":"mesh.gltf"}]}),
        json!({"op":"load","path":"inline.gltf","token":"sensitive"}),
    ] {
        let result = cli.call(bad);
        assert_eq!(result["error"], "invalid command or arguments", "{result}");
    }
    assert!(!root.path().join("a.png").exists());
    let result = cli.ok(render);
    for field in ["render_ms", "encode_ms", "readback_ms", "write_ms"] {
        assert!(result[field].as_f64().unwrap() >= 0.0);
    }
    assert_eq!(result["width"], 48);
    assert_eq!(result["orbit_deg"], 1.5);
}

#[test]
fn preflights_outputs_and_work_budgets_without_clobbering_files() {
    let root = directory();
    let project = root.path().join("project");
    fs::create_dir(&project).unwrap();
    fixture(&project);
    let existing = project.join("taken.png");
    fs::write(&existing, b"untouched").unwrap();
    let mut cli = Client::start(&project, false);
    cli.ok(json!({"op":"load","path":"mesh.gltf"}));
    let render = json!({"op":"render","output":"first.png","width":36,"height":28});
    for invalid in [
        json!({"output":"../escape.png"}),
        json!({"output":"taken.png"}),
        json!({"output":"FIRST.png"}),
        json!({"output":"CON.png"}),
        json!({"camera":99}),
        json!({"width":2049}),
        json!({"height":0}),
        json!({"orbit_deg":361}),
        json!({"backend":"unknown"}),
    ] {
        let mut second = invalid;
        if second.get("output").is_none() {
            second["output"] = "second.png".into();
        }
        second["op"] = "render".into();
        let bad = json!({"op":"batch","calls":[render,second]});
        assert_eq!(cli.call(bad)["ok"], false);
        assert!(!project.join("first.png").exists());
    }
    for bad in [
        json!({"op":"batch","calls":[]}),
        json!({"op":"turntable","frames":33,"output":"a.png"}),
        json!({"op":"turntable","frames":5,"output":"a.png","width":2048,"height":2048}),
        json!({"op":"render","output":"gpu.png","backend":"gpu","shading":"lit"}),
    ] {
        assert_eq!(cli.call(bad)["ok"], false);
    }
    assert_eq!(fs::read(&existing).unwrap(), b"untouched");
    assert!(!root.path().join("escape.png").exists());
    assert!(!project.join("a-000.png").exists());
    assert!(!project.join("gpu.png").exists());
    let batch = json!({"op":"batch","calls":[render,
        {"op":"render","output":"second.png","pass":"depth","width":24,"height":24}]});
    assert_eq!(cli.ok(batch)[1]["output"], "second.png");
    assert_eq!(cli.call(render)["ok"], false);
}

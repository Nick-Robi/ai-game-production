use crate::commands::{
    BACKENDS, Command, DEFAULT_SIDE, MAX_FRAMES, MAX_PIXELS, MAX_SIDE, Renderer,
};
use crate::scene::MAX_INSPECT_TRIANGLES;
use crate::scope::{MAX_STEM, Scope};
use serde_json::{Map, Value, json};

type Object = Map<String, Value>;
type Fault = (i32, &'static str);
const INVALID_PARAMS: Fault = (-32602, "invalid parameters");
const INVALID_REQUEST: Fault = (-32600, "invalid request");
const VERSIONS: [&str; 4] = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"];

enum State {
    Cli,
    Initial,
    AwaitingNotification,
    Ready,
}

pub struct Session {
    renderer: Renderer,
    state: State,
}

fn failure(id: Value, (code, message): Fault) -> Value {
    json!({"jsonrpc":"2.0", "id":id, "error":{"code":code, "message":message}})
}

fn params(request: &mut Object) -> Result<Object, Fault> {
    let Some(params) = request.remove("params") else {
        return Ok(Object::new());
    };
    let Value::Object(mut p) = params else {
        return Err(INVALID_PARAMS);
    };
    if p.remove("_meta").is_some_and(|v| !v.is_object()) {
        return Err(INVALID_PARAMS);
    }
    Ok(p)
}

impl Session {
    pub fn new(scope: Scope, mcp: bool) -> Self {
        Self {
            renderer: Renderer::new(scope),
            state: if mcp { State::Initial } else { State::Cli },
        }
    }

    pub fn respond(&mut self, input: Result<Value, &'static str>) -> Option<Value> {
        if matches!(self.state, State::Cli) {
            let result = input
                .and_then(Command::parse)
                .map_err(String::from)
                .and_then(|command| self.renderer.execute(command));
            return Some(match result {
                Ok(value) => json!({"ok":true, "result":value}),
                Err(error) => json!({"ok":false, "error":error}),
            });
        }
        let mut request = match input {
            Ok(Value::Object(v)) => v,
            Ok(_) => return Some(failure(Value::Null, INVALID_REQUEST)),
            Err(e) => return Some(failure(Value::Null, (-32700, e))),
        };
        let Some(Value::String(method)) = request.remove("method") else {
            return Some(failure(Value::Null, INVALID_REQUEST));
        };
        let id = request.remove("id");
        let arguments = params(&mut request);
        if request.remove("jsonrpc").as_ref().and_then(Value::as_str) != Some("2.0")
            || !request.is_empty()
        {
            return Some(failure(Value::Null, INVALID_REQUEST));
        }
        let Some(id) = id else {
            if method == "notifications/initialized"
                && matches!(self.state, State::AwaitingNotification)
                && arguments.is_ok_and(|a| a.is_empty())
            {
                self.state = State::Ready;
            }
            return None;
        };
        if !id.is_u64() && !id.is_i64() && !id.is_string() {
            return Some(failure(Value::Null, INVALID_REQUEST));
        }
        let result = arguments.and_then(|args| self.rpc(&method, args));
        Some(match result {
            Ok(body) => json!({"jsonrpc":"2.0", "id":id, "result":body}),
            Err(error) => failure(id, error),
        })
    }

    fn rpc(&mut self, method: &str, args: Object) -> Result<Value, Fault> {
        match method {
            "ping" if args.is_empty() => Ok(json!({})),
            "initialize" if matches!(self.state, State::Initial) => {
                let result = initialize(args)?;
                self.state = State::AwaitingNotification;
                Ok(result)
            }
            "initialize" | "notifications/initialized" => Err(INVALID_REQUEST),
            _ if !matches!(self.state, State::Ready) => Err((-32002, "server not initialized")),
            "tools/list" if args.is_empty() => Ok(json!({"tools":tools()})),
            "tools/call" => {
                let command = parse_call(args)?;
                let (text, failed) = match self.renderer.execute(command) {
                    Ok(result) => (result.to_string(), false),
                    Err(error) => (error, true),
                };
                Ok(json!({"isError":failed, "content":[{"type":"text","text":text}]}))
            }
            "ping" | "tools/list" => Err(INVALID_PARAMS),
            _ => Err((-32601, "method not found")),
        }
    }
}

fn initialize(args: Object) -> Result<Value, Fault> {
    let requested = args
        .get("protocolVersion")
        .and_then(Value::as_str)
        .ok_or(INVALID_PARAMS)?;
    let client = args
        .get("clientInfo")
        .and_then(Value::as_object)
        .ok_or(INVALID_PARAMS)?;
    if args.len() != 3
        || !args.get("capabilities").is_some_and(Value::is_object)
        || !["name", "version"].iter().all(|&k| {
            client
                .get(k)
                .and_then(Value::as_str)
                .is_some_and(|s| !s.is_empty())
        })
        || requested.is_empty()
    {
        return Err(INVALID_PARAMS);
    }
    let version = if VERSIONS.contains(&requested) {
        requested
    } else {
        VERSIONS[0]
    };
    Ok(json!({
        "protocolVersion":version, "capabilities":{"tools":{"listChanged":false}},
        "serverInfo":{"name":"studio-render","version":env!("CARGO_PKG_VERSION")}
    }))
}

fn parse_call(mut params: Object) -> Result<Command, Fault> {
    let name = params.remove("name").ok_or(INVALID_PARAMS)?;
    let mut args = match params.remove("arguments") {
        Some(Value::Object(map)) => map,
        None => Object::new(),
        _ => return Err(INVALID_PARAMS),
    };
    if !params.is_empty() || !name.is_string() || args.insert("op".into(), name).is_some() {
        return Err(INVALID_PARAMS);
    }
    Command::parse(Value::Object(args)).map_err(|_| INVALID_PARAMS)
}

fn schema(properties: Value, required: &[&str]) -> Value {
    json!({"type":"object","properties":properties,"required":required,"additionalProperties":false})
}

fn sampled(mut properties: Value, required: &[&str]) -> Value {
    properties["animation"] = json!({
        "type":"integer","minimum":0,
        "description":"Zero-based clip index. Omit both animation and time for the rest pose."
    });
    properties["time"] = json!({
        "type":"number","minimum":0,"maximum":f64::from(f32::MAX),
        "description":"Seconds from the clip timeline origin. Each channel holds its first and last keys outside its range."
    });
    let mut input = schema(properties, required);
    input["dependentRequired"] = json!({"animation":["time"],"time":["animation"]});
    input
}

fn render_schema(properties: Value, required: &[&str]) -> Value {
    let mut input = sampled(properties, required);
    input["if"] = json!({"required":["antialias"],"properties":{"antialias":{"const":true}}});
    input["then"] = json!({"properties":{
        "backend":{"const":"cpu"}, "pass":{"const":"color"},
        "width":{"maximum":MAX_SIDE / 2}, "height":{"maximum":MAX_SIDE / 2}
    }});
    input
}

fn tool(name: &str, description: &str, input: Value) -> Value {
    json!({"name":name,"description":description,"inputSchema":input})
}

fn filename(stem: usize, extension: &str) -> Value {
    let pattern = format!(
        r"^(?!.*\.\.)[A-Za-z0-9][A-Za-z0-9_.-]{{0,{}}}\.{}$",
        stem - 1,
        extension
    );
    json!({"type":"string","pattern":pattern,"description":"Local leaf name. Windows device names are reserved."})
}

fn tools() -> Vec<Value> {
    let side = json!({"type":"integer","minimum":1,"maximum":MAX_SIDE,"default":DEFAULT_SIDE});
    let render = json!({
        "output":filename(MAX_STEM, "png"),
        "backend":{"type":"string","enum":BACKENDS,"default":"cpu","description":"Optional GPU backend supports flat color only."},
        "width":side, "height":side,
        "antialias":{"type":"boolean","default":false,
            "description":format!("CPU color only, up to {} pixels per side. Each output pixel counts as four samples toward the combined pixel limit.", MAX_SIDE / 2)},
        "camera":{"type":"integer","minimum":0,"default":0,"description":"Zero-based camera in the scene."},
        "shading":{"type":"string","enum":["flat","lit","shadowed"],"default":"flat"},
        "pass":{"type":"string","enum":["color","depth","normals","ids"],"default":"color"},
        "orbit_deg":{"type":"number","minimum":-360,"maximum":360,"default":0}
    });
    let mut batch_item = render.clone();
    batch_item["op"] = json!({"type":"string","const":"render"});
    let batch = json!({"calls":{
        "type":"array", "minItems":1, "maxItems":MAX_FRAMES,
        "items":render_schema(batch_item, &["op","output"])
    }});
    let inspect = json!({"mesh_node":{
        "type":"integer","minimum":0,
        "description":format!("Node index from mesh_nodes. Return world-space corners of up to {MAX_INSPECT_TRIANGLES} triangles.")
    }});
    let mut turntable = render.clone();
    turntable["output"] = filename(MAX_STEM - 4, "png");
    turntable["frames"] = json!({"type":"integer","minimum":2,"maximum":MAX_FRAMES});
    vec![
        tool(
            "load",
            "Load a local glTF or GLB, report clips and replace the resident scene on success. Inputs total at most 32 MiB.",
            schema(
                json!({
                    "path":filename(MAX_STEM, "(glb|gltf)"),
                    "materials":{"type":"boolean","default":false,
                        "description":"CPU material preview for self-contained scenes with embedded PNG textures and direct lighting."}
                }),
                &["path"],
            ),
        ),
        tool(
            "inspect",
            "Report geometry, bounds and diagnostics for the rest pose or a sampled pose.",
            sampled(inspect, &[]),
        ),
        tool(
            "render",
            "Render a new PNG in the project directory. CPU by default.",
            render_schema(render, &["output"]),
        ),
        tool(
            "batch",
            &format!("Render multiple new PNGs, up to {MAX_PIXELS} combined pixels."),
            schema(batch, &["calls"]),
        ),
        tool(
            "turntable",
            &format!(
                "Orbit the scene once. Output a.png creates a-000.png onward, up to {MAX_PIXELS} combined pixels."
            ),
            render_schema(turntable, &["output", "frames"]),
        ),
    ]
}

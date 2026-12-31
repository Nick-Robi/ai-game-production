use crate::raster;
use crate::scene::Scene;
use crate::scope::Scope;
use serde::{Deserialize, Deserializer, Serialize};
use serde_json::{Value, json};
use std::collections::HashSet;
use std::time::Instant;

pub const MAX_SIDE: u32 = 2048;
pub const MAX_FRAMES: usize = 32;
pub const MAX_PIXELS: u64 = 16 * 1024 * 1024;
pub const DEFAULT_SIDE: u32 = 384;
pub const BACKENDS: &[&str] = &[
    "cpu",
    #[cfg(feature = "gpu")]
    "gpu",
];

#[derive(Clone, Copy, Default, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
enum Backend {
    #[default]
    Cpu,
    #[cfg(feature = "gpu")]
    Gpu,
}

impl Backend {
    fn render(self, scene: &Scene, view: &View) -> Result<raster::Frame, String> {
        match self {
            Self::Cpu => raster::render(scene, view),
            #[cfg(feature = "gpu")]
            Self::Gpu => crate::gpu::render(scene, view),
        }
    }

    fn adapter(self) -> Option<String> {
        match self {
            Self::Cpu => None,
            #[cfg(feature = "gpu")]
            Self::Gpu => crate::gpu::adapter(),
        }
    }
}

#[derive(Clone, Copy, Debug, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum Shading {
    Flat,
    Lit,
    Shadowed,
}

#[derive(Clone, Copy, Debug, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum Pass {
    Color,
    Depth,
    Normals,
    Ids,
}

#[derive(Clone, Copy, Debug, Deserialize, PartialEq)]
#[serde(default, deny_unknown_fields)]
pub struct View {
    pub camera: usize,
    pub width: u32,
    pub height: u32,
    pub antialias: bool,
    pub shading: Shading,
    pub pass: Pass,
    pub orbit_deg: f32,
}

impl Default for View {
    fn default() -> Self {
        Self {
            camera: 0,
            width: DEFAULT_SIDE,
            height: DEFAULT_SIDE,
            antialias: false,
            shading: Shading::Flat,
            pass: Pass::Color,
            orbit_deg: 0.0,
        }
    }
}

impl View {
    pub(crate) fn raster_size(&self) -> Result<(u32, u32), String> {
        if self.antialias && self.pass != Pass::Color {
            return Err("antialiasing requires a color pass".into());
        }
        let scale = if self.antialias { 2 } else { 1 };
        let limit = MAX_SIDE / scale;
        if !(1..=limit).contains(&self.width) || !(1..=limit).contains(&self.height) {
            return Err(format!("dimensions must be between 1 and {limit}"));
        }
        if !(-360.0..=360.0).contains(&self.orbit_deg) {
            return Err("orbit_deg must be between -360 and 360".into());
        }
        Ok((self.width * scale, self.height * scale))
    }

    pub(crate) fn pixels(&self) -> Result<u64, String> {
        let (width, height) = self.raster_size()?;
        Ok(u64::from(width) * u64::from(height))
    }
}

fn supplied<'de, T: Deserialize<'de>, D: Deserializer<'de>>(
    decoder: D,
) -> Result<Option<T>, D::Error> {
    T::deserialize(decoder).map(Some)
}

#[derive(Deserialize)]
struct Selection {
    #[serde(default, deserialize_with = "supplied")]
    animation: Option<usize>,
    #[serde(default, deserialize_with = "supplied")]
    time: Option<f64>,
}

#[derive(Clone, Copy, PartialEq, Deserialize)]
#[serde(try_from = "Selection")]
enum Sample {
    Rest,
    At { animation: usize, time: f64 },
}

impl TryFrom<Selection> for Sample {
    type Error = &'static str;

    fn try_from(input: Selection) -> Result<Self, Self::Error> {
        match (input.animation, input.time) {
            (None, None) => Ok(Self::Rest),
            (Some(animation), Some(time)) if (0.0..=f64::from(f32::MAX)).contains(&time) => {
                Ok(Self::At { animation, time })
            }
            _ => Err("expected animation and a nonnegative time in seconds"),
        }
    }
}

impl Sample {
    fn annotate(self, result: &mut Value, sample_ms: f64) {
        if let Self::At { animation, time } = self {
            result["animation"] = json!(animation);
            result["time"] = json!(time);
            result["sample_ms"] = json!(sample_ms);
        }
    }
}

#[derive(Default)]
struct Snapshot(Option<(Sample, Scene)>);

impl Snapshot {
    fn evaluate<'a>(
        &'a mut self,
        base: &'a Scene,
        sample: Sample,
    ) -> Result<(&'a Scene, f64), String> {
        let Sample::At { animation, time } = sample else {
            return Ok((base, 0.0));
        };
        let mut sample_ms = 0.0;
        if self.0.as_ref().is_none_or(|(last, _)| *last != sample) {
            self.0 = None;
            let start = Instant::now();
            let scene = base.sample(animation, time as f32)?;
            sample_ms = start.elapsed().as_secs_f64() * 1000.0;
            self.0 = Some((sample, scene));
        }
        let (_, scene) = self.0.as_ref().ok_or("missing sample")?;
        Ok((scene, sample_ms))
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Render {
    output: String,
    #[serde(default)]
    backend: Backend,
    #[serde(flatten)]
    sample: Sample,
    #[serde(flatten)]
    view: View,
}

#[derive(Deserialize)]
#[serde(tag = "op", rename_all = "lowercase")]
enum BatchItem {
    Render(Render),
}

#[derive(Deserialize)]
#[serde(tag = "op", rename_all = "lowercase", deny_unknown_fields)]
enum Request {
    Load {
        path: String,
        #[serde(default)]
        materials: bool,
    },
    Inspect {
        #[serde(default, deserialize_with = "supplied")]
        mesh_node: Option<usize>,
        #[serde(flatten)]
        sample: Sample,
    },
    Render(Render),
    Batch {
        calls: Vec<BatchItem>,
    },
    Turntable {
        frames: usize,
        output: String,
        #[serde(default)]
        backend: Backend,
        #[serde(flatten)]
        sample: Sample,
        #[serde(flatten)]
        view: View,
    },
}

pub struct Command(Request);

impl Command {
    pub fn parse(value: Value) -> Result<Self, &'static str> {
        serde_json::from_value(value)
            .map(Self)
            .map_err(|_| "invalid command or arguments")
    }
}

pub struct Renderer {
    scope: Scope,
    scene: Option<Scene>,
}

impl Renderer {
    pub fn new(scope: Scope) -> Self {
        Self { scope, scene: None }
    }

    fn scene(&self) -> Result<&Scene, String> {
        self.scene
            .as_ref()
            .ok_or_else(|| "load a scene first".into())
    }

    pub fn execute(&mut self, command: Command) -> Result<Value, String> {
        match command.0 {
            Request::Load { path, materials } => {
                let start = Instant::now();
                let scene = self.scope.load(&path, materials)?;
                let import_ms = start.elapsed().as_secs_f64() * 1000.0;
                let mut result = scene.inspect();
                result["import_ms"] = json!(import_ms);
                self.scene = Some(scene);
                Ok(result)
            }
            Request::Inspect { mesh_node, sample } => {
                let mut snapshot = Snapshot::default();
                let (scene, sample_ms) = snapshot.evaluate(self.scene()?, sample)?;
                let mut result = scene.inspect();
                if let Some(node) = mesh_node {
                    result["mesh"] = scene.inspect_mesh(node)?;
                }
                sample.annotate(&mut result, sample_ms);
                Ok(result)
            }
            Request::Render(render) => {
                let mut results = self.render(&[render])?;
                results.pop().ok_or_else(|| "missing frame".into())
            }
            Request::Batch { calls } => {
                if !(1..=MAX_FRAMES).contains(&calls.len()) {
                    return Err("expected 1 to 32 render calls".into());
                }
                let items: Vec<_> = calls
                    .into_iter()
                    .map(|BatchItem::Render(item)| item)
                    .collect();
                self.render(&items).map(Value::Array)
            }
            Request::Turntable {
                frames,
                output,
                backend,
                sample,
                view,
            } => {
                if !(2..=MAX_FRAMES).contains(&frames) {
                    return Err("expected 2 to 32 turntable frames".into());
                }
                view.pixels()?;
                let stem = crate::scope::png_stem(&output)?;
                let items: Vec<_> = (0..frames)
                    .map(|i| {
                        let angle = view.orbit_deg + 360.0 * i as f32 / frames as f32;
                        Render {
                            output: format!("{stem}-{i:03}.png"),
                            backend,
                            sample,
                            view: View {
                                orbit_deg: angle % 360.0,
                                ..view
                            },
                        }
                    })
                    .collect();
                self.render(&items).map(Value::Array)
            }
        }
    }

    fn render(&self, items: &[Render]) -> Result<Vec<Value>, String> {
        let scene = self.scene()?;
        let mut outputs = Vec::with_capacity(items.len());
        let mut names = HashSet::new();
        let mut pixels = 0;
        for item in items {
            if item.view.antialias && item.backend != Backend::Cpu {
                return Err("antialiasing requires CPU".into());
            }
            pixels += item.view.pixels()?;
            if pixels > MAX_PIXELS {
                return Err("combined frame pixel limit exceeded".into());
            }
            if !names.insert(item.output.to_ascii_lowercase()) {
                return Err("duplicate output".into());
            }
            outputs.push(self.scope.output(&item.output)?);
        }
        let mut snapshot = Snapshot::default();
        let mut frames = Vec::with_capacity(items.len());
        for item in items {
            let (pose, sample_ms) = snapshot.evaluate(scene, item.sample)?;
            frames.push((item.backend.render(pose, &item.view)?, sample_ms));
        }
        let mut results = Vec::with_capacity(frames.len());
        for ((output, (frame, sample_ms)), item) in outputs.into_iter().zip(frames).zip(items) {
            let start = Instant::now();
            output.write(&frame.png)?;
            let write_ms = start.elapsed().as_secs_f64() * 1000.0;
            let mut result = json!({
                "output": item.output, "bytes": frame.png.len(), "backend": item.backend,
                "adapter": item.backend.adapter(),
                "camera": item.view.camera, "orbit_deg": item.view.orbit_deg,
                "width": item.view.width, "height": item.view.height,
                "render_ms": frame.render_ms, "readback_ms": frame.readback_ms,
                "encode_ms": frame.encode_ms, "write_ms": write_ms
            });
            if item.view.antialias {
                result["antialias"] = json!(true);
            }
            item.sample.annotate(&mut result, sample_ms);
            results.push(result);
        }
        Ok(results)
    }
}

use crate::commands::{Pass, Shading, View};
use crate::{passes, raster::Frame, scene::Scene};
use std::sync::{OnceLock, mpsc};
use std::time::{Duration, Instant};
use visibility::charge;
use wgpu::util::{BufferInitDescriptor, DeviceExt};
use wgpu::{self as w, BufferUsages, TextureFormat, TextureUsages};

mod visibility;

const COLOR: TextureFormat = TextureFormat::Rgba8UnormSrgb;
const DEPTH: TextureFormat = TextureFormat::Depth32Float;
const TIMEOUT: Duration = Duration::from_secs(30);
const SHADER: &str = r#"
struct Varying {
    @builtin(position) position: vec4f,
    @location(0) @interpolate(flat) surface: vec4f,
}
@vertex fn vertex(@location(0) clip: vec4f, @location(1) material: vec4f) -> Varying {
    return Varying(clip, material);
}
@fragment fn fragment(input: Varying, @builtin(front_facing) front: bool) -> @location(0) vec4f {
    if !front && input.surface.w == 0.0 { discard; }
    return vec4f(input.surface.rgb, 1.0);
}
"#;

struct Device {
    device: w::Device,
    queue: w::Queue,
    pipeline: w::RenderPipeline,
    description: String,
}

static GPU: OnceLock<Result<Device, String>> = OnceLock::new();

pub fn adapter() -> Option<String> {
    Some(GPU.get()?.as_ref().ok()?.description.clone())
}

impl Device {
    fn new() -> Result<Self, String> {
        let instance = w::Instance::new(w::InstanceDescriptor::new_without_display_handle());
        let adapter = pollster::block_on(instance.request_adapter(&w::RequestAdapterOptions {
            power_preference: w::PowerPreference::HighPerformance,
            ..Default::default()
        }))
        .map_err(|_| "no offscreen adapter")?;
        let info = adapter.get_info();
        if info.device_type == w::DeviceType::Cpu {
            return Err("hardware adapter required for GPU backend".into());
        }
        let description = format!(
            "{} {:?} {} {}",
            info.name, info.backend, info.driver, info.driver_info
        );
        let (device, queue) =
            pollster::block_on(adapter.request_device(&w::DeviceDescriptor::default()))
                .map_err(|_| "cannot open offscreen device")?;
        let module = device.create_shader_module(w::ShaderModuleDescriptor {
            label: None,
            source: w::ShaderSource::Wgsl(SHADER.into()),
        });
        let pipeline = device.create_render_pipeline(&w::RenderPipelineDescriptor {
            label: None,
            layout: None,
            vertex: w::VertexState {
                module: &module,
                entry_point: Some("vertex"),
                compilation_options: Default::default(),
                buffers: &[Some(w::VertexBufferLayout {
                    array_stride: 32,
                    step_mode: w::VertexStepMode::Vertex,
                    attributes: &w::vertex_attr_array![0 => Float32x4, 1 => Float32x4],
                })],
            },
            primitive: w::PrimitiveState::default(),
            depth_stencil: Some(w::DepthStencilState {
                format: DEPTH,
                depth_write_enabled: Some(true),
                depth_compare: Some(w::CompareFunction::Less),
                stencil: Default::default(),
                bias: Default::default(),
            }),
            multisample: Default::default(),
            fragment: Some(w::FragmentState {
                module: &module,
                entry_point: Some("fragment"),
                compilation_options: Default::default(),
                targets: &[Some(COLOR.into())],
            }),
            multiview_mask: None,
            cache: None,
        });
        Ok(Self {
            device,
            queue,
            pipeline,
            description,
        })
    }

    fn texture(&self, size: w::Extent3d, format: TextureFormat) -> w::Texture {
        self.device.create_texture(&w::TextureDescriptor {
            label: None,
            size,
            format,
            mip_level_count: 1,
            sample_count: 1,
            dimension: w::TextureDimension::D2,
            usage: TextureUsages::RENDER_ATTACHMENT | TextureUsages::COPY_SRC,
            view_formats: &[],
        })
    }

    fn finish(&self) -> Result<(), String> {
        self.device
            .poll(w::PollType::Wait {
                submission_index: None,
                timeout: Some(TIMEOUT),
            })
            .map(|_| ())
            .map_err(|_| "device submission did not complete".into())
    }

    fn draw(&self, size: w::Extent3d, data: &[[f32; 8]]) -> Result<w::Texture, String> {
        let color = self.texture(size, COLOR);
        let depth = self.texture(size, DEPTH);
        let mut encoder = self.device.create_command_encoder(&Default::default());
        {
            let mut pass = encoder.begin_render_pass(&w::RenderPassDescriptor {
                color_attachments: &[Some(w::RenderPassColorAttachment {
                    view: &color.create_view(&Default::default()),
                    depth_slice: None,
                    resolve_target: None,
                    ops: w::Operations {
                        load: w::LoadOp::Clear(w::Color::TRANSPARENT),
                        store: w::StoreOp::Store,
                    },
                })],
                depth_stencil_attachment: Some(w::RenderPassDepthStencilAttachment {
                    view: &depth.create_view(&Default::default()),
                    depth_ops: Some(w::Operations {
                        load: w::LoadOp::Clear(1.0),
                        store: w::StoreOp::Discard,
                    }),
                    stencil_ops: None,
                }),
                ..Default::default()
            });
            if !data.is_empty() {
                let buffer = self.device.create_buffer_init(&BufferInitDescriptor {
                    label: None,
                    contents: bytemuck::cast_slice(data),
                    usage: BufferUsages::VERTEX,
                });
                pass.set_pipeline(&self.pipeline);
                pass.set_vertex_buffer(0, buffer.slice(..));
                pass.draw(0..data.len() as u32, 0..1);
            }
        }
        self.queue.submit([encoder.finish()]);
        self.finish()?;
        Ok(color)
    }

    fn read(&self, color: w::Texture) -> Result<Vec<u8>, String> {
        let row = 4 * color.width();
        let stride = row.next_multiple_of(w::COPY_BYTES_PER_ROW_ALIGNMENT);
        let buffer = self.device.create_buffer(&w::BufferDescriptor {
            label: None,
            size: u64::from(stride) * u64::from(color.height()),
            usage: BufferUsages::MAP_READ | BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let mut encoder = self.device.create_command_encoder(&Default::default());
        encoder.copy_texture_to_buffer(
            color.as_image_copy(),
            w::TexelCopyBufferInfo {
                buffer: &buffer,
                layout: w::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(stride),
                    rows_per_image: None,
                },
            },
            color.size(),
        );
        self.queue.submit([encoder.finish()]);
        let (tx, rx) = mpsc::channel();
        let slice = buffer.slice(..);
        slice.map_async(w::MapMode::Read, move |result| {
            let _ = tx.send(result);
        });
        self.finish()?;
        rx.recv_timeout(TIMEOUT)
            .map_err(|_| "GPU readback timeout")?
            .map_err(|_| "GPU mapping failed")?;
        let bytes = slice
            .get_mapped_range()
            .map_err(|_| "invalid readback range")?;
        let mut pixels = Vec::with_capacity((row * color.height()) as usize);
        for line in bytes.chunks_exact(stride as usize) {
            pixels.extend_from_slice(&line[..row as usize]);
        }
        drop(bytes);
        buffer.unmap();
        Ok(pixels)
    }
}

pub fn render(scene: &Scene, view: &View) -> Result<Frame, String> {
    view.pixels()?;
    if scene.profile.is_some() {
        return Err("material previews require CPU".into());
    }
    if view.pass != Pass::Color || view.shading != Shading::Flat {
        return Err("GPU supports only flat color".into());
    }
    let start = Instant::now();
    let vp = scene.view_projection(
        view.camera,
        view.width as f32 / view.height as f32,
        view.orbit_deg,
    )?;
    let size = glam::Vec2::new(view.width as f32, view.height as f32);
    let mut remaining = 64 * 1024 * 1024;
    let mut data = Vec::with_capacity(scene.geometry.faces.len() * 3);
    for tri in &scene.geometry.faces {
        if tri.surface.visible {
            let [r, g, b] = tri.surface.color.to_array();
            let corners = tri.vertices.map(|p| vp * p.world.extend(1.0));
            if !charge(&mut remaining, corners, size)? {
                continue;
            }
            for clip in corners {
                let [x, y, z, w] = clip.to_array();
                data.push([x, y, z, w, r, g, b, f32::from(tri.surface.double_sided)]);
            }
        }
    }
    let size = w::Extent3d {
        width: view.width,
        height: view.height,
        depth_or_array_layers: 1,
    };
    let gpu = GPU
        .get_or_init(Device::new)
        .as_ref()
        .map_err(Clone::clone)?;
    let color = gpu.draw(size, &data)?;
    let render_ms = start.elapsed().as_secs_f64() * 1000.0;
    let read = Instant::now();
    let rgba = gpu.read(color)?;
    let readback_ms = read.elapsed().as_secs_f64() * 1000.0;
    let encode = Instant::now();
    let png = passes::encode(view, &rgba)?;
    let encode_ms = encode.elapsed().as_secs_f64() * 1000.0;
    Ok(Frame {
        png,
        render_ms,
        readback_ms,
        encode_ms,
    })
}

#[cfg(test)]
mod tests {
    use super::charge;
    use glam::{Vec2, Vec4};

    #[test]
    fn bounds_gpu_work_before_submission() {
        let size = Vec2::new(100., 50.);
        let mut remaining = 5000;
        let tri = [Vec4::new(-1., -1., 0., 1.), Vec4::ONE, Vec4::Y + Vec4::W];
        assert!(charge(&mut remaining, tri, size).is_ok());
        assert!(charge(&mut remaining, tri, size).is_err());
        assert!(charge(&mut remaining, [Vec4::ZERO; 3], size).is_err());
        assert!(charge(&mut remaining, [Vec4::NAN; 3], size).is_err());
    }
}

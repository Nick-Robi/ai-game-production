use crate::pose::Pose;
use crate::source::Asset;
use glam::{Quat, Vec3, Vec4};
use gltf::accessor::{DataType, Dimensions};
use gltf::animation::{Channel, Interpolation, Property, util::ReadOutputs};
use serde_json::Value;

pub struct Track {
    node: usize,
    property: Property,
    interpolation: Interpolation,
    times: Vec<f32>,
    values: Vec<f32>,
    width: usize,
}

fn bound(value: &Option<Value>) -> Option<f32> {
    let [number] = value.as_ref()?.as_array()?.as_slice() else {
        return None;
    };
    number.as_f64().map(|v| v as f32)
}

fn layout(channel: &Channel, remaining: &mut usize) -> Result<usize, String> {
    let sampler = channel.sampler();
    let input = sampler.input();
    let output = sampler.output();
    let property = channel.target().property();
    let (dimension, elements) = match property {
        Property::Translation | Property::Scale => (Dimensions::Vec3, 1),
        Property::Rotation => (Dimensions::Vec4, 1),
        Property::MorphTargetWeights => {
            let count = channel
                .target()
                .node()
                .mesh()
                .and_then(|mesh| mesh.primitives().next())
                .map_or(0, |primitive| primitive.morph_targets().len());
            (Dimensions::Scalar, count)
        }
    };
    let cubic = sampler.interpolation() == Interpolation::CubicSpline;
    let keys = input.count() * if cubic { 3 } else { 1 };
    let valid_format = match (output.data_type(), output.normalized()) {
        (DataType::F32, false) => true,
        (DataType::I8 | DataType::U8 | DataType::I16 | DataType::U16, true) => {
            matches!(property, Property::Rotation | Property::MorphTargetWeights)
        }
        _ => false,
    };
    if input.data_type() != DataType::F32
        || input.normalized()
        || input.dimensions() != Dimensions::Scalar
        || (cubic && input.count() < 2)
        || !valid_format
        || output.dimensions() != dimension
        || keys.checked_mul(elements) != Some(output.count())
        || [input.clone(), output.clone()]
            .iter()
            .any(|a| a.view().is_none_or(|v| v.stride().is_some()))
    {
        return Err("invalid animation sampler layout".into());
    }
    let components = input.count() + output.count() * dimension.multiplicity();
    *remaining = remaining
        .checked_sub(components)
        .ok_or("animation decode budget exceeded")?;
    Ok(elements * dimension.multiplicity())
}

impl Track {
    pub fn read(channel: Channel, asset: &Asset, remaining: &mut usize) -> Result<Self, String> {
        let width = layout(&channel, remaining)?;
        let reader = channel.reader(|b| asset.buffers.get(b.index()).map(Vec::as_slice));
        let sampler = channel.sampler();
        let input = sampler.input();
        let bounds = &asset.doc.as_json().accessors[input.index()];
        let times: Vec<_> = reader
            .read_inputs()
            .ok_or("invalid animation input")?
            .collect();
        if times.len() != input.count()
            || times.iter().any(|&t| !(0.0..=1e9).contains(&t))
            || times.windows(2).any(|w| w[0] >= w[1])
            || bound(&bounds.min) != times.first().copied()
            || bound(&bounds.max) != times.last().copied()
        {
            return Err("invalid animation times or bounds".into());
        }
        let output = sampler.output();
        let components = output.count() * output.dimensions().multiplicity();
        let mut values = Vec::with_capacity(components);
        match reader.read_outputs().ok_or("invalid animation output")? {
            ReadOutputs::Translations(v) | ReadOutputs::Scales(v) => values.extend(v.flatten()),
            ReadOutputs::Rotations(v) => values.extend(v.into_f32().flatten()),
            ReadOutputs::MorphTargetWeights(v) => values.extend(v.into_f32()),
        }
        if values.len() != components || !values.iter().all(|x| x.abs() <= 1e9) {
            return Err("invalid animation values".into());
        }
        let property = channel.target().property();
        let interpolation = sampler.interpolation();
        if property == Property::Rotation {
            let tolerance = match output.data_type() {
                DataType::I8 | DataType::U8 => 0.02,
                _ => 0.001,
            };
            let cubic = interpolation == Interpolation::CubicSpline;
            for key in values
                .as_chunks::<4>()
                .0
                .iter()
                .skip(usize::from(cubic))
                .step_by(if cubic { 3 } else { 1 })
            {
                if (Vec4::from_slice(key).length_squared() - 1.0).abs() > tolerance {
                    return Err("invalid animation quaternion".into());
                }
            }
        }
        Ok(Self {
            node: channel.target().node().index(),
            property,
            interpolation,
            times,
            values,
            width,
        })
    }

    pub fn range(&self) -> (f32, f32) {
        (self.times[0], self.times[self.times.len() - 1])
    }

    pub fn apply(&self, time: f32, nodes: &mut [Pose]) -> Result<(), String> {
        let pose = nodes.get_mut(self.node).ok_or("missing animation target")?;
        let mut vector = [0.0; 4];
        let result = match self.property {
            Property::Translation | Property::Scale => &mut vector[..3],
            Property::Rotation => &mut vector[..],
            Property::MorphTargetWeights => pose.weights.as_mut_slice(),
        };
        if result.len() != self.width {
            return Err("animation target size mismatch".into());
        }
        self.sample(time, result);
        if !result.iter().all(|v| v.abs() <= 1e9) {
            return Err("invalid interpolated values".into());
        }
        match self.property {
            Property::Translation => pose.translation = Vec3::from_slice(result),
            Property::Scale => pose.scale = Vec3::from_slice(result),
            Property::Rotation => {
                let unit = Vec4::from_slice(result)
                    .try_normalize()
                    .ok_or("degenerate rotation")?;
                pose.rotation = Quat::from_array(unit.to_array());
            }
            Property::MorphTargetWeights => {}
        }
        Ok(())
    }

    fn row(&self, index: usize) -> &[f32] {
        &self.values[index * self.width..(index + 1) * self.width]
    }

    fn sample(&self, time: f32, result: &mut [f32]) {
        let next = self.times.partition_point(|&t| t <= time);
        let left = next.saturating_sub(1);
        let cubic = self.interpolation == Interpolation::CubicSpline;
        let row = if cubic { left * 3 + 1 } else { left };
        let a = self.row(row);
        if self.interpolation == Interpolation::Step
            || time <= self.times[left]
            || next == self.times.len()
        {
            result.copy_from_slice(a);
            return;
        }
        let dt = self.times[next] - self.times[left];
        let u = (time - self.times[left]) / dt;
        let v = 1.0 - u;
        if cubic {
            let outgoing = self.row(row + 1);
            let incoming = self.row(row + 2);
            let b = self.row(row + 3);
            for (i, x) in result.iter_mut().enumerate() {
                *x = v * v * ((1.0 + 2.0 * u) * a[i] + u * dt * outgoing[i])
                    + u * u * ((1.0 + 2.0 * v) * b[i] - v * dt * incoming[i]);
            }
        } else {
            let b = self.row(row + 1);
            if self.property == Property::Rotation {
                let q0 = Quat::from_slice(a).normalize();
                let q1 = Quat::from_slice(b).normalize();
                result.copy_from_slice(&q0.slerp(q1, u).to_array());
            } else {
                for (i, x) in result.iter_mut().enumerate() {
                    *x = v * a[i] + u * b[i];
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exact_rotation_keys_replay_identically() {
        for ([z, w], [next_z, next_w]) in [
            ([0.241922, 0.9702957], [0.2394754, 0.97090244]),
            ([-0.6225147, 0.7826081], [-0.61947566, 0.7850158]),
            ([-0.64944816, 0.7604059], [-0.6499396, 0.7599859]),
            ([0.6001, 0.8], [0., 1.]),
        ] {
            let key = [0., 0., z, w];
            let next = [0., 0., next_z, next_w];
            let keys = [key, next, key, next, key];
            let track = Track {
                node: 0,
                property: Property::Rotation,
                interpolation: Interpolation::Linear,
                times: vec![0., 0.25, 0.5, 0.75, 1.],
                values: keys.as_flattened().to_vec(),
                width: 4,
            };
            let mut nodes = [Pose {
                translation: Vec3::ZERO,
                rotation: Quat::IDENTITY,
                scale: Vec3::ONE,
                weights: vec![],
            }];
            track.apply(1., &mut nodes).unwrap();
            let end = nodes[0].rotation;
            assert!(end.is_normalized());
            for time in [0., 0.5, 1.] {
                track.apply(time, &mut nodes).unwrap();
                assert_eq!(nodes[0].rotation, end);
                let mut sample = [0.; 4];
                track.sample(time, &mut sample);
                assert_eq!(sample, key);
            }
        }
    }
}

#![forbid(unsafe_code)]

mod animation;
mod brdf;
mod channels;
mod commands;
mod deform;
mod geometry;
#[cfg(feature = "gpu")]
mod gpu;
mod material;
mod passes;
mod pose;
mod protocol;
mod raster;
mod scene;
mod scope;
mod shadow;
mod skin;
mod source;
mod texture;

use protocol::Session;
use scope::Scope;
use serde::de::{self, Deserialize, Deserializer, MapAccess, SeqAccess, Visitor};
use serde_json::{Map, Value};
use std::fmt;
use std::io::{self, BufRead, Read, Write};
use std::path::PathBuf;
use std::process::ExitCode;

const MAX_LINE: usize = 64 * 1024;

struct Unique(Value);

impl<'de> Deserialize<'de> for Unique {
    fn deserialize<D: Deserializer<'de>>(decoder: D) -> Result<Self, D::Error> {
        decoder.deserialize_any(JsonVisitor).map(Self)
    }
}

struct JsonVisitor;

impl<'de> Visitor<'de> for JsonVisitor {
    type Value = Value;

    fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
        f.write_str("JSON with unique object keys")
    }

    fn visit_map<M: MapAccess<'de>>(self, mut map: M) -> Result<Value, M::Error> {
        let mut object = Map::new();
        while let Some((key, Unique(value))) = map.next_entry()? {
            if object.insert(key, value).is_some() {
                return Err(de::Error::custom("duplicate key"));
            }
        }
        Ok(Value::Object(object))
    }

    fn visit_seq<S: SeqAccess<'de>>(self, mut seq: S) -> Result<Value, S::Error> {
        let mut array = Vec::new();
        while let Some(Unique(value)) = seq.next_element()? {
            array.push(value);
        }
        Ok(Value::Array(array))
    }

    fn visit_str<E>(self, s: &str) -> Result<Value, E> {
        Ok(s.into())
    }

    fn visit_unit<E>(self) -> Result<Value, E> {
        Ok(Value::Null)
    }

    fn visit_bool<E>(self, v: bool) -> Result<Value, E> {
        Ok(v.into())
    }

    fn visit_u64<E>(self, v: u64) -> Result<Value, E> {
        Ok(v.into())
    }

    fn visit_i64<E>(self, v: i64) -> Result<Value, E> {
        Ok(v.into())
    }

    fn visit_f64<E>(self, v: f64) -> Result<Value, E> {
        Ok(v.into())
    }
}

fn serve(mut session: Session) -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut output = io::stdout().lock();
    let mut line = Vec::new();
    loop {
        line.clear();
        let count = input
            .by_ref()
            .take(MAX_LINE as u64 + 1)
            .read_until(b'\n', &mut line)?;
        if count == 0 {
            return Ok(());
        }
        let request = if count > MAX_LINE {
            Err("request exceeds 64 KiB")
        } else {
            serde_json::from_slice::<Unique>(&line)
                .map(|v| v.0)
                .map_err(|_| "invalid JSON")
        };
        if let Some(response) = session.respond(request) {
            writeln!(output, "{response}")?;
            output.flush()?;
        }
        if count > MAX_LINE && !line.ends_with(b"\n") {
            input.skip_until(b'\n')?;
        }
    }
}

fn run() -> Result<(), &'static str> {
    const USAGE: &str = "usage: studio-render --root DIR [--mcp]";
    let mut root = None;
    let mut mcp = false;
    let mut args = std::env::args_os().skip(1);
    while let Some(flag) = args.next() {
        if flag == "--root" && root.is_none() {
            root = Some(PathBuf::from(args.next().ok_or(USAGE)?));
        } else if flag == "--mcp" && !mcp {
            mcp = true;
        } else if flag == "--version" && root.is_none() && !mcp && args.next().is_none() {
            println!("studio-render {}", env!("CARGO_PKG_VERSION"));
            return Ok(());
        } else {
            return Err(USAGE);
        }
    }
    let scope = Scope::open(&root.ok_or(USAGE)?)?;
    serve(Session::new(scope, mcp)).map_err(|_| "stdio failed")
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("{error}");
            ExitCode::FAILURE
        }
    }
}

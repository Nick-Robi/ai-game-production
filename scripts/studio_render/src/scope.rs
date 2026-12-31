use crate::scene::Scene;
use std::cell::Cell;
use std::io::{Read, Write};
use std::path::{Component, Path};

const IMPORT_BYTES: u64 = 32 * 1024 * 1024;
pub const MAX_STEM: usize = 120;

pub struct Scope(platform::Directory);

pub struct Output<'a> {
    dir: &'a platform::Directory,
    name: &'a str,
}

fn reserved(stem: &str) -> bool {
    let name = stem
        .split('.')
        .next()
        .unwrap_or_default()
        .to_ascii_uppercase();
    matches!(name.as_str(), "CON" | "PRN" | "AUX" | "NUL")
        || (name.len() == 4
            && (name.starts_with("COM") || name.starts_with("LPT"))
            && name.as_bytes()[3].is_ascii_digit())
}

fn leaf(name: &str, extensions: &[&str]) -> Result<(), String> {
    let (stem, ext) = name.rsplit_once('.').ok_or("missing file extension")?;
    if !extensions.contains(&ext)
        || !stem.starts_with(|c: char| c.is_ascii_alphanumeric())
        || stem.len() > MAX_STEM
        || name.contains("..")
        || !stem
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"_-.".contains(&b))
        || reserved(stem)
    {
        return Err("invalid file name".into());
    }
    Ok(())
}

pub fn png_stem(name: &str) -> Result<&str, String> {
    leaf(name, &["png"])?;
    name.strip_suffix(".png")
        .ok_or_else(|| "expected PNG output".into())
}

impl Scope {
    pub fn open(root: &Path) -> Result<Self, &'static str> {
        if root
            .components()
            .any(|part| matches!(part, Component::ParentDir))
            || !root
                .components()
                .any(|part| matches!(part, Component::Normal(_)))
        {
            return Err("expected dedicated project directory");
        }
        platform::Directory::open(root)
            .map(Self)
            .map_err(|_| "cannot open project directory")
    }

    pub fn load(&self, path: &str, materials: bool) -> Result<Scene, String> {
        let remaining = Cell::new(IMPORT_BYTES);
        let read = |name: &str, extensions: &[&str]| -> Result<Vec<u8>, String> {
            leaf(name, extensions)?;
            let file = self.0.read(name).map_err(|_| "cannot open regular input")?;
            let limit = remaining.get();
            let size = file.metadata().map_err(|_| "unreadable input")?.len();
            if size == 0 || size > limit {
                return Err("input empty or over 32 MiB import limit".into());
            }
            let mut data = Vec::with_capacity(size as usize);
            file.take(size + 1)
                .read_to_end(&mut data)
                .map_err(|_| "input read failed")?;
            if data.len() as u64 != size {
                return Err("input size changed during read".into());
            }
            remaining.set(limit - size);
            Ok(data)
        };
        let data = read(path, &["glb", "gltf"])?;
        if materials {
            Scene::load_materials(&data)
        } else {
            Scene::load(&data, |name| read(name, &["bin"]))
        }
    }

    pub fn output<'a>(&'a self, name: &'a str) -> Result<Output<'a>, String> {
        png_stem(name)?;
        if !self.0.vacant(name) {
            return Err("output unavailable or already exists".into());
        }
        Ok(Output { dir: &self.0, name })
    }
}

impl Output<'_> {
    pub fn write(self, bytes: &[u8]) -> Result<(), String> {
        self.dir
            .create(self.name)
            .and_then(|mut f| f.write_all(bytes))
            .map_err(|_| "cannot create or write new output".into())
    }
}

#[cfg(unix)]
mod platform {
    use rustix::fs::{AtFlags, Mode, OFlags, openat, statat};
    use std::fs::File;
    use std::io;
    use std::os::unix::fs::MetadataExt;
    use std::path::{Component, Path};

    pub(super) struct Directory(File);

    impl Directory {
        pub fn open(path: &Path) -> io::Result<Self> {
            let mut dir = File::open(if path.is_absolute() { "/" } else { "." })?;
            for part in path.components() {
                if let Component::Normal(name) = part {
                    let flags =
                        OFlags::RDONLY | OFlags::CLOEXEC | OFlags::DIRECTORY | OFlags::NOFOLLOW;
                    dir = File::from(openat(&dir, name, flags, Mode::empty())?);
                }
            }
            Ok(Self(dir))
        }

        pub fn read(&self, name: &str) -> io::Result<File> {
            let flags = OFlags::RDONLY | OFlags::CLOEXEC | OFlags::NOFOLLOW | OFlags::NONBLOCK;
            let file = File::from(openat(&self.0, name, flags, Mode::empty())?);
            let info = file.metadata()?;
            if !info.is_file() || info.nlink() != 1 {
                return Err(io::ErrorKind::InvalidInput.into());
            }
            Ok(file)
        }

        pub fn vacant(&self, name: &str) -> bool {
            matches!(
                statat(&self.0, name, AtFlags::SYMLINK_NOFOLLOW),
                Err(rustix::io::Errno::NOENT)
            )
        }

        pub fn create(&self, name: &str) -> io::Result<File> {
            let flags =
                OFlags::WRONLY | OFlags::CLOEXEC | OFlags::EXCL | OFlags::CREATE | OFlags::NOFOLLOW;
            Ok(File::from(openat(
                &self.0,
                name,
                flags,
                Mode::RUSR | Mode::WUSR,
            )?))
        }
    }
}

#[cfg(windows)]
mod platform {
    use std::fs::{File, OpenOptions};
    use std::io;
    use std::os::windows::fs::{MetadataExt, OpenOptionsExt};
    use std::path::{Component, Path, PathBuf, Prefix};
    use windows_sys::Win32::Storage::FileSystem::{
        FILE_ATTRIBUTE_REPARSE_POINT, FILE_FLAG_BACKUP_SEMANTICS, FILE_FLAG_OPEN_REPARSE_POINT,
        FILE_SHARE_READ, FILE_SHARE_WRITE,
    };

    pub(super) struct Directory {
        path: PathBuf,
        _ancestors: Vec<File>,
    }

    fn local(path: &Path) -> bool {
        path.components().all(|part| match part {
            Component::Prefix(p) => matches!(p.kind(), Prefix::Disk(_)) && path.is_absolute(),
            Component::Normal(s) => s
                .to_str()
                .is_some_and(|v| !v.contains(':') && !v.ends_with([' ', '.'])),
            Component::ParentDir => false,
            _ => true,
        })
    }

    impl Directory {
        pub fn open(path: &Path) -> io::Result<Self> {
            if !local(path) {
                return Err(io::ErrorKind::InvalidInput.into());
            }
            let path = std::path::absolute(path)?;
            if !local(&path) {
                return Err(io::ErrorKind::InvalidInput.into());
            }
            let mut handles = Vec::new();
            let mut dir = PathBuf::new();
            for part in path.components() {
                dir.push(part);
                if matches!(part, Component::Normal(_)) {
                    let sharing = if dir == path {
                        FILE_SHARE_READ
                    } else {
                        FILE_SHARE_READ | FILE_SHARE_WRITE
                    };
                    let handle = OpenOptions::new()
                        .read(true)
                        .share_mode(sharing)
                        .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS)
                        .open(&dir)?;
                    let info = handle.metadata()?;
                    if !info.is_dir() || info.file_attributes() & FILE_ATTRIBUTE_REPARSE_POINT != 0
                    {
                        return Err(io::ErrorKind::InvalidInput.into());
                    }
                    handles.push(handle);
                }
            }
            Ok(Self {
                path,
                _ancestors: handles,
            })
        }

        pub fn read(&self, name: &str) -> io::Result<File> {
            let file = OpenOptions::new()
                .read(true)
                .share_mode(FILE_SHARE_READ)
                .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT)
                .open(self.path.join(name))?;
            let info = file.metadata()?;
            if !info.is_file()
                || info.file_attributes() & FILE_ATTRIBUTE_REPARSE_POINT != 0
                || winapi_util::file::information(&file)?.number_of_links() != 1
            {
                return Err(io::ErrorKind::InvalidInput.into());
            }
            Ok(file)
        }

        pub fn vacant(&self, name: &str) -> bool {
            self.path
                .join(name)
                .symlink_metadata()
                .is_err_and(|e| e.kind() == io::ErrorKind::NotFound)
        }

        pub fn create(&self, name: &str) -> io::Result<File> {
            OpenOptions::new()
                .write(true)
                .create_new(true)
                .share_mode(0)
                .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT)
                .open(self.path.join(name))
        }
    }
}

use serde::{Deserialize, Serialize};
use std::{fs, path::{Path, PathBuf}};
use tauri::{AppHandle, Manager};

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct UserSettings {
    pub output_directory: Option<String>,
    pub last_workspace: Option<String>,
    pub default_layout: Option<String>,
}

fn settings_path(app: &AppHandle) -> Result<PathBuf, String> {
    let directory = app.path().app_data_dir().map_err(|error| error.to_string())?;
    fs::create_dir_all(&directory).map_err(|error| error.to_string())?;
    Ok(directory.join("settings.json"))
}

pub fn load(app: &AppHandle) -> Result<UserSettings, String> {
    let path = settings_path(app)?;
    if !path.exists() {
        return Ok(UserSettings::default());
    }
    let contents = fs::read_to_string(path).map_err(|error| error.to_string())?;
    serde_json::from_str(&contents).map_err(|error| format!("Could not read settings: {error}"))
}

pub fn save(app: &AppHandle, settings: UserSettings) -> Result<(), String> {
    let path = settings_path(app)?;
    let contents = serde_json::to_string_pretty(&settings).map_err(|error| error.to_string())?;
    fs::write(path, contents).map_err(|error| error.to_string())
}

fn preset_name(name: &str) -> Result<&str, String> {
    let trimmed = name.trim();
    let path = Path::new(trimmed);
    if trimmed.is_empty() || path.file_name().and_then(|part| part.to_str()) != Some(trimmed)
        || path.extension().and_then(|part| part.to_str()) != Some("toml") {
        return Err("Preset name must be a TOML filename without a directory".into());
    }
    Ok(trimmed)
}

pub fn resolve_preset(app: &AppHandle, name: &str) -> Result<PathBuf, String> {
    let name = preset_name(name)?;
    let app_data = app.path().app_data_dir().map_err(|error| error.to_string())?;
    let user_path = app_data.join("presets").join(name);
    if user_path.is_file() { return Ok(user_path); }

    let bundled_path = if cfg!(debug_assertions) {
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).parent().map(PathBuf::from)
            .ok_or_else(|| "Could not resolve repository root".to_owned())?.join("configs").join(name)
    } else {
        let engine = crate::engine::resource_engine_path(app)
            .ok_or_else(|| "Could not resolve the bundled engine".to_owned())?;
        engine.parent().ok_or_else(|| "Could not resolve the bundled engine folder".to_owned())?
            .join("_internal").join("configs").join(name)
    };
    if bundled_path.is_file() { Ok(bundled_path) }
    else { Err(format!("Preset not found: {name}")) }
}

pub fn list_presets(app: &AppHandle) -> Result<Vec<String>, String> {
    let mut names = vec!["default.toml".to_owned(), "adaptive.toml".to_owned(), "adaptive-ai.toml".to_owned()];
    let directory = app.path().app_data_dir().map_err(|error| error.to_string())?.join("presets");
    if directory.is_dir() {
        for entry in fs::read_dir(directory).map_err(|error| error.to_string())? {
            let entry = entry.map_err(|error| error.to_string())?;
            let path = entry.path();
            if path.extension().and_then(|part| part.to_str()) == Some("toml") {
                if let Some(name) = path.file_name().and_then(|part| part.to_str()) {
                    if !names.iter().any(|existing| existing == name) { names.push(name.to_owned()); }
                }
            }
        }
    }
    names.sort();
    Ok(names)
}

pub fn save_preset(app: &AppHandle, name: &str, contents: &str) -> Result<PathBuf, String> {
    let name = preset_name(name)?;
    toml::from_str::<toml::Value>(contents).map_err(|error| format!("Preset TOML is invalid: {error}"))?;
    let directory = app.path().app_data_dir().map_err(|error| error.to_string())?.join("presets");
    fs::create_dir_all(&directory).map_err(|error| error.to_string())?;
    let path = directory.join(name);
    fs::write(&path, contents).map_err(|error| error.to_string())?;
    Ok(path)
}

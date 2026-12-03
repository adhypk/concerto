use crate::{engine::{self, JobManager}, protocol::JobRequest, settings::{self, UserSettings}};
use serde::Serialize;
use std::{path::PathBuf, process::Command};
use tauri::{AppHandle, State};
use tauri_plugin_dialog::DialogExt;

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct RuntimeStatus {
    engine: String,
    engine_ready: bool,
    native_core: bool,
    ffmpeg: bool,
    ai_runtime: bool,
}

#[tauri::command]
pub fn choose_input_files(app: AppHandle) -> Option<Vec<String>> {
    app.dialog().file().add_filter("Audio", &["wav", "flac", "aiff", "aif", "mp3", "m4a", "aac", "mp4", "opus", "ogg"])
        .blocking_pick_files().map(|paths| paths.into_iter().map(|path| path.to_string()).collect())
}

#[tauri::command]
pub fn choose_output_file(app: AppHandle, suggested_name: String) -> Option<String> {
    app.dialog().file().add_filter("FLAC audio", &["flac"]).set_file_name(suggested_name)
        .blocking_save_file().map(|path| path.to_string())
}

#[tauri::command]
pub fn choose_output_folder(app: AppHandle) -> Option<String> {
    app.dialog().file().blocking_pick_folder().map(|path| path.to_string())
}

#[tauri::command]
pub fn start_job(app: AppHandle, manager: State<'_, JobManager>, request: JobRequest) -> Result<String, String> {
    let mut request = request;
    if let Some(config) = request.config.clone() {
        request.config = Some(settings::resolve_preset(&app, &config)?.to_string_lossy().into_owned());
    }
    engine::start(app, &manager, request)
}

#[tauri::command]
pub fn list_presets(app: AppHandle) -> Result<Vec<String>, String> {
    settings::list_presets(&app)
}

#[tauri::command]
pub fn read_preset(app: AppHandle, name: String) -> Result<String, String> {
    let path = settings::resolve_preset(&app, &name)?;
    std::fs::read_to_string(&path).map_err(|error| format!("Could not read preset {}: {error}", path.display()))
}

#[tauri::command]
pub fn save_preset(app: AppHandle, name: String, contents: String) -> Result<String, String> {
    settings::save_preset(&app, &name, &contents).map(|path| path.to_string_lossy().into_owned())
}

#[tauri::command]
pub fn cancel_job(manager: State<'_, JobManager>, job_id: String) -> Result<(), String> {
    manager.cancel(&job_id)
}

#[tauri::command]
pub fn load_settings(app: AppHandle) -> Result<UserSettings, String> {
    settings::load(&app)
}

#[tauri::command]
pub fn save_settings(app: AppHandle, settings: UserSettings) -> Result<(), String> {
    settings::save(&app, settings)
}

#[tauri::command]
pub fn get_runtime_status(app: AppHandle) -> RuntimeStatus {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).parent().map(PathBuf::from).unwrap_or_default();
    let packaged_engine = engine::resource_engine_path(&app).unwrap_or_default();
    let debug_native = root.join("native").join("build").join("bin").join("libconcerto_core.dll");
    let engine_ready = if cfg!(debug_assertions) { Command::new("python").arg("--version").output().is_ok() }
        else { packaged_engine.is_file() };
    let bundled_engine_dir = packaged_engine.parent().map(PathBuf::from).unwrap_or_default();
    let native_core = if cfg!(debug_assertions) { debug_native.is_file() }
        else {
            bundled_engine_dir.join("_internal").join("native").join("build").join("bin").join("libconcerto_core.dll").is_file()
        };
    let ffmpeg = if cfg!(debug_assertions) {
        root.join("third_party").join("ffmpeg").join("windows-x86_64").join("bin").join("ffmpeg.exe").is_file()
    } else {
        bundled_engine_dir.join("_internal").join("ffmpeg").join("ffmpeg.exe").is_file()
    };
    let ai_runtime = if cfg!(debug_assertions) {
        Command::new("python")
            .args(["-c", "import torch, torchaudio, demucs"])
            .output()
            .is_ok_and(|output| output.status.success())
    } else {
        let internal = bundled_engine_dir.join("_internal");
        let manifest = bundled_engine_dir.join("engine-manifest.json");
        let declares_ai = std::fs::read_to_string(manifest)
            .ok()
            .and_then(|contents| serde_json::from_str::<serde_json::Value>(&contents).ok())
            .is_some_and(|value| {
                value.get("ai").and_then(|item| item.get("feature")).and_then(|item| item.as_str()) == Some("htdemucs")
                    && ["torch", "torchaudio", "demucs"].iter().all(|name| {
                        value.get("packages").and_then(|packages| packages.get(name)).and_then(|version| version.as_str()).is_some()
                    })
            });
        declares_ai && internal.join("torch").join("lib").join("torch_cpu.dll").is_file()
    };
    RuntimeStatus {
        engine: if cfg!(debug_assertions) { "Python sidecar" } else { "Bundled Python sidecar" }.to_owned(),
        engine_ready,
        native_core,
        ffmpeg,
        ai_runtime,
    }
}

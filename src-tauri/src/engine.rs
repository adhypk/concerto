use crate::protocol::{JobEvent, JobRequest};
use std::{collections::HashMap, path::PathBuf, process::Stdio, sync::{Arc, Mutex}};
use tauri::{AppHandle, Emitter, Manager};
use tokio::{io::{AsyncRead, AsyncReadExt}, process::Command};
use tokio_util::sync::CancellationToken;
use uuid::Uuid;

const JOB_EVENT: &str = "concerto://job";

#[derive(Clone, Default)]
pub struct JobManager {
    jobs: Arc<Mutex<HashMap<String, CancellationToken>>>,
}

impl JobManager {
    pub fn cancel(&self, id: &str) -> Result<(), String> {
        let jobs = self.jobs.lock().map_err(|_| "Job registry is unavailable".to_owned())?;
        let token = jobs.get(id).ok_or_else(|| "No active job has that id".to_owned())?;
        token.cancel();
        Ok(())
    }

    fn remove(&self, id: &str) {
        if let Ok(mut jobs) = self.jobs.lock() {
            jobs.remove(id);
        }
    }
}

pub fn start(app: AppHandle, manager: &JobManager, request: JobRequest) -> Result<String, String> {
    let args = cli_args(&request)?;
    let id = Uuid::new_v4().to_string();
    let cancellation = CancellationToken::new();
    manager.jobs.lock().map_err(|_| "Job registry is unavailable".to_owned())?
        .insert(id.clone(), cancellation.clone());
    let manager = manager.clone();
    let job_id = id.clone();
    let operation = request.operation.clone();
    tauri::async_runtime::spawn(async move {
        run_job(app, manager, job_id, operation, args, cancellation).await;
    });
    Ok(id)
}

fn cli_args(request: &JobRequest) -> Result<Vec<String>, String> {
    let mut args = Vec::new();
    match request.operation.as_str() {
        "render" => {
            args.push("render".to_owned());
            args.push(required_path(&request.input, "Choose a stereo source file")?);
            args.extend(["--layout".into(), allowed(&request.layout, &["5.1", "7.1"], "7.1")?]);
            args.extend(["--mode".into(), allowed(&request.mode, &["baseline", "adaptive"], "adaptive")?]);
            args.extend(["--ai".into(), if request.ai.unwrap_or(false) { "on" } else { "off" }.into()]);
            if let Some(config) = request.config.as_deref().filter(|value| !value.trim().is_empty()) {
                args.extend(["--config".into(), config.to_owned()]);
            }
            args.extend(["--out".into(), required_path(&request.output, "Choose an output file")?]);
            if let Some(depth) = request.bit_depth {
                if ![16, 24].contains(&depth) { return Err("Output precision must be 16-bit or 24-bit FLAC".into()); }
                args.extend(["--bit-depth".into(), depth.to_string()]);
            }
            if request.stream.unwrap_or(false) { args.push("--stream".into()); }
            if request.dither.unwrap_or(false) { args.push("--dither".into()); }
        }
        "analyse" => {
            args.push("analyse".into());
            args.push(required_path(&request.input, "Choose an audio file")?);
            args.extend(["--out".into(), required_path(&request.output_dir, "Choose a report folder")?]);
        }
        "validate" => {
            args.push("validate".into());
            args.push(required_path(&request.input, "Choose a surround render")?);
            if let Some(reference) = &request.reference {
                if !reference.trim().is_empty() { args.extend(["--reference".into(), reference.clone()]); }
            }
        }
        "benchmark" => {
            args.push("benchmark".into());
            args.push(required_path(&request.input, "Choose a stereo source file")?);
            args.extend(["--layout".into(), allowed(&request.layout, &["5.1", "7.1"], "7.1")?]);
            let profiles = request.profiles.as_ref().filter(|items| !items.is_empty())
                .ok_or_else(|| "Select at least one render profile".to_owned())?;
            for profile in profiles {
                if !["baseline", "adaptive", "adaptive-ai"].contains(&profile.as_str()) {
                    return Err(format!("Unsupported benchmark profile: {profile}"));
                }
            }
            args.extend(["--profiles".into(), profiles.join(",")]);
            args.extend(["--out".into(), required_path(&request.output_dir, "Choose a report folder")?]);
        }
        "ai_eval" => {
            args.push("ai-eval".into());
            args.push(required_path(&request.input, "Choose a stereo source file")?);
            args.extend(["--out".into(), required_path(&request.output_dir, "Choose a report folder")?]);
        }
        "routing_test" => {
            args.push("routing-test".into());
            args.extend(["--out".into(), required_path(&request.output, "Choose an output file")?]);
            let seconds = request.seconds.unwrap_or(1.0);
            if !(0.25..=30.0).contains(&seconds) { return Err("Tone duration must be between 0.25 and 30 seconds".into()); }
            args.extend(["--seconds".into(), seconds.to_string()]);
        }
        operation => return Err(format!("Unsupported operation: {operation}")),
    }
    Ok(args)
}

fn required_path(value: &Option<String>, message: &str) -> Result<String, String> {
    let value = value.as_deref().map(str::trim).filter(|value| !value.is_empty())
        .ok_or_else(|| message.to_owned())?;
    Ok(value.to_owned())
}

fn allowed(value: &Option<String>, values: &[&str], default: &str) -> Result<String, String> {
    let value = value.as_deref().unwrap_or(default);
    if values.contains(&value) { Ok(value.to_owned()) }
    else { Err(format!("Unsupported option: {value}")) }
}

fn engine_command(app: &AppHandle, args: &[String]) -> Result<Command, String> {
    let mut command;
    if cfg!(debug_assertions) {
        let python = std::env::var_os("CONCERTO_PYTHON").unwrap_or_else(|| "python".into());
        command = Command::new(python);
        command.args(["-m", "concerto"]).args(args);
        let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).parent()
            .ok_or_else(|| "Could not resolve repository root".to_owned())?.to_path_buf();
        command.current_dir(root);
    } else {
        let executable = if cfg!(windows) { "concerto-engine.exe" } else { "concerto-engine" };
        let adjacent = std::env::current_exe().ok().and_then(|path| path.parent().map(|parent| parent.join("engine").join(executable)));
        let resource_dir = app.path().resource_dir().map_err(|error| error.to_string())?;
        let path = adjacent.filter(|path| path.is_file()).unwrap_or_else(|| resource_dir.join("engine").join(executable));
        if !path.is_file() {
            return Err(format!("Bundled engine not found: {}", path.display()));
        }
        command = Command::new(path);
        command.args(args);
    }
    #[cfg(windows)]
    command.creation_flags(0x08000000); // CREATE_NO_WINDOW for the console sidecar.
    command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped()).kill_on_drop(true);
    command.env("PYTHONUTF8", "1");
    let app_data = app.path().app_data_dir().map_err(|error| error.to_string())?;
    let torch_cache = app_data.join("torch");
    let stem_cache = app_data.join("cache");
    std::fs::create_dir_all(&torch_cache).map_err(|error| error.to_string())?;
    std::fs::create_dir_all(&stem_cache).map_err(|error| error.to_string())?;
    command.env("TORCH_HOME", torch_cache);
    command.env("CONCERTO_CACHE_DIR", stem_cache);
    Ok(command)
}

async fn run_job(app: AppHandle, manager: JobManager, id: String, operation: String,
                 args: Vec<String>, cancellation: CancellationToken) {
    emit(&app, JobEvent::new(&id, &operation, "running", "Starting", "Starting engine"));
    let mut command = match engine_command(&app, &args) {
        Ok(command) => command,
        Err(message) => {
            emit(&app, JobEvent::new(&id, &operation, "failed", "Startup", &message));
            manager.remove(&id);
            return;
        }
    };
    let mut child = match command.spawn() {
        Ok(child) => child,
        Err(error) => {
            emit(&app, JobEvent::new(&id, &operation, "failed", "Startup", &format!("Could not start engine: {error}")));
            manager.remove(&id);
            return;
        }
    };
    let stdout = child.stdout.take();
    let stderr = child.stderr.take();
    let out_app = app.clone();
    let out_id = id.clone();
    let out_op = operation.clone();
    let out_task = tauri::async_runtime::spawn(async move {
        if let Some(pipe) = stdout { relay_output(pipe, out_app, out_id, out_op, "Output").await; }
    });
    let err_app = app.clone();
    let err_id = id.clone();
    let err_op = operation.clone();
    let err_task = tauri::async_runtime::spawn(async move {
        if let Some(pipe) = stderr { relay_output(pipe, err_app, err_id, err_op, "Progress").await; }
    });

    let status = tokio::select! {
        status = child.wait() => status,
        _ = cancellation.cancelled() => {
            #[cfg(windows)]
            if let Some(pid) = child.id() {
                let pid = pid.to_string();
                let _ = Command::new("taskkill").args(["/PID", pid.as_str(), "/T", "/F"]).status().await;
            }
            let _ = child.start_kill();
            child.wait().await
        }
    };
    let _ = out_task.await;
    let _ = err_task.await;
    let event = if cancellation.is_cancelled() {
        JobEvent::new(&id, &operation, "cancelled", "Cancelled", "Job cancelled")
    } else {
        match status {
            Ok(code) if code.success() => JobEvent::new(&id, &operation, "completed", "Complete", "Engine finished successfully"),
            Ok(code) => {
                let mut event = JobEvent::new(&id, &operation, "failed", "Failed", &format!("Engine exited with status {code}"));
                event.exit_code = code.code();
                event
            }
            Err(error) => JobEvent::new(&id, &operation, "failed", "Failed", &format!("Could not wait for engine: {error}")),
        }
    };
    emit(&app, event);
    manager.remove(&id);
}

async fn relay_output<R>(mut pipe: R, app: AppHandle, id: String, operation: String, stage: &'static str)
where R: AsyncRead + Unpin {
    let mut buffer = [0u8; 4096];
    let mut pending = Vec::new();
    loop {
        let count = match pipe.read(&mut buffer).await { Ok(0) | Err(_) => break, Ok(count) => count };
        for byte in buffer[..count].iter().copied() {
            if byte == b'\r' || byte == b'\n' {
                if !pending.is_empty() {
                    let line = String::from_utf8_lossy(&pending).trim().to_owned();
                    pending.clear();
                    if !line.is_empty() {
                        let mut event = JobEvent::new(&id, &operation, "running", stage, &line);
                        event.progress = parse_percent(&line);
                        emit(&app, event);
                    }
                }
            } else {
                pending.push(byte);
            }
        }
    }
    if !pending.is_empty() {
        let line = String::from_utf8_lossy(&pending).trim().to_owned();
        if !line.is_empty() { emit(&app, JobEvent::new(&id, &operation, "running", stage, &line)); }
    }
}

fn parse_percent(line: &str) -> Option<u8> {
    let percent = line.find('%')?;
    let digits: String = line[..percent].chars().rev().take_while(|ch| ch.is_ascii_digit()).collect::<String>().chars().rev().collect();
    digits.parse::<u8>().ok().filter(|value| *value <= 100)
}

fn emit(app: &AppHandle, event: JobEvent) {
    let _ = app.emit(JOB_EVENT, event);
}

pub fn resource_engine_path(app: &AppHandle) -> Option<PathBuf> {
    let executable = if cfg!(windows) { "concerto-engine.exe" } else { "concerto-engine" };
    let adjacent = std::env::current_exe().ok().and_then(|path| path.parent().map(|parent| parent.join("engine").join(executable)));
    if adjacent.as_ref().is_some_and(|path| path.is_file()) { return adjacent; }
    Some(app.path().resource_dir().ok()?.join("engine").join(executable))
}

pub fn terminate_all(manager: &JobManager) {
    if let Ok(jobs) = manager.jobs.lock() {
        for token in jobs.values() { token.cancel(); }
    }
}

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod commands;
mod engine;
mod protocol;
mod settings;

use tauri::Manager;

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(engine::JobManager::default())
        .invoke_handler(tauri::generate_handler![
            commands::choose_input_files,
            commands::choose_output_file,
            commands::choose_output_folder,
            commands::start_job,
            commands::cancel_job,
            commands::get_runtime_status,
            commands::list_presets,
            commands::read_preset,
            commands::save_preset,
            commands::load_settings,
            commands::save_settings
        ])
        .build(tauri::generate_context!())
        .expect("failed to build Concerto desktop application");
    app.run(|app, event| {
            if let tauri::RunEvent::Exit = event {
                let jobs = app.state::<engine::JobManager>();
                engine::terminate_all(&jobs);
            }
        });
}

use std::net::{SocketAddr, TcpStream};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tauri::menu::{Menu, MenuItem};
use tauri::tray::{TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_shell::process::CommandChild;
use tauri_plugin_shell::ShellExt;

/// Set by the frontend when it answers a tray "exit" request.
static EXIT_REQUEST_ACKED: AtomicBool = AtomicBool::new(false);

#[derive(Clone, Default)]
pub struct AppState {
    pub child_process: Arc<Mutex<Option<CommandChild>>>,
}

fn is_backend_responsive(port: u16) -> bool {
    let addr: SocketAddr = format!("127.0.0.1:{}", port)
        .parse()
        .expect("Valid socket address");
    TcpStream::connect_timeout(&addr, Duration::from_millis(300)).is_ok()
}

fn spawn_sidecar(app: &AppHandle, state: &AppState) -> Result<(), String> {
    if is_backend_responsive(8000) {
        log::info!("Backend is already running on port 8000. Skipping sidecar spawn.");
        return Ok(());
    }

    log::info!("Spawning pos-backend sidecar...");
    let command_res = app.shell().sidecar("pos-backend")
        .or_else(|_| app.shell().sidecar("binaries/pos-backend"));
    match command_res {
        Ok(command) => match command.spawn() {
            Ok((_rx, child)) => {
                log::info!("pos-backend sidecar spawned with PID: {}", child.pid());
                let mut lock = state.child_process.lock().map_err(|e| e.to_string())?;
                *lock = Some(child);
                Ok(())
            }
            Err(e) => {
                log::warn!("Failed to spawn pos-backend sidecar: {}", e);
                Err(e.to_string())
            }
        },
        Err(e) => {
            log::warn!("Sidecar command lookup failed: {}", e);
            Err(e.to_string())
        }
    }
}

fn kill_sidecar(state: &AppState) {
    if let Ok(mut lock) = state.child_process.lock() {
        if let Some(child) = lock.take() {
            let pid = child.pid();
            log::info!("Terminating pos-backend sidecar (PID: {})...", pid);
            #[cfg(windows)]
            {
                use std::os::windows::process::CommandExt;
                let _ = std::process::Command::new("taskkill")
                    .args(["/F", "/T", "/PID", &pid.to_string()])
                    .creation_flags(0x08000000) // CREATE_NO_WINDOW
                    .output();
            }
            let _ = child.kill();
        }
    }
}

fn do_restart_backend(app: &AppHandle, state: &AppState) -> Result<String, String> {
    log::info!("Restart backend command received.");
    kill_sidecar(state);
    std::thread::sleep(Duration::from_millis(1000));
    spawn_sidecar(app, state)?;

    let restart_handle = app.clone();
    std::thread::spawn(move || {
        let start = Instant::now();
        let timeout = Duration::from_secs(30);
        while start.elapsed() < timeout {
            if is_backend_responsive(8000) {
                log::info!("Backend restart health check succeeded at {:?}", start.elapsed());
                let _ = restart_handle.emit("backend-ready", ());
                break;
            }
            std::thread::sleep(Duration::from_millis(200));
        }
    });

    Ok("Backend restarted successfully".into())
}

#[tauri::command]
fn restart_backend(app: AppHandle, state: State<'_, AppState>) -> Result<String, String> {
    do_restart_backend(&app, &state)
}

/// Frontend answers a `request-exit` event: it is alive and decides (warning or exit).
#[tauri::command]
fn ack_exit_request() {
    EXIT_REQUEST_ACKED.store(true, Ordering::SeqCst);
}

#[tauri::command]
fn exit_app(app: AppHandle, state: State<'_, AppState>) {
    kill_sidecar(&state);
    app.exit(0);
}

#[tauri::command]
fn open_customer_display(app: AppHandle) -> Result<(), String> {
    if let Some(window) = app.get_webview_window("customer-display") {
        window.show().map_err(|e| e.to_string())?;
        window.set_focus().map_err(|e| e.to_string())?;
        return Ok(());
    }

    tauri::WebviewWindowBuilder::new(
        &app,
        "customer-display",
        tauri::WebviewUrl::App("/#/customer-display".into()),
    )
    .title("VoltFlow POS - Customer Display")
    .inner_size(1024.0, 768.0)
    .resizable(true)
    .build()
    .map_err(|e| e.to_string())?;

    Ok(())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app_state = AppState::default();
    let state_for_tray = app_state.clone();
    let state_for_exit = app_state.clone();

    let state_for_window = app_state.clone();

    tauri::Builder::default()
        .manage(app_state.clone())
        // The customer display is a second window, so closing the main one would not end the app.
        .on_window_event(move |window, event| {
            if window.label() == "main" {
                if let tauri::WindowEvent::Destroyed = event {
                    kill_sidecar(&state_for_window);
                    window.app_handle().exit(0);
                }
            }
        })
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_process::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .setup(move |app| {
            app.handle().plugin(
                tauri_plugin_log::Builder::default()
                    .level(log::LevelFilter::Info)
                    .build(),
            )?;

            // Attempt to launch backend sidecar
            let handle = app.handle().clone();
            let init_state = app_state.clone();
            let _ = spawn_sidecar(&handle, &init_state);

            // Setup system tray menu
            let title_item = MenuItem::with_id(app, "title", "VoltFlow POS", false, None::<&str>)?;
            let open_item = MenuItem::with_id(app, "open", "Otevřít / Open Register", true, None::<&str>)?;
            let restart_item = MenuItem::with_id(app, "restart", "Restartovat backend", true, None::<&str>)?;
            let exit_item = MenuItem::with_id(app, "exit", "Ukončit / Exit", true, None::<&str>)?;

            let menu = Menu::with_items(
                app,
                &[&title_item, &open_item, &restart_item, &exit_item],
            )?;

            let tray_handle = app.handle().clone();
            let _tray = TrayIconBuilder::new()
                .menu(&menu)
                .tooltip("VoltFlow POS")
                .on_menu_event(move |_app, event| match event.id.as_ref() {
                    "open" => {
                        if let Some(window) = tray_handle.get_webview_window("main") {
                            let _ = window.unminimize();
                            let _ = window.show();
                            let _ = window.set_focus();
                        }
                    }
                    "restart" => {
                        let _ = do_restart_backend(&tray_handle, &state_for_tray);
                    }
                    "exit" => {
                        // The frontend may hold unsent sales: let it warn first. If it does not
                        // answer within 3 s (not loaded, crashed), exit as before.
                        EXIT_REQUEST_ACKED.store(false, Ordering::SeqCst);
                        if let Some(window) = tray_handle.get_webview_window("main") {
                            let _ = window.unminimize();
                            let _ = window.show();
                            let _ = window.set_focus();
                            let _ = window.emit("request-exit", ());
                        }
                        let exit_state = state_for_tray.clone();
                        let exit_handle = tray_handle.clone();
                        std::thread::spawn(move || {
                            std::thread::sleep(Duration::from_secs(3));
                            if !EXIT_REQUEST_ACKED.load(Ordering::SeqCst) {
                                kill_sidecar(&exit_state);
                                exit_handle.exit(0);
                            }
                        });
                    }
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: tauri::tray::MouseButton::Left,
                        button_state: tauri::tray::MouseButtonState::Up,
                        ..
                    } = event
                    {
                        let app = tray.app_handle();
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.unminimize();
                            let _ = window.show();
                            let _ = window.set_focus();
                        }
                    }
                })
                .build(app)?;

            // Background health check thread to monitor backend availability and notify frontend
            let health_handle = app.handle().clone();
            std::thread::spawn(move || {
                let start = Instant::now();
                let timeout = Duration::from_secs(30);
                while start.elapsed() < timeout {
                    if is_backend_responsive(8000) {
                        log::info!("Backend health check succeeded at {:?}", start.elapsed());
                        let _ = health_handle.emit("backend-ready", ());
                        break;
                    }
                    std::thread::sleep(Duration::from_millis(200));
                }
            });

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            restart_backend,
            ack_exit_request,
            exit_app,
            open_customer_display
        ])
        .build(tauri::generate_context!())
        .expect("error while building tauri application")
        .run(move |_app_handle, event| {
            if let tauri::RunEvent::ExitRequested { .. } = event {
                kill_sidecar(&state_for_exit);
            }
        });
}

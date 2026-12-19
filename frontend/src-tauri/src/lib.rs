use reqwest::{Client, Method};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::time::Duration;
use tauri::State;

struct HttpState {
    client: Client,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct BackendStatus {
    pub healthy: bool,
    pub ready: bool,
    pub service: Option<String>,
    pub version: Option<String>,
    pub agent_framework: Option<String>,
    pub inference_provider: Option<String>,
    pub aws_region: Option<String>,
    pub bedrock_model_id: Option<String>,
}

fn normalize_base_url(base_url: &str) -> String {
    let trimmed = base_url.trim().trim_end_matches('/');
    if trimmed.is_empty() {
        "http://127.0.0.1:8000".to_string()
    } else {
        trimmed.to_string()
    }
}

async fn send_json_request(
    client: &Client,
    method: Method,
    url: &str,
    body: Option<Value>,
    timeout_secs: u64,
) -> Result<Value, String> {
    let mut req = client
        .request(method, url)
        .timeout(Duration::from_secs(timeout_secs));

    if let Some(payload) = body {
        req = req.json(&payload);
    }

    let response = req
        .send()
        .await
        .map_err(|err| format!("Could not reach backend at {url}: {err}"))?;

    let status = response.status();
    let body_text = response
        .text()
        .await
        .map_err(|err| format!("Failed to read backend response: {err}"))?;

    if !status.is_success() {
        if let Ok(parsed) = serde_json::from_str::<Value>(&body_text) {
            if let Some(detail) = parsed.get("detail").and_then(|v| v.as_str()) {
                return Err(format!("Backend error ({status}): {detail}"));
            }
        }
        return Err(format!("Backend error ({status}): {body_text}"));
    }

    if body_text.trim().is_empty() {
        return Ok(Value::Null);
    }

    serde_json::from_str::<Value>(&body_text)
        .map_err(|err| format!("Invalid JSON returned by backend: {err}"))
}

#[tauri::command]
async fn transcribe_wav(audio_base64: String) -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(move || {
        use std::io::Write;
        let script = r#"
$b64 = [Console]::In.ReadToEnd().Trim()
if (-not $b64) { exit 0 }
$bytes = [Convert]::FromBase64String($b64)
$tmp = [System.IO.Path]::ChangeExtension([System.IO.Path]::GetTempFileName(), ".wav")
[System.IO.File]::WriteAllBytes($tmp, $bytes)
try {
    Add-Type -AssemblyName System.Speech
    $rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine
    $rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    $rec.SetInputToWaveFile($tmp)
    $res = $rec.Recognize()
    $rec.Dispose()
    if ($res -ne $null -and $res.Text) {
        Write-Output $res.Text
    }
} finally {
    Remove-Item -Path $tmp -Force -ErrorAction SilentlyContinue
}
"#;
        let mut child = std::process::Command::new("powershell")
            .args(["-NoProfile", "-NonInteractive", "-Command", script])
            .stdin(std::process::Stdio::piped())
            .stdout(std::process::Stdio::piped())
            .stderr(std::process::Stdio::piped())
            .spawn()
            .map_err(|e| format!("Failed to start speech recognizer: {e}"))?;

        if let Some(mut stdin) = child.stdin.take() {
            stdin
                .write_all(audio_base64.as_bytes())
                .map_err(|e| format!("Failed to send audio data: {e}"))?;
        }

        let output = child
            .wait_with_output()
            .map_err(|e| format!("Speech recognition failed: {e}"))?;

        if !output.status.success() {
            let err = String::from_utf8_lossy(&output.stderr);
            return Err(format!("Speech recognition error: {err}"));
        }

        let text = String::from_utf8_lossy(&output.stdout).trim().to_string();
        if text.is_empty() {
            return Err("Could not recognize speech from recording. Please speak clearly and try again.".to_string());
        }
        Ok(text)
    })
    .await
    .map_err(|e| format!("Transcription task failed: {e}"))?
}

#[tauri::command]
async fn transcribe_audio_aws(
    base_url: String,
    audio_base64: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/agent/stt"),
        Some(json!({ "audio_base64": audio_base64, "language_code": "en-US" })),
        30,
    )
    .await
}

#[tauri::command]
async fn synthesize_speech(
    base_url: String,
    text: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/agent/tts"),
        Some(json!({ "text": text, "voice_id": "Kajal" })),
        30,
    )
    .await
}

#[tauri::command]
async fn listen_microphone() -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let script = r#"
Add-Type -AssemblyName System.Speech
$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine
$rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
$rec.SetInputToDefaultAudioDevice()
$rec.BabbleTimeout = [TimeSpan]::FromSeconds(4)
$rec.InitialSilenceTimeout = [TimeSpan]::FromSeconds(6)
$rec.EndSilenceTimeout = [TimeSpan]::FromSeconds(1.2)
$result = $rec.Recognize([TimeSpan]::FromSeconds(10))
$rec.Dispose()
if ($result -ne $null -and $result.Text) {
    Write-Output $result.Text
}
"#;
        let output = std::process::Command::new("powershell")
            .args(["-NoProfile", "-NonInteractive", "-Command", script])
            .output()
            .map_err(|e| format!("Failed to start microphone listener: {e}"))?;

        if !output.status.success() {
            let err = String::from_utf8_lossy(&output.stderr);
            return Err(format!("Microphone recognition failed: {err}"));
        }
        let text = String::from_utf8_lossy(&output.stdout).trim().to_string();
        if text.is_empty() {
            return Err("No speech detected. Please try speaking again.".to_string());
        }
        Ok(text)
    })
    .await
    .map_err(|e| format!("Microphone task failed: {e}"))?
}

#[tauri::command]
async fn check_backend_health(
    base_url: String,
    state: State<'_, HttpState>,
) -> Result<BackendStatus, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(&state.client, Method::GET, &format!("{base}/health"), None, 5).await?;

    let ready = send_json_request(&state.client, Method::GET, &format!("{base}/ready"), None, 5)
        .await
        .is_ok();

    let info = send_json_request(
        &state.client,
        Method::GET,
        &format!("{base}/api/v1/system/info"),
        None,
        5,
    )
    .await
    .ok();

    let get_str = |key: &str| -> Option<String> {
        info.as_ref()
            .and_then(|v| v.get(key))
            .and_then(|v| v.as_str())
            .map(String::from)
    };

    Ok(BackendStatus {
        healthy: true,
        ready,
        service: get_str("service"),
        version: get_str("version"),
        agent_framework: get_str("agent_framework"),
        inference_provider: get_str("inference_provider"),
        aws_region: get_str("aws_region"),
        bedrock_model_id: get_str("bedrock_model_id"),
    })
}

#[tauri::command]
async fn list_agents(base_url: String, state: State<'_, HttpState>) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::GET,
        &format!("{base}/api/v1/agents"),
        None,
        5,
    )
    .await
}

#[tauri::command]
async fn chat_with_agent(
    base_url: String,
    prompt: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let trimmed = prompt.trim();
    if trimmed.is_empty() {
        return Err("Prompt cannot be empty.".to_string());
    }
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/agent/chat"),
        Some(json!({ "prompt": trimmed })),
        60,
    )
    .await
}

#[tauri::command]
async fn list_notebooks(base_url: String, state: State<'_, HttpState>) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::GET,
        &format!("{base}/api/v1/notebooks"),
        None,
        10,
    )
    .await
}

#[tauri::command]
async fn create_notebook_backend(
    base_url: String,
    title: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/notebooks"),
        Some(json!({ "title": title.trim() })),
        10,
    )
    .await
}

#[tauri::command]
async fn delete_notebook_backend(
    base_url: String,
    notebook_id: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::DELETE,
        &format!("{base}/api/v1/notebooks/{notebook_id}"),
        None,
        15,
    )
    .await
}

#[tauri::command]
async fn list_local_sources(
    base_url: String,
    notebook_id: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::GET,
        &format!("{base}/api/v1/notebooks/{notebook_id}/local-sources"),
        None,
        10,
    )
    .await
}

#[tauri::command]
async fn add_local_text_source(
    base_url: String,
    notebook_id: String,
    title: String,
    content: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/notebooks/{notebook_id}/local-sources/text"),
        Some(json!({ "title": title, "content": content })),
        15,
    )
    .await
}

#[tauri::command]
async fn add_local_url_source(
    base_url: String,
    notebook_id: String,
    url: String,
    title: Option<String>,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/notebooks/{notebook_id}/local-sources/url"),
        Some(json!({ "url": url, "title": title })),
        25,
    )
    .await
}

#[tauri::command]
async fn add_local_file_source(
    base_url: String,
    notebook_id: String,
    filename: String,
    content_base64: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/notebooks/{notebook_id}/local-sources/file"),
        Some(json!({ "filename": filename, "content_base64": content_base64 })),
        25,
    )
    .await
}

#[tauri::command]
async fn delete_local_source(
    base_url: String,
    notebook_id: String,
    source_id: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::DELETE,
        &format!("{base}/api/v1/notebooks/{notebook_id}/local-sources/{source_id}"),
        None,
        10,
    )
    .await
}

#[tauri::command]
async fn list_notebook_messages(
    base_url: String,
    notebook_id: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::GET,
        &format!("{base}/api/v1/notebooks/{notebook_id}/messages"),
        None,
        10,
    )
    .await
}

#[tauri::command]
async fn local_notebook_chat(
    base_url: String,
    notebook_id: String,
    question: String,
    source_ids: Vec<String>,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/notebooks/{notebook_id}/local-chat"),
        Some(json!({ "question": question, "source_ids": source_ids })),
        60,
    )
    .await
}

#[tauri::command]
async fn list_notebook_sources(
    base_url: String,
    notebook_id: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::GET,
        &format!("{base}/api/v1/notebooks/{notebook_id}/sources"),
        None,
        10,
    )
    .await
}

#[tauri::command]
async fn generate_app_spec(
    base_url: String,
    prompt: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let trimmed = prompt.trim();
    if trimmed.is_empty() {
        return Err("Prompt cannot be empty.".to_string());
    }
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/agent/generate"),
        Some(json!({ "prompt": trimmed })),
        120,
    )
    .await
}

#[tauri::command]
async fn propose_app_mutation(
    base_url: String,
    instruction: String,
    app_spec: Value,
    app_version: u64,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let trimmed = instruction.trim();
    if trimmed.is_empty() {
        return Err("Instruction cannot be empty.".to_string());
    }
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/agent/propose-mutation"),
        Some(json!({
            "instruction": trimmed,
            "app_spec": app_spec,
            "app_version": app_version
        })),
        120,
    )
    .await
}

#[tauri::command]
async fn execute_simulation(
    base_url: String,
    operation: String,
    inputs: Value,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/simulations/execute"),
        Some(json!({ "operation": operation, "inputs": inputs })),
        30,
    )
    .await
}

#[tauri::command]
async fn run_canvas_code(
    base_url: String,
    language: String,
    code: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/canvas/run-code"),
        Some(json!({ "language": language, "code": code })),
        15,
    )
    .await
}

#[tauri::command]
async fn execute_orchestrator(
    base_url: String,
    prompt: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let trimmed = prompt.trim();
    if trimmed.is_empty() {
        return Err("Prompt cannot be empty.".to_string());
    }
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/orchestrator/execute"),
        Some(json!({ "prompt": trimmed })),
        120,
    )
    .await
}

#[tauri::command]
async fn list_apps(base_url: String, state: State<'_, HttpState>) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::GET,
        &format!("{base}/api/v1/apps"),
        None,
        10,
    )
    .await
}

#[tauri::command]
async fn create_app(
    base_url: String,
    prompt: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let trimmed = prompt.trim();
    if trimmed.is_empty() {
        return Err("Prompt cannot be empty.".to_string());
    }
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::POST,
        &format!("{base}/api/v1/apps"),
        Some(json!({ "prompt": trimmed })),
        120,
    )
    .await
}

#[tauri::command]
async fn get_app_state(
    base_url: String,
    app_id: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::GET,
        &format!("{base}/api/v1/apps/{app_id}/state"),
        None,
        10,
    )
    .await
}

#[tauri::command]
async fn sync_app_state(
    base_url: String,
    app_id: String,
    changes: Value,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    send_json_request(
        &state.client,
        Method::PUT,
        &format!("{base}/api/v1/apps/{app_id}/state"),
        Some(changes),
        10,
    )
    .await
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let client = Client::builder()
        .build()
        .expect("failed to build HTTP client");

    tauri::Builder::default()
        .manage(HttpState { client })
        .plugin(tauri_plugin_opener::init())
        .invoke_handler(tauri::generate_handler![
            listen_microphone,
            transcribe_wav,
            transcribe_audio_aws,
            synthesize_speech,
            check_backend_health,
            list_agents,
            chat_with_agent,
            list_notebooks,
            create_notebook_backend,
            delete_notebook_backend,
            list_local_sources,
            add_local_text_source,
            add_local_url_source,
            add_local_file_source,
            delete_local_source,
            list_notebook_messages,
            local_notebook_chat,
            list_notebook_sources,
            generate_app_spec,
            propose_app_mutation,
            execute_simulation,
            run_canvas_code,
            execute_orchestrator,
            list_apps,
            create_app,
            get_app_state,
            sync_app_state
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}

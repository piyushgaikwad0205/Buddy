use reqwest::Client;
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

async fn post_agent_endpoint(
    client: &Client,
    url: &str,
    prompt: &str,
) -> Result<Value, String> {
    let trimmed_prompt = prompt.trim();
    if trimmed_prompt.is_empty() {
        return Err("Prompt cannot be empty.".to_string());
    }

    let response = client
        .post(url)
        .timeout(Duration::from_secs(120))
        .json(&json!({ "prompt": trimmed_prompt }))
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

    serde_json::from_str::<Value>(&body_text)
        .map_err(|err| format!("Invalid JSON returned by backend: {err}"))
}

#[tauri::command]
async fn check_backend_health(
    base_url: String,
    state: State<'_, HttpState>,
) -> Result<BackendStatus, String> {
    let base = normalize_base_url(&base_url);
    let health_url = format!("{base}/health");

    let health_resp = state
        .client
        .get(&health_url)
        .timeout(Duration::from_secs(5))
        .send()
        .await
        .map_err(|err| format!("Backend unreachable at {base}: {err}"))?;

    if !health_resp.status().is_success() {
        return Err(format!(
            "Health check failed with status {}",
            health_resp.status()
        ));
    }

    let info_url = format!("{base}/api/v1/system/info");
    let info_resp = state
        .client
        .get(&info_url)
        .timeout(Duration::from_secs(5))
        .send()
        .await;

    if let Ok(resp) = info_resp {
        if resp.status().is_success() {
            if let Ok(info) = resp.json::<Value>().await {
                return Ok(BackendStatus {
                    healthy: true,
                    service: info.get("service").and_then(|v| v.as_str()).map(String::from),
                    version: info.get("version").and_then(|v| v.as_str()).map(String::from),
                    agent_framework: info
                        .get("agent_framework")
                        .and_then(|v| v.as_str())
                        .map(String::from),
                    inference_provider: info
                        .get("inference_provider")
                        .and_then(|v| v.as_str())
                        .map(String::from),
                    aws_region: info
                        .get("aws_region")
                        .and_then(|v| v.as_str())
                        .map(String::from),
                    bedrock_model_id: info
                        .get("bedrock_model_id")
                        .and_then(|v| v.as_str())
                        .map(String::from),
                });
            }
        }
    }

    Ok(BackendStatus {
        healthy: true,
        service: None,
        version: None,
        agent_framework: None,
        inference_provider: None,
        aws_region: None,
        bedrock_model_id: None,
    })
}

#[tauri::command]
async fn generate_app_spec(
    base_url: String,
    prompt: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    let url = format!("{base}/api/v1/agent/generate");
    post_agent_endpoint(&state.client, &url, &prompt).await
}

#[tauri::command]
async fn execute_orchestrator(
    base_url: String,
    prompt: String,
    state: State<'_, HttpState>,
) -> Result<Value, String> {
    let base = normalize_base_url(&base_url);
    let url = format!("{base}/api/v1/orchestrator/execute");
    post_agent_endpoint(&state.client, &url, &prompt).await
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
            check_backend_health,
            generate_app_spec,
            execute_orchestrator
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct JobRequest {
    pub operation: String,
    pub input: Option<String>,
    pub output: Option<String>,
    pub output_dir: Option<String>,
    pub reference: Option<String>,
    pub layout: Option<String>,
    pub mode: Option<String>,
    pub ai: Option<bool>,
    pub stream: Option<bool>,
    pub dither: Option<bool>,
    pub bit_depth: Option<u8>,
    pub config: Option<String>,
    pub profiles: Option<Vec<String>>,
    pub seconds: Option<f64>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct JobEvent {
    pub id: String,
    pub operation: String,
    pub state: String,
    pub stage: String,
    pub text: String,
    pub progress: Option<u8>,
    pub exit_code: Option<i32>,
}

impl JobEvent {
    pub fn new(id: &str, operation: &str, state: &str, stage: &str, text: &str) -> Self {
        Self {
            id: id.to_owned(),
            operation: operation.to_owned(),
            state: state.to_owned(),
            stage: stage.to_owned(),
            text: text.to_owned(),
            progress: None,
            exit_code: None,
        }
    }
}

use ag_core::Price;
use serde::Deserialize;

#[derive(Deserialize, Clone)]
#[serde(deny_unknown_fields)]
pub struct Config {
    #[serde(default = "listen")]
    pub listen: String,
    #[serde(default)]
    pub policy: Preset,
    /// The slow first version of the proxy, kept so the difference can be measured.
    #[serde(default)]
    pub reparse: bool,
    /// Give up if no provider has started answering by then.
    #[serde(default = "deadline")]
    pub deadline_ms: u64,
    #[serde(default = "try_timeout")]
    pub try_timeout_ms: u64,
    #[serde(default, rename = "client")]
    pub clients: Vec<Client>,
    #[serde(rename = "model")]
    pub models: Vec<Model>,
}

#[derive(Deserialize, Clone, Copy, Default, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum Preset {
    Naive,
    #[default]
    Full,
}

/// Someone who may use the gateway. The key itself is read from an environment variable.
#[derive(Deserialize, Clone)]
#[serde(deny_unknown_fields)]
pub struct Client {
    pub name: String,
    pub key_env: String,
    pub budget_usd: f64,
    pub tokens_per_minute: Option<f64>,
}

#[derive(Deserialize, Clone)]
#[serde(deny_unknown_fields)]
pub struct Model {
    pub name: String,
    #[serde(rename = "target")]
    pub targets: Vec<Target>,
}

#[derive(Deserialize, Clone)]
#[serde(deny_unknown_fields)]
pub struct Target {
    /// Also the name of the header a caller can use to bring their own key: `x-key-<provider>`.
    pub provider: String,
    pub base_url: String,
    pub model: String,
    pub key_env: Option<String>,
    /// US dollars per million tokens.
    pub input: f64,
    pub cached: Option<f64>,
    pub output: f64,
    #[serde(default = "in_flight")]
    pub max_in_flight: u32,
}

impl Target {
    pub fn price(&self) -> Price {
        Price { input: self.input, cached: self.cached.unwrap_or(self.input), output: self.output }
    }
}

fn listen() -> String {
    "127.0.0.1:8787".into()
}
fn deadline() -> u64 {
    30_000
}
fn try_timeout() -> u64 {
    10_000
}
fn in_flight() -> u32 {
    512
}

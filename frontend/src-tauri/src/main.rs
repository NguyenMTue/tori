#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod shop;

use shop::{Shop, ShopReply};
use tauri::{webview::NewWindowResponse, State, WebviewUrl, WebviewWindowBuilder};

#[tauri::command]
async fn counter_request(
    shop: State<'_, Shop>,
    path: String,
    method: String,
    body: Option<String>,
    sale_key: Option<String>,
) -> Result<ShopReply, &'static str> {
    shop.request(&path, &method, body.as_deref(), sale_key.as_deref()).await
}

fn main() {
    let origin = option_env!("TORI_COUNTER_ORIGIN").unwrap_or("https://tori.invalid");
    let shop = Shop::new(origin).expect("invalid counter shop configuration");
    tauri::Builder::default()
        .manage(shop)
        .invoke_handler(tauri::generate_handler![counter_request])
        .setup(|app| {
            WebviewWindowBuilder::new(app, "counter", WebviewUrl::App("index.html".into()))
                .title("Tori Counter")
                .inner_size(1050.0, 760.0)
                .use_https_scheme(true)
                .on_navigation(|url| {
                    matches!((url.scheme(), url.host_str(), url.port()),
                        ("tauri", Some("localhost"), None) | ("https", Some("tauri.localhost"), None))
                        && matches!(url.path(), "/" | "/index.html")
                })
                .on_new_window(|_, _| NewWindowResponse::Deny)
                .build()?;
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("could not run the counter app");
}

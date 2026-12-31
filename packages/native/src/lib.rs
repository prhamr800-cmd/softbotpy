#[inline]
pub fn derive_rubika_secret_rs(auth_key: &str) -> Result<String, &'static str> {
    let bytes = auth_key.trim().as_bytes();
    if bytes.len() != 32 || !bytes.iter().all(|b| b.is_ascii_lowercase()) {
        return Err("rubika auth_key must be 32 lowercase ascii letters");
    }
    let mut out = [0u8; 32];
    for i in 0..8 {
        out[i] = shift_byte(bytes[16 + i]);
        out[8 + i] = shift_byte(bytes[i]);
        out[16 + i] = shift_byte(bytes[24 + i]);
        out[24 + i] = shift_byte(bytes[8 + i]);
    }
    Ok(String::from_utf8(out.to_vec()).expect("ascii"))
}

#[inline(always)]
fn shift_byte(b: u8) -> u8 {
    match b {
        b'0'..=b'9' => ((b - b'0' + 5) % 10) + b'0',
        b'a'..=b'z' => ((b - b'a' + 9) % 26) + b'a',
        _ => b,
    }
}

#[inline]
pub fn is_valid_token_rs(platform: &str, token: &str) -> bool {
    let t = token.trim();
    match platform {
        "telegram" | "bale" => {
            let min_secret = if platform == "telegram" { 30 } else { 24 };
            match t.split_once(':') {
                Some((id, secret)) => {
                    (6..=12).contains(&id.len())
                        && id.bytes().all(|b| b.is_ascii_digit())
                        && secret.len() >= min_secret
                        && secret.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
                }
                None => false,
            }
        }
        "soroush" => t.len() >= 16 && !t.bytes().any(|b| b.is_ascii_whitespace()),
        "rubika" => t.len() >= 20 && !t.bytes().any(|b| b.is_ascii_whitespace()),
        _ => false,
    }
}

#[inline]
pub fn is_valid_otp_rs(code: &str) -> bool {
    let c = code.trim();
    (4..=8).contains(&c.len()) && c.bytes().all(|b| b.is_ascii_digit())
}

#[inline]
pub fn mask_session_rs(session: &str) -> String {
    let s = session.trim();
    if s.len() <= 8 {
        return "***".to_owned();
    }
    let mut out = String::with_capacity(11);
    out.push_str(&s[..4]);
    out.push_str("...");
    out.push_str(&s[s.len() - 4..]);
    out
}

pub fn normalize_phone_rs(raw: &str, platform: &str) -> String {
    let mut buf = String::with_capacity(raw.len());
    for b in raw.bytes() {
        if b.is_ascii_digit() || b == b'+' {
            buf.push(b as char);
        }
    }
    if buf.is_empty() {
        return buf;
    }
    if platform == "rubika" {
        if let Some(rest) = buf.strip_prefix("+98") {
            return format!("98{rest}");
        }
        if buf.starts_with("09") && buf.len() == 11 {
            return format!("98{}", &buf[1..]);
        }
        if buf.starts_with('9') && buf.len() == 10 {
            return format!("98{buf}");
        }
        return buf.trim_start_matches('+').to_owned();
    }
    if buf.starts_with("09") && buf.len() == 11 {
        return format!("+98{}", &buf[1..]);
    }
    if buf.starts_with("989") && buf.len() == 12 {
        return format!("+{buf}");
    }
    buf
}

#[cfg(feature = "python")]
mod py {
    use pyo3::prelude::*;
    use super::{
        derive_rubika_secret_rs, is_valid_otp_rs, is_valid_token_rs, mask_session_rs,
        normalize_phone_rs,
    };

    #[pyfunction]
    fn derive_rubika_secret(auth_key: &str) -> PyResult<String> {
        derive_rubika_secret_rs(auth_key).map_err(pyo3::exceptions::PyValueError::new_err)
    }

    #[pyfunction]
    fn is_valid_token(platform: &str, token: &str) -> bool {
        is_valid_token_rs(platform, token)
    }

    #[pyfunction]
    fn is_valid_otp(code: &str) -> bool {
        is_valid_otp_rs(code)
    }

    #[pyfunction]
    fn mask_session(session: &str) -> String {
        mask_session_rs(session)
    }

    #[pyfunction]
    fn normalize_phone(raw: &str, platform: &str) -> String {
        normalize_phone_rs(raw, platform)
    }

    #[pymodule]
    fn softbotpy_native(m: &Bound<'_, PyModule>) -> PyResult<()> {
        m.add_function(wrap_pyfunction!(derive_rubika_secret, m)?)?;
        m.add_function(wrap_pyfunction!(is_valid_token, m)?)?;
        m.add_function(wrap_pyfunction!(is_valid_otp, m)?)?;
        m.add_function(wrap_pyfunction!(mask_session, m)?)?;
        m.add_function(wrap_pyfunction!(normalize_phone, m)?)?;
        Ok(())
    }
}

#[cfg(feature = "wasm")]
mod wasm {
    use wasm_bindgen::prelude::*;
    use super::{is_valid_otp_rs, is_valid_token_rs, mask_session_rs, normalize_phone_rs};

    #[wasm_bindgen]
    pub fn is_valid_token(platform: &str, token: &str) -> bool {
        is_valid_token_rs(platform, token)
    }

    #[wasm_bindgen]
    pub fn is_valid_otp(code: &str) -> bool {
        is_valid_otp_rs(code)
    }

    #[wasm_bindgen]
    pub fn mask_session(session: &str) -> String {
        mask_session_rs(session)
    }

    #[wasm_bindgen]
    pub fn normalize_phone(raw: &str, platform: &str) -> String {
        normalize_phone_rs(raw, platform)
    }
}

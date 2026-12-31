# SoftBotPy

High-speed, strongly typed hybrid Python & JavaScript/TypeScript SDK unifying **Telegram**, **Bale**, **Soroush+**, and **Rubika**.

## Install

```bash
# Python (PyPI) — turbo extras include uvloop, orjson, msgspec
pip install "softbotpy[turbo]"

# JavaScript / TypeScript (npm)
npm install @softbotpy/core

# Optional native Rust accelerator (PyO3 + WASM)
cd packages/native && cargo build --release
```

## Highlights
- Platform-first authentication flow with pre-compiled validation and phone normalization
- HTTP/2 connection pooling, pre-encoded JSON bytes (`orjson` / `msgspec`), and optional `uvloop`
- Zero-allocation Token Bucket rate limiter and O(1) TTL response cache
- Optional native Rust/PyO3 + WebAssembly hot-path accelerator (`packages/native`)
- Ready-to-publish monorepo with pytest, vitest, and GitHub Actions CI/CD

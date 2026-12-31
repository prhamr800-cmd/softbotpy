#include "softbotpy_core.h"
#include <array>

namespace {

constexpr std::array<char, 256> build_rubika_lut() noexcept {
  std::array<char, 256> lut{};
  for (int i = 0; i < 256; ++i) lut[i] = static_cast<char>(i);
  for (int c = 'a'; c <= 'z'; ++c) {
    lut[c] = static_cast<char>('z' - (c - 'a'));
  }
  return lut;
}

constexpr auto RUBIKA_LUT = build_rubika_lut();

}  // namespace

extern "C" {

int softbotpy_derive_rubika_secret(const char* auth_key, size_t len, char* out_buf) {
  if (!auth_key || !out_buf || len != 32) return -1;
  for (size_t i = 0; i < 32; ++i) {
    unsigned char ch = static_cast<unsigned char>(auth_key[i]);
    if (ch < 'a' || ch > 'z') return -2;
  }
  for (size_t i = 0; i < 8; ++i) {
    out_buf[i]      = RUBIKA_LUT[static_cast<unsigned char>(auth_key[16 + i])];
    out_buf[8 + i]  = RUBIKA_LUT[static_cast<unsigned char>(auth_key[i])];
    out_buf[16 + i] = RUBIKA_LUT[static_cast<unsigned char>(auth_key[24 + i])];
    out_buf[24 + i] = RUBIKA_LUT[static_cast<unsigned char>(auth_key[8 + i])];
  }
  return 0;
}

int softbotpy_validate_bot_token(const char* token, size_t len) {
  if (!token || len < 26 || len > 128) return 0;
  size_t colon = len;
  for (size_t i = 0; i < len; ++i) {
    char c = token[i];
    if (c == ':') {
      colon = i;
      break;
    }
    if (c < '0' || c > '9') return 0;
  }
  if (colon < 6 || colon > 15 || (len - colon - 1) < 20) return 0;
  for (size_t i = colon + 1; i < len; ++i) {
    char c = token[i];
    bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-';
    if (!ok) return 0;
  }
  return 1;
}

int softbotpy_normalize_iran_phone(const char* input, size_t len, char* out_buf) {
  if (!input || !out_buf || len == 0) return -1;
  char digits[16];
  size_t count = 0;
  for (size_t i = 0; i < len && count < 15; ++i) {
    if (input[i] >= '0' && input[i] <= '9') digits[count++] = input[i];
  }
  if (count == 11 && digits[0] == '0' && digits[1] == '9') {
    out_buf[0] = '9';
    out_buf[1] = '8';
    for (size_t i = 1; i < 11; ++i) out_buf[i + 1] = digits[i];
    out_buf[12] = '\0';
    return 0;
  }
  if (count == 12 && digits[0] == '9' && digits[1] == '8' && digits[2] == '9') {
    for (size_t i = 0; i < 12; ++i) out_buf[i] = digits[i];
    out_buf[12] = '\0';
    return 0;
  }
  return -2;
}

}  // extern "C"

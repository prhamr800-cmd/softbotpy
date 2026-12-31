#pragma once
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// Derives the 32-byte Rubika secret key into out_buf (length >= 32). Returns 0 on success.
int softbotpy_derive_rubika_secret(const char* auth_key, size_t len, char* out_buf);

// Branchless validation for Telegram/Bale bot token format ("digits:secret"). Returns 1 if valid.
int softbotpy_validate_bot_token(const char* token, size_t len);

// Zero-allocation Iran mobile normalizer -> "989xxxxxxxxx" for Rubika (out_buf >= 13 bytes).
int softbotpy_normalize_iran_phone(const char* input, size_t len, char* out_buf);

#ifdef __cplusplus
}
#endif

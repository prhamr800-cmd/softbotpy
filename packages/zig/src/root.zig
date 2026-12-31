const RUBIKA_LUT: [256]u8 = blk: {
    var table: [256]u8 = undefined;
    for (0..256) |i| table[i] = @intCast(i);
    var c: usize = 'a';
    while (c <= 'z') : (c += 1) {
        table[c] = @intCast('z' - (c - 'a'));
    }
    break :blk table;
};

export fn softbotpy_zig_derive_rubika(auth_ptr: [*]const u8, len: usize, out_ptr: [*]u8) i32 {
    if (len != 32) return -1;
    var i: usize = 0;
    while (i < 32) : (i += 1) {
        const ch = auth_ptr[i];
        if (ch < 'a' or ch > 'z') return -2;
    }
    var j: usize = 0;
    while (j < 8) : (j += 1) {
        out_ptr[j] = RUBIKA_LUT[auth_ptr[16 + j]];
        out_ptr[8 + j] = RUBIKA_LUT[auth_ptr[j]];
        out_ptr[16 + j] = RUBIKA_LUT[auth_ptr[24 + j]];
        out_ptr[24 + j] = RUBIKA_LUT[auth_ptr[8 + j]];
    }
    return 0;
}

export fn softbotpy_zig_validate_token(ptr: [*]const u8, len: usize) i32 {
    if (len < 26 or len > 128) return 0;
    var colon: usize = len;
    var i: usize = 0;
    while (i < len) : (i += 1) {
        const c = ptr[i];
        if (c == ':') {
            colon = i;
            break;
        }
        if (c < '0' or c > '9') return 0;
    }
    if (colon < 6 or colon > 15 or (len - colon - 1) < 20) return 0;
    var k: usize = colon + 1;
    while (k < len) : (k += 1) {
        const c = ptr[k];
        const ok = (c >= 'A' and c <= 'Z') or (c >= 'a' and c <= 'z') or (c >= '0' and c <= '9') or c == '_' or c == '-';
        if (!ok) return 0;
    }
    return 1;
}

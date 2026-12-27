#pragma once

#include <ctype.h>
#include <inttypes.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <ps5/kernel.h>

/* Official PS5 libSceRegMgr / libSceUserService / libkernel symbols */
int sceRegMgrGetInt(int key, int *val);
int sceRegMgrGetStr(int key, char *val, size_t size);
int sceRegMgrGetBin(int key, void *val, size_t size);
int sceRegMgrSetInt(int key, int val);
int sceRegMgrSetStr(int key, const char *val, size_t size);
int sceRegMgrSetBin(int key, const void *val, size_t size);
int sceUserServiceInitialize(void *param);
int sceUserServiceGetForegroundUser(int *user_id);

typedef int (*fn_get_rp_allowed_t)(int user_id, int *out);
typedef int (*fn_set_rp_allowed_t)(int user_id, int allowed);

static inline int resolve_rp_allowed_syms(fn_get_rp_allowed_t *get_out, fn_set_rp_allowed_t *set_out) {
    uint32_t handle = 0;
    if (get_out) *get_out = NULL;
    if (set_out) *set_out = NULL;
    if (kernel_dynlib_handle(-1, "libSceUserService.sprx", &handle) != 0 || handle == 0) {
        return -1;
    }
    intptr_t g = kernel_dynlib_dlsym(-1, handle, "sceUserServiceGetIsRemotePlayAllowed");
    intptr_t s = kernel_dynlib_dlsym(-1, handle, "sceUserServiceSetIsRemotePlayAllowed");
    if (get_out) *get_out = (fn_get_rp_allowed_t)(uintptr_t)g;
    if (set_out) *set_out = (fn_set_rp_allowed_t)(uintptr_t)s;
    return (g != 0 && s != 0) ? 0 : -2;
}

/* Double-read probe: confirms getter genuinely wrote *out. */
static inline int read_rp_allowed_checked(fn_get_rp_allowed_t get_fn, int user_id, int *out) {
    if (!get_fn || !out) return -1;
    int a = 0, b = 1;
    int rc = get_fn(user_id, &a);
    if (rc != 0) return rc;
    rc = get_fn(user_id, &b);
    if (rc != 0) return rc;
    if (a != b || (a != 0 && a != 1)) return -22;
    *out = a;
    return 0;
}

typedef struct notify_request {
    char useless1[45];
    char message[3075];
} notify_request_t;

int sceKernelSendNotificationRequest(int, notify_request_t *, size_t, int);

static inline void ps5_notify(const char *fmt, ...) {
    notify_request_t req;
    va_list args;
    memset(&req, 0, sizeof(req));
    va_start(args, fmt);
    vsnprintf(req.message, sizeof(req.message), fmt, args);
    va_end(args);
    sceKernelSendNotificationRequest(0, &req, sizeof(req), 0);
}

/* Global REMOTEPLAY & SYSTEM registry keys */
#define REG_KEY_SYSTEM_LANGUAGE              0x02020000
#define REG_KEY_REMOTEPLAY_RP_ENABLE         1098973184
#define REG_KEY_REMOTEPLAY_AP_FLAG           1099038720
#define REG_KEY_REMOTEPLAY_USER_BIND_MODE    1103167488
#define REG_KEY_REMOTEPLAY_IGNORE_PROHIBIT   1103233024
#define REG_KEY_REMOTEPLAY_4K_STREAMING      1103364096

/* Per-user registry keys (slot = 1..16, stride = 65536) */
static inline int slot_key(int slot, uint32_t base) {
    return (int)(base + (uint32_t)(slot - 1) * 65536U);
}

#define REG_BASE_USER_ID         125829376U /* int */
#define REG_BASE_USERNAME        125829632U /* str 32 */
#define REG_BASE_FLAG_1          125830144U /* int (0x48) */
#define REG_BASE_ACCOUNT_ID      125830400U /* bin 8 */
#define REG_BASE_EMAIL           125830656U /* str 65 */
#define REG_BASE_ACCOUNT_FLAGS   125831168U /* int (0x50, 0x1002 = OffAct) */
#define REG_BASE_FLAG_3          125831424U /* int (0x4C) */
#define REG_BASE_FLAG_5C         125832960U /* int (0x5C, user_status: 1=new, 2=finalized) */
#define REG_BASE_USER_RP_ENABLE  125859841U /* int (FW 10.00+ per-user RP switch) */
#define REG_BASE_NP_ENV          125874183U /* str 17 ("np") */
#define REG_BASE_SIGNIN_FLAG     125874185U /* int (0x1F8) */
#define REG_BASE_FIELD_1FC       125874186U /* int (0x1FC) */
#define REG_BASE_ONLINE_ID       125874188U /* str 17 */
#define REG_BASE_EXT_1100        125874189U /* str 65 */
#define REG_BASE_COUNTRY         125874190U /* str 3  (0x1BE, MUST be "jp" on Japan-locked CFI-2200!) */
#define REG_BASE_LANGUAGE        125874191U /* str 6  (0x1C1, "ja") */
#define REG_BASE_LOCALE          125874192U /* str 36 (0x1C7, "ja-JP") */
#define REG_BASE_EXT_1141        125874193U /* str 11 */
#define REG_BASE_FIELD_1F4       125874194U /* int (0x1F4) */
#define REG_BASE_EXT_114C        125874195U /* str 65 */

/* RFC 4648 single-'=' Base64 for 8-byte little-endian PS5 Account ID */
static inline void encode_account_id_b64(uint64_t val, char out[13]) {
    static const char tbl[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    uint8_t b[8];
    for (int i = 0; i < 8; i++) {
        b[i] = (uint8_t)((val >> (i * 8)) & 0xFFU);
    }
    out[0]  = tbl[(b[0] >> 2) & 0x3F];
    out[1]  = tbl[((b[0] & 0x03) << 4) | (b[1] >> 4)];
    out[2]  = tbl[((b[1] & 0x0F) << 2) | (b[2] >> 6)];
    out[3]  = tbl[b[2] & 0x3F];
    out[4]  = tbl[(b[3] >> 2) & 0x3F];
    out[5]  = tbl[((b[3] & 0x03) << 4) | (b[4] >> 4)];
    out[6]  = tbl[((b[4] & 0x0F) << 2) | (b[5] >> 6)];
    out[7]  = tbl[b[5] & 0x3F];
    out[8]  = tbl[(b[6] >> 2) & 0x3F];
    out[9]  = tbl[((b[6] & 0x03) << 4) | (b[7] >> 4)];
    out[10] = tbl[(b[7] & 0x0F) << 2];
    out[11] = '=';
    out[12] = '\0';
}

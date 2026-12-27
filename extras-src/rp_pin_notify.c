#include "common_reg.h"
#include <time.h>
#include <unistd.h>

/* Headless PS5 Remote Play Live Permission + PIN Pairing Helper (FW 13.60 - 14.42).
 *
 * Bypasses PS5 Settings UI's NP-102941-7 PSN sign-in gate and double-'=' Base64 bugs:
 *  1. Verifies foreground user is activated (account_id != 0).
 *  2. Calls sceUserServiceSetIsRemotePlayAllowed(fg_uid, 1) (zero registry/file writes).
 *  3. Calls sceRemoteplayInitialize + sceRemoteplayGeneratePinCode(&pin).
 *  4. Writes 8-digit PIN + RFC 4648 single-'=' Base64 Account ID to /data/rp_pin.txt and PS5 notification.
 *  5. Polls sceRemoteplayConfirmDeviceRegist for up to 180s until pairing finishes.
 */
int sceRemoteplayInitialize(void *, size_t);
int sceRemoteplayGeneratePinCode(uint32_t *);
int sceRemoteplayConfirmDeviceRegist(int *, int *);
int sceRemoteplayNotifyPinCodeError(int);

static void write_status_file(const char *status, int slot, int uid, const char *name,
                              uint64_t aid, const char *b64, uint32_t pin,
                              int live_rp, int pair_stat, int pair_err) {
    FILE *fp = fopen("/data/rp_pin.txt", "w");
    if (!fp) return;
    fprintf(fp, "status=%s\n", status);
    fprintf(fp, "slot=%d\n", slot);
    fprintf(fp, "user_id=0x%08x\n", (uint32_t)uid);
    fprintf(fp, "username=%s\n", name);
    fprintf(fp, "account_id_hex=0x%016" PRIx64 "\n", aid);
    fprintf(fp, "account_id_dec=%" PRIu64 "\n", aid);
    fprintf(fp, "account_id_b64=%s\n", b64);
    fprintf(fp, "pin=%08u\n", pin);
    fprintf(fp, "pin_fmt=%04u %04u\n", pin / 10000U, pin % 10000U);
    fprintf(fp, "live_rp_allowed=%d\n", live_rp);
    fprintf(fp, "pair_stat=%d\n", pair_stat);
    fprintf(fp, "pair_err=0x%x\n", (uint32_t)pair_err);
    fclose(fp);
}

int main(void) {
    sceUserServiceInitialize(NULL);

    int fg_uid = 0;
    if (sceUserServiceGetForegroundUser(&fg_uid) != 0 || fg_uid <= 0) {
        ps5_notify("rp_pin_notify ABORT: no foreground user");
        return 1;
    }

    int fg_slot = 0;
    char fg_name[32];
    uint64_t fg_aid = 0;
    memset(fg_name, 0, sizeof(fg_name));
    for (int s = 1; s <= 16; s++) {
        int u = 0;
        if (sceRegMgrGetInt(slot_key(s, REG_BASE_USER_ID), &u) == 0 && u == fg_uid) {
            fg_slot = s;
            sceRegMgrGetStr(slot_key(s, REG_BASE_USERNAME), fg_name, sizeof(fg_name));
            sceRegMgrGetBin(slot_key(s, REG_BASE_ACCOUNT_ID), &fg_aid, sizeof(fg_aid));
            break;
        }
    }
    if (fg_slot <= 0 || fg_aid == 0) {
        ps5_notify("rp_pin_notify ABORT: activate user first (account_id == 0)");
        return 2;
    }

    char b64[13];
    encode_account_id_b64(fg_aid, b64);

    /* Ensure runtime IsRemotePlayAllowed == 1 for offline profile */
    int live_rp = -1;
    fn_get_rp_allowed_t get_fn = NULL;
    fn_set_rp_allowed_t set_fn = NULL;
    if (resolve_rp_allowed_syms(&get_fn, &set_fn) == 0) {
        if (read_rp_allowed_checked(get_fn, fg_uid, &live_rp) == 0 && live_rp == 0) {
            if (set_fn(fg_uid, 1) == 0) {
                (void)read_rp_allowed_checked(get_fn, fg_uid, &live_rp);
            }
        }
    }

    int ret = sceRemoteplayInitialize(NULL, 0);
    if (ret != 0) {
        write_status_file("INIT_FAILED", fg_slot, fg_uid, fg_name, fg_aid, b64, 0, live_rp, -1, ret);
        ps5_notify("rp_pin_notify ERR: sceRemoteplayInitialize=0x%x", (uint32_t)ret);
        return 3;
    }

    /* Cancel any stale PIN session before generating a fresh 8-digit PIN */
    (void)sceRemoteplayNotifyPinCodeError(1);

    uint32_t pin = 0;
    ret = sceRemoteplayGeneratePinCode(&pin);
    if (ret != 0) {
        write_status_file("GENPIN_FAILED", fg_slot, fg_uid, fg_name, fg_aid, b64, 0, live_rp, -1, ret);
        ps5_notify("rp_pin_notify ERR: GeneratePinCode=0x%x", (uint32_t)ret);
        return 4;
    }

    write_status_file("WAITING", fg_slot, fg_uid, fg_name, fg_aid, b64, pin, live_rp, 0, 0);
    ps5_notify("Remote Play PIN (%s)\nPIN: %04u %04u\nID: %s", fg_name, pin / 10000U, pin % 10000U, b64);

    time_t end_time = time(NULL) + 180;
    time_t last_notify = time(NULL);

    while (1) {
        time_t now = time(NULL);
        if (now >= end_time) {
            (void)sceRemoteplayNotifyPinCodeError(1);
            write_status_file("EXPIRED", fg_slot, fg_uid, fg_name, fg_aid, b64, pin, live_rp, 0, 0);
            ps5_notify("Remote Play PIN expired");
            return 0;
        }

        int pair_stat = 0, pair_err = 0;
        if (sceRemoteplayConfirmDeviceRegist(&pair_stat, &pair_err) == 0) {
            if (pair_stat == 2) {
                write_status_file("PAIRED_OK", fg_slot, fg_uid, fg_name, fg_aid, b64, pin, live_rp, pair_stat, pair_err);
                ps5_notify("Remote Play PAIRED OK! (%s)", fg_name);
                return 0;
            }
            if (pair_stat == 3 || pair_stat == 4) {
                write_status_file("PAIR_FAILED", fg_slot, fg_uid, fg_name, fg_aid, b64, pin, live_rp, pair_stat, pair_err);
                if (pair_err == (int)0x80FC1047U) {
                    ps5_notify("Remote Play FAIL: wrong PIN");
                } else if (pair_err == (int)0x80FC1040U) {
                    ps5_notify("Remote Play FAIL: wrong Account ID");
                } else if (pair_err == (int)0x80FC1041U) {
                    ps5_notify("Remote Play FAIL: reboot PS5 once after activation");
                } else {
                    ps5_notify("Remote Play FAIL: stat=%d err=0x%x", pair_stat, (uint32_t)pair_err);
                }
                return 5;
            }
        }

        if ((now - last_notify) >= 45) {
            ps5_notify("Remote Play PIN (%s)\nPIN: %04u %04u\nID: %s (%lds left)",
                       fg_name, pin / 10000U, pin % 10000U, b64, (long)(end_time - now));
            last_notify = now;
        }
        sleep(1);
    }
}

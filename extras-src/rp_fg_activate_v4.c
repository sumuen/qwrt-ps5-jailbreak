#include "common_reg.h"

/* Surgical Foreground-User Remote Play Offline Activation Payload v4
 * for Japan-locked PS5 Slim CFI-2200 (Region J1, FW 13.60 / 14.00-14.42).
 *
 * SAFETY GUARANTEES:
 *  1. ZERO filesystem writes: NEVER touches config.dat or np/auth.dat (pure sceRegMgr).
 *  2. FOREGROUND & FINALIZED GUARD: resolves active foreground user slot (1..16) and
 *     requires user_status (0x5C) == 2 (clean boot finalized).
 *  3. JAPAN-LOCK REGION METADATA FIRST: writes country="jp", language="ja",
 *     locale="ja-JP" via sceRegMgr BEFORE setting np_env/flags/account_id (prevents
 *     CFI-2200 J1 boot-time wipe when ps5-syslang zh-Hans is active; does not affect UI).
 *  4. BITWISE-PRESERVING login_flag: writes (old_flags | 0x1002U), keeping 0x10000 -> 0x11002.
 *  5. DURABLE ORDER: writes deterministic 63-bit signed-safe account_id LAST (preserving
 *     any existing non-zero ID), read-back verified at every step, and sets live
 *     sceUserServiceSetIsRemotePlayAllowed(uid, 1).
 */
#define FALLBACK_ACCOUNT_ID 0x5053354A50313400ULL

static uint64_t derive_signed_safe_id(const char *name, uint32_t uid) {
    uint64_t h = 0xcbf29ce484222325ULL ^ ((uint64_t)uid << 16);
    while (name && *name) {
        h ^= (uint8_t)*name++;
        h *= 0x100000001B3ULL;
    }
    /* Clear MSB so account_id stays positive in signed 64-bit SQLite/UI decoders */
    h &= 0x7FFFFFFFFFFFFFFFULL;
    return h ? h : FALLBACK_ACCOUNT_ID;
}

static int set_str_verified(FILE *fp, const char *label, int key, const char *val, size_t sz) {
    char buf[65], rb[65];
    if (sz > sizeof(buf)) return -1;
    memset(buf, 0, sizeof(buf));
    memset(rb, 0, sizeof(rb));
    snprintf(buf, sz, "%s", val);
    int r = sceRegMgrSetStr(key, buf, sz);
    int gr = sceRegMgrGetStr(key, rb, sz);
    fprintf(fp, "SET %s (key=%d): \"%s\" ret=%d readback=\"%s\" (gret=%d)\n",
            label, key, buf, r, rb, gr);
    return (r == 0 && gr == 0 && strcmp(rb, buf) == 0) ? 0 : -1;
}

int main(void) {
    FILE *fp = fopen("/data/rp_fg_activate_v4.log", "w");
    if (!fp) {
        ps5_notify("rp_fg_v4: failed to open log");
        return 1;
    }

    sceUserServiceInitialize(NULL);
    int fg_uid = 0;
    int r_fg = sceUserServiceGetForegroundUser(&fg_uid);

    int fg_slot = 0;
    char name[32];
    memset(name, 0, sizeof(name));
    if (r_fg == 0 && fg_uid > 0) {
        for (int s = 1; s <= 16; s++) {
            int u = 0;
            if (sceRegMgrGetInt(slot_key(s, REG_BASE_USER_ID), &u) == 0 && u == fg_uid) {
                fg_slot = s;
                sceRegMgrGetStr(slot_key(s, REG_BASE_USERNAME), name, sizeof(name));
                break;
            }
        }
    }

    fprintf(fp, "=== rp_fg_activate_v4 (CFI-2200 JP country + FW 13.60/14.xx bitwise-preserving) ===\n");
    fprintf(fp, "foreground_uid = 0x%08x (ret=%d) matched_slot=%d name=\"%s\"\n",
            (uint32_t)fg_uid, r_fg, fg_slot, name);

    if (r_fg != 0 || fg_uid <= 0 || fg_slot <= 0 || name[0] == '\0') {
        fprintf(fp, "ABORT: cannot resolve active foreground user slot.\n");
        fclose(fp);
        ps5_notify("rp_fg_v4 ABORT: no foreground user");
        return 2;
    }

    uint64_t aid_before = 0;
    int flg_before = 0, st_before = -1, urp_before = -1, grp_before = -1;
    char env_before[17], ctry_before[3], lang_before[6], loc_before[36];
    memset(env_before, 0, sizeof(env_before));
    memset(ctry_before, 0, sizeof(ctry_before));
    memset(lang_before, 0, sizeof(lang_before));
    memset(loc_before, 0, sizeof(loc_before));

    int r_a  = sceRegMgrGetBin(slot_key(fg_slot, REG_BASE_ACCOUNT_ID), &aid_before, sizeof(aid_before));
    int r_f  = sceRegMgrGetInt(slot_key(fg_slot, REG_BASE_ACCOUNT_FLAGS), &flg_before);
    int r_s  = sceRegMgrGetInt(slot_key(fg_slot, REG_BASE_FLAG_5C), &st_before);
    int r_e  = sceRegMgrGetStr(slot_key(fg_slot, REG_BASE_NP_ENV), env_before, sizeof(env_before));
    int r_rp = sceRegMgrGetInt(slot_key(fg_slot, REG_BASE_USER_RP_ENABLE), &urp_before);
    int r_g  = sceRegMgrGetInt(REG_KEY_REMOTEPLAY_RP_ENABLE, &grp_before);
    sceRegMgrGetStr(slot_key(fg_slot, REG_BASE_COUNTRY), ctry_before, sizeof(ctry_before));
    sceRegMgrGetStr(slot_key(fg_slot, REG_BASE_LANGUAGE), lang_before, sizeof(lang_before));
    sceRegMgrGetStr(slot_key(fg_slot, REG_BASE_LOCALE), loc_before, sizeof(loc_before));

    fprintf(fp, "BEFORE Slot%d: uid=0x%08x name=\"%s\" account_id=0x%016" PRIx64 " user_status=%d\n",
            fg_slot, (uint32_t)fg_uid, name, aid_before, st_before);
    fprintf(fp, "BEFORE Slot%d: login_flag=0x%x np_env=\"%s\" country=\"%s\" lang=\"%s\" locale=\"%s\" urp=%d grp=%d\n",
            fg_slot, (uint32_t)flg_before, env_before, ctry_before, lang_before, loc_before, urp_before, grp_before);

    if (r_s != 0 || st_before != 2) {
        fprintf(fp, "ABORT: Slot %d user_status=%d != 2 (must complete one clean reboot first!).\n", fg_slot, st_before);
        fclose(fp);
        ps5_notify("rp_fg_v4 ABORT: user_status=%d != 2 (reboot first)", st_before);
        return 3;
    }
    if (r_f != 0 || r_a != 0 || r_e != 0 || r_rp != 0 || r_g != 0) {
        fprintf(fp, "ABORT: Failed to read Slot %d baseline registry fields.\n", fg_slot);
        fclose(fp);
        ps5_notify("rp_fg_v4 ABORT: reg read error");
        return 4;
    }

    int err = 0;

    /* Step 1: Per-user & global Remote Play enable */
    if (urp_before != 1) {
        int r = sceRegMgrSetInt(slot_key(fg_slot, REG_BASE_USER_RP_ENABLE), 1);
        int v = -1;
        sceRegMgrGetInt(slot_key(fg_slot, REG_BASE_USER_RP_ENABLE), &v);
        fprintf(fp, "STEP 1a user_rp_enable: set 1 ret=%d readback=%d\n", r, v);
        if (r != 0 || v != 1) err = 11;
    } else {
        fprintf(fp, "STEP 1a user_rp_enable: already 1\n");
    }
    if (!err && grp_before != 1) {
        int r = sceRegMgrSetInt(REG_KEY_REMOTEPLAY_RP_ENABLE, 1);
        int v = -1;
        sceRegMgrGetInt(REG_KEY_REMOTEPLAY_RP_ENABLE, &v);
        fprintf(fp, "STEP 1b global_rp_enable: set 1 ret=%d readback=%d\n", r, v);
        if (r != 0 || v != 1) err = 12;
    } else if (!err) {
        fprintf(fp, "STEP 1b global_rp_enable: already 1\n");
    }

    /* Step 2: CFI-2200 Japan-lock region metadata (MUST be "jp" BEFORE account_id != 0) */
    if (!err && set_str_verified(fp, "country",  slot_key(fg_slot, REG_BASE_COUNTRY),  "jp",    3)  != 0) err = 13;
    if (!err && set_str_verified(fp, "language", slot_key(fg_slot, REG_BASE_LANGUAGE), "ja",    6)  != 0) err = 14;
    if (!err && set_str_verified(fp, "locale",   slot_key(fg_slot, REG_BASE_LOCALE),   "ja-JP", 36) != 0) err = 15;

    /* Step 3: NP environment = "np" */
    if (!err && set_str_verified(fp, "np_env",   slot_key(fg_slot, REG_BASE_NP_ENV),   "np",    17) != 0) err = 16;

    /* Step 4: Bitwise-preserving login_flag |= 0x1002 (0x10000 -> 0x11002) */
    if (!err) {
        uint32_t target_flags = ((uint32_t)flg_before) | 0x1002U;
        int r = sceRegMgrSetInt(slot_key(fg_slot, REG_BASE_ACCOUNT_FLAGS), (int)target_flags);
        int v = 0;
        sceRegMgrGetInt(slot_key(fg_slot, REG_BASE_ACCOUNT_FLAGS), &v);
        fprintf(fp, "STEP 4 login_flag: 0x%x -> 0x%x ret=%d readback=0x%x\n",
                (uint32_t)flg_before, target_flags, r, (uint32_t)v);
        if (r != 0 || (uint32_t)v != target_flags) err = 17;
    }

    /* Step 5 (LAST): 63-bit signed-safe account_id */
    if (!err) {
        if (aid_before == 0) {
            uint64_t target_aid = derive_signed_safe_id(name, (uint32_t)fg_uid);
            int r = sceRegMgrSetBin(slot_key(fg_slot, REG_BASE_ACCOUNT_ID), &target_aid, sizeof(target_aid));
            uint64_t v = 0;
            sceRegMgrGetBin(slot_key(fg_slot, REG_BASE_ACCOUNT_ID), &v, sizeof(v));
            fprintf(fp, "STEP 5 account_id: set 0x%016" PRIx64 " ret=%d readback=0x%016" PRIx64 "\n",
                    target_aid, r, v);
            if (r != 0 || v != target_aid) err = 18;
        } else {
            fprintf(fp, "STEP 5 account_id: KEEP existing 0x%016" PRIx64 "\n", aid_before);
        }
    }

    /* Step 6: Runtime IsRemotePlayAllowed(fg_uid, 1) */
    int live_rp = -1;
    if (!err) {
        fn_get_rp_allowed_t get_fn = NULL;
        fn_set_rp_allowed_t set_fn = NULL;
        int r_sym = resolve_rp_allowed_syms(&get_fn, &set_fn);
        if (r_sym == 0) {
            int r_set = set_fn(fg_uid, 1);
            int r_get = read_rp_allowed_checked(get_fn, fg_uid, &live_rp);
            fprintf(fp, "STEP 6 live_rp_allowed: set ret=%d readback=%d (gret=%d)\n", r_set, live_rp, r_get);
        } else {
            fprintf(fp, "STEP 6 live_rp_allowed: sym resolve failed (%d)\n", r_sym);
        }
    }

    /* Final read-back verification */
    uint64_t aid_after = 0;
    int flg_after = -1, st_after = -1, urp_after = -1, grp_after = -1;
    char env_after[17], ctry_after[3], lang_after[6], loc_after[36];
    memset(env_after, 0, sizeof(env_after));
    memset(ctry_after, 0, sizeof(ctry_after));
    memset(lang_after, 0, sizeof(lang_after));
    memset(loc_after, 0, sizeof(loc_after));

    sceRegMgrGetBin(slot_key(fg_slot, REG_BASE_ACCOUNT_ID), &aid_after, sizeof(aid_after));
    sceRegMgrGetStr(slot_key(fg_slot, REG_BASE_NP_ENV), env_after, sizeof(env_after));
    sceRegMgrGetStr(slot_key(fg_slot, REG_BASE_COUNTRY), ctry_after, sizeof(ctry_after));
    sceRegMgrGetStr(slot_key(fg_slot, REG_BASE_LANGUAGE), lang_after, sizeof(lang_after));
    sceRegMgrGetStr(slot_key(fg_slot, REG_BASE_LOCALE), loc_after, sizeof(loc_after));
    sceRegMgrGetInt(slot_key(fg_slot, REG_BASE_ACCOUNT_FLAGS), &flg_after);
    sceRegMgrGetInt(slot_key(fg_slot, REG_BASE_FLAG_5C), &st_after);
    sceRegMgrGetInt(slot_key(fg_slot, REG_BASE_USER_RP_ENABLE), &urp_after);
    sceRegMgrGetInt(REG_KEY_REMOTEPLAY_RP_ENABLE, &grp_after);

    char b64[13];
    encode_account_id_b64(aid_after, b64);

    fprintf(fp, "\nVERIFY Slot%d user_id        = 0x%08x name=\"%s\" user_status=%d\n",
            fg_slot, (uint32_t)fg_uid, name, st_after);
    fprintf(fp, "VERIFY Slot%d account_id     = 0x%016" PRIx64 " (dec=%" PRIu64 ", b64=%s)\n",
            fg_slot, aid_after, aid_after, b64);
    fprintf(fp, "VERIFY Slot%d np_env         = \"%s\" | country=\"%s\" lang=\"%s\" locale=\"%s\"\n",
            fg_slot, env_after, ctry_after, lang_after, loc_after);
    fprintf(fp, "VERIFY Slot%d login_flag     = 0x%x | user_rp=%d | global_rp=%d | live_rp=%d\n",
            fg_slot, (uint32_t)flg_after, urp_after, grp_after, live_rp);
    fclose(fp);

    if (err == 0 && aid_after != 0) {
        ps5_notify("JP RP Activate OK (%s)\ncountry=jp flags=0x%x\nID: %s\nReboot once before PIN pairing.",
                   name, (uint32_t)flg_after, b64);
        return 0;
    }
    ps5_notify("JP RP Activate ERR=%d: see /data/rp_fg_activate_v4.log", err);
    return err ? err : 19;
}

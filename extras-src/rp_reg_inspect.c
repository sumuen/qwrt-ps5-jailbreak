#include "common_reg.h"

/* 100% READ-ONLY PS5 Remote Play & Multi-User Registry Inspector.
 * Writes report to /data/rp_reg_inspect.txt and stdout. Never modifies any key or file.
 */
int main(void) {
    FILE *fp = fopen("/data/rp_reg_inspect.txt", "w");
    if (!fp) {
        ps5_notify("rp_reg_inspect: failed to open /data/rp_reg_inspect.txt");
        return 1;
    }

    sceUserServiceInitialize(NULL);
    fn_get_rp_allowed_t get_rp_fn = NULL;
    fn_set_rp_allowed_t set_rp_fn = NULL;
    int r_syms = resolve_rp_allowed_syms(&get_rp_fn, &set_rp_fn);

    int fg_uid = 0;
    int r_fg = sceUserServiceGetForegroundUser(&fg_uid);

    int sys_lang = -1;
    int r_sl = sceRegMgrGetInt(REG_KEY_SYSTEM_LANGUAGE, &sys_lang);

    int rp_enable = -1, rp_ap = -1, rp_bind = -1, rp_ignore = -1, rp_4k = -1;
    int r_en = sceRegMgrGetInt(REG_KEY_REMOTEPLAY_RP_ENABLE, &rp_enable);
    int r_ap = sceRegMgrGetInt(REG_KEY_REMOTEPLAY_AP_FLAG, &rp_ap);
    int r_bm = sceRegMgrGetInt(REG_KEY_REMOTEPLAY_USER_BIND_MODE, &rp_bind);
    int r_ig = sceRegMgrGetInt(REG_KEY_REMOTEPLAY_IGNORE_PROHIBIT, &rp_ignore);
    int r_4k = sceRegMgrGetInt(REG_KEY_REMOTEPLAY_4K_STREAMING, &rp_4k);

    fprintf(fp, "=== PS5 Remote Play Registry Inspect v3 (READ-ONLY) ===\n");
    fprintf(fp, "foreground_user_id = 0x%08x (ret=%d) | rp_allowed_syms_ret=%d | SYSTEM_language=%d (ret=%d)\n",
            (uint32_t)fg_uid, r_fg, r_syms, sys_lang, r_sl);
    fprintf(fp, "GLOBAL REMOTEPLAY_rp_enable         (1098973184) = %d (ret=%d)\n", rp_enable, r_en);
    fprintf(fp, "GLOBAL REMOTEPLAY_user_bind_mode    (1103167488) = %d (ret=%d)\n", rp_bind, r_bm);
    fprintf(fp, "GLOBAL REMOTEPLAY_ap_flag           (1099038720) = %d (ret=%d)\n", rp_ap, r_ap);
    fprintf(fp, "GLOBAL REMOTEPLAY_ignore_prohibition(1103233024) = %d (ret=%d)\n", rp_ignore, r_ig);
    fprintf(fp, "GLOBAL REMOTEPLAY_4k_streaming      (1103364096) = %d (ret=%d)\n", rp_4k, r_4k);
    fprintf(fp, "\n=== User Slots 1..16 ===\n");

    int count = 0;
    for (int slot = 1; slot <= 16; slot++) {
        int uid = 0;
        char uname[32];
        memset(uname, 0, sizeof(uname));
        int ru = sceRegMgrGetInt(slot_key(slot, REG_BASE_USER_ID), &uid);
        int rn = sceRegMgrGetStr(slot_key(slot, REG_BASE_USERNAME), uname, sizeof(uname));
        if ((ru != 0 || uid == 0) && (rn != 0 || uname[0] == '\0')) {
            continue;
        }
        count++;

        uint64_t aid = 0;
        char np_env[17], email[65], online_id[17], ext1100[65], ext1141[11], ext114c[65];
        char country[3], lang[6], locale[36];
        memset(np_env, 0, sizeof(np_env));
        memset(email, 0, sizeof(email));
        memset(online_id, 0, sizeof(online_id));
        memset(ext1100, 0, sizeof(ext1100));
        memset(ext1141, 0, sizeof(ext1141));
        memset(ext114c, 0, sizeof(ext114c));
        memset(country, 0, sizeof(country));
        memset(lang, 0, sizeof(lang));
        memset(locale, 0, sizeof(locale));

        int aflags = -1, urp = -1, sflag = -1, f1f4 = -1, f1fc = -1, f1 = -1, f3 = -1, f5c = -1;
        int ra = sceRegMgrGetBin(slot_key(slot, REG_BASE_ACCOUNT_ID), &aid, sizeof(aid));
        int rt = sceRegMgrGetStr(slot_key(slot, REG_BASE_NP_ENV), np_env, sizeof(np_env));
        int rf = sceRegMgrGetInt(slot_key(slot, REG_BASE_ACCOUNT_FLAGS), &aflags);
        int rurp = sceRegMgrGetInt(slot_key(slot, REG_BASE_USER_RP_ENABLE), &urp);
        int rsf = sceRegMgrGetInt(slot_key(slot, REG_BASE_SIGNIN_FLAG), &sflag);
        int r1f4 = sceRegMgrGetInt(slot_key(slot, REG_BASE_FIELD_1F4), &f1f4);
        int r1fc = sceRegMgrGetInt(slot_key(slot, REG_BASE_FIELD_1FC), &f1fc);
        sceRegMgrGetStr(slot_key(slot, REG_BASE_EMAIL), email, sizeof(email));
        sceRegMgrGetStr(slot_key(slot, REG_BASE_ONLINE_ID), online_id, sizeof(online_id));
        sceRegMgrGetStr(slot_key(slot, REG_BASE_COUNTRY), country, sizeof(country));
        sceRegMgrGetStr(slot_key(slot, REG_BASE_LANGUAGE), lang, sizeof(lang));
        sceRegMgrGetStr(slot_key(slot, REG_BASE_LOCALE), locale, sizeof(locale));
        sceRegMgrGetStr(slot_key(slot, REG_BASE_EXT_1100), ext1100, sizeof(ext1100));
        sceRegMgrGetStr(slot_key(slot, REG_BASE_EXT_1141), ext1141, sizeof(ext1141));
        sceRegMgrGetStr(slot_key(slot, REG_BASE_EXT_114C), ext114c, sizeof(ext114c));
        sceRegMgrGetInt(slot_key(slot, REG_BASE_FLAG_1), &f1);
        sceRegMgrGetInt(slot_key(slot, REG_BASE_FLAG_3), &f3);
        sceRegMgrGetInt(slot_key(slot, REG_BASE_FLAG_5C), &f5c);

        char b64[13];
        encode_account_id_b64(aid, b64);

        int live_rp = -1, r_lrp = -999;
        if (get_rp_fn && uid != 0) {
            r_lrp = read_rp_allowed_checked(get_rp_fn, uid, &live_rp);
        }

        fprintf(fp,
            "\n[Slot %d]%s\n"
            "  user_id        = 0x%08x (ret=%d)\n"
            "  username       = \"%s\" (ret=%d)\n"
            "  account_id     = 0x%016" PRIx64 " (dec=%" PRIu64 ", b64=%s, ret=%d)\n"
            "  np_env/type    = \"%s\" (ret=%d) | country=\"%s\" lang=\"%s\" locale=\"%s\"\n"
            "  account_flags  = 0x%x (%d, ret=%d)\n"
            "  user_rp_enable = %d (key=%d, ret=%d) | live_rp_allowed=%d (ret=%d)\n"
            "  signin_flag    = %d (ret=%d) | field_1f4=%d (ret=%d) | field_1fc=%d (ret=%d)\n"
            "  email          = \"%s\" | online_id=\"%s\"\n"
            "  ext_1100       = \"%s\" | ext_1141=\"%s\" | ext_114c=\"%s\"\n"
            "  flags_raw      = 0x48:%d 0x4C:%d 0x5C:%d\n",
            slot, (uid == fg_uid && fg_uid != 0) ? " [FOREGROUND]" : "",
            (uint32_t)uid, ru,
            uname, rn,
            aid, aid, b64, ra,
            np_env, rt, country, lang, locale,
            (uint32_t)aflags, aflags, rf,
            urp, slot_key(slot, REG_BASE_USER_RP_ENABLE), rurp, live_rp, r_lrp,
            sflag, rsf, f1f4, r1f4, f1fc, r1fc,
            email, online_id,
            ext1100, ext1141, ext114c,
            f1, f3, f5c);
    }

    fprintf(fp, "\n=== Paired Remote Play Entries (non-zero user_id) ===\n");
    for (int i = 1; i <= 32; i++) {
        int u = 0, ct = 0;
        int k_u = (int)(1090584832U + (uint32_t)(i - 1) * 65536U);
        int k_c = (int)(1090585600U + (uint32_t)(i - 1) * 65536U);
        if (sceRegMgrGetInt(k_u, &u) == 0 && u != 0) {
            sceRegMgrGetInt(k_c, &ct);
            fprintf(fp, "  RP1[%02d] user_id=0x%08x client_type=%d\n", i, (uint32_t)u, ct);
        }
    }
    for (int i = 1; i <= 16; i++) {
        int u = 0, ct = 0;
        int k_u = (int)(1115685120U + (uint32_t)(i - 1) * 65536U);
        int k_c = (int)(1115685888U + (uint32_t)(i - 1) * 65536U);
        if (sceRegMgrGetInt(k_u, &u) == 0 && u != 0) {
            sceRegMgrGetInt(k_c, &ct);
            fprintf(fp, "  RP2[%02d] user_id=0x%08x client_type=%d\n", i, (uint32_t)u, ct);
        }
    }

    fclose(fp);
    ps5_notify("rp_reg_inspect: found %d user(s) -> /data/rp_reg_inspect.txt", count);
    return 0;
}

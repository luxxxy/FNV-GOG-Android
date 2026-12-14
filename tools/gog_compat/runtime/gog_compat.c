/*
 * Dedicated offline GalaxyWrp.dll compatibility layer for the GOG release
 * of Fallout: New Vegas.
 *
 * GalaxyWrp exports a Steamworks-compatible API surface. This module
 * registers those imports under GalaxyWrp.dll itself. It does not forward
 * them into the generic Steam shim namespace or load any Windows Galaxy
 * service. Online services are deliberately unavailable; identity and
 * user-local storage calls have deterministic offline behavior.
 */
#include "rt.h"
#include "game.h"
#include <string.h>
#include <ctype.h>
#include <strings.h>
#include <sys/stat.h>
#include <dirent.h>

#define GOG_VTABLE_SLOTS 64
#define GOG_CLOUD_FILES 64

typedef struct {
    const char *name;
    uint32_t object;
    const ShimFn *methods;
    unsigned method_count;
} GOGInterface;

static uint32_t g_install_path;
static uint32_t g_cloud_names[GOG_CLOUD_FILES];
static uint32_t g_cloud_sizes[GOG_CLOUD_FILES];
static uint32_t g_empty_string_value;
static uint32_t g_english_string_value;
static uint32_t g_local_persona_name;
static pthread_mutex_t g_gog_state_lock = PTHREAD_MUTEX_INITIALIZER;


/* ---- GOG FalloutNV install-path registry compatibility ----
 * The GOG release queries HKLM\Software\Bethesda Softworks\FalloutNV
 * for the "Installed Path" value. The original GalaxyWrp obtains this
 * through GOG's Windows registry data. Return the same virtual game folder
 * used by GetCurrentDirectoryW without depending on Android's host registry.
 */
#define GOG_DUMMY_REGKEY 0x7F00000Du
#define GOG_ERROR_SUCCESS 0u
#define GOG_ERROR_FILE_NOT_FOUND 2u
#define GOG_ERROR_INVALID_PARAMETER 87u
#define GOG_ERROR_MORE_DATA 234u
#define GOG_REG_SZ 1u

static uint16_t gog_fold_wchar(uint16_t ch) {
    return (ch >= 'A' && ch <= 'Z') ? (uint16_t)(ch + ('a' - 'A')) : ch;
}

static int gog_wide_equals_ascii(uint32_t guest, const char *ascii) {
    if (!guest || !ascii) return 0;
    for (size_t i = 0; ascii[i]; ++i) {
        uint16_t ch = M16(guest + (uint32_t)(2 * i));
        if (!ch || gog_fold_wchar(ch) != gog_fold_wchar((uint8_t)ascii[i])) return 0;
    }
    return M16(guest + (uint32_t)(2 * strlen(ascii))) == 0;
}
static int gog_ansi_equals_ascii(uint32_t guest, const char *ascii) {
    if (!guest || !ascii) return 0;
    for (size_t i = 0; ascii[i]; ++i) {
        unsigned char ch = M8(guest + (uint32_t)i);
        if (!ch || tolower(ch) != tolower((unsigned char)ascii[i])) return 0;
    }
    return M8(guest + (uint32_t)strlen(ascii)) == 0;
}

static size_t gog_install_path_wide(uint16_t *out, size_t capacity) {
    const char *path = GAME_WIN_DIR;
    size_t n = 0;
    while (*path && n + 2 < capacity) out[n++] = (uint8_t)*path++;
    if (n && out[n - 1] != '/' && out[n - 1] != '\\' && n + 2 < capacity)
        out[n++] = '\\';
    out[n] = 0;
    return n + 1;
}

/* LONG WINAPI RegOpenKeyExW(HKEY, LPCWSTR, DWORD, REGSAM, PHKEY) */
static void gog_reg_open_key_ex_w(CPU *c) {
    uint32_t subkey = ARG(1), result = ARG(4);
    if (!gog_wide_equals_ascii(subkey, "Software\\Bethesda Softworks\\FalloutNV")) {
        if (result) M32(result) = 0;
        RET(GOG_ERROR_FILE_NOT_FOUND, 5);
    }
    if (!result) RET(GOG_ERROR_INVALID_PARAMETER, 5);
    M32(result) = GOG_DUMMY_REGKEY;
    RET(GOG_ERROR_SUCCESS, 5);
}

/* LONG WINAPI RegQueryValueExW(HKEY, LPCWSTR, LPDWORD, LPDWORD, LPBYTE, LPDWORD) */
static void gog_reg_query_value_ex_w(CPU *c) {
    uint32_t key = ARG(0), value_name = ARG(1);
    uint32_t type_out = ARG(3), data_out = ARG(4), size_out = ARG(5);
    if (key != GOG_DUMMY_REGKEY ||
        !gog_wide_equals_ascii(value_name, "Installed Path"))
        RET(GOG_ERROR_FILE_NOT_FOUND, 6);
    if (!size_out) RET(GOG_ERROR_INVALID_PARAMETER, 6);

    uint16_t path[256];
    size_t chars = gog_install_path_wide(path, sizeof(path) / sizeof(path[0]));
    uint32_t needed = (uint32_t)(chars * sizeof(uint16_t));
    uint32_t supplied = M32(size_out);

    if (type_out) M32(type_out) = GOG_REG_SZ;
    M32(size_out) = needed;
    if (!data_out) RET(GOG_ERROR_SUCCESS, 6);
    if (supplied < needed) RET(GOG_ERROR_MORE_DATA, 6);

    for (size_t i = 0; i < chars; ++i)
        M16(data_out + (uint32_t)(i * sizeof(uint16_t))) = path[i];
    RET(GOG_ERROR_SUCCESS, 6);
}

/* ANSI registry imports used by the GOG executable and DirectX helper DLLs. */
static void gog_reg_open_key_ex_a(CPU *c) {
    uint32_t subkey = ARG(1), result = ARG(4);
    if (!gog_ansi_equals_ascii(subkey, "Software\\Bethesda Softworks\\FalloutNV")) {
        if (result) M32(result) = 0;
        RET(GOG_ERROR_FILE_NOT_FOUND, 5);
    }
    if (!result) RET(GOG_ERROR_INVALID_PARAMETER, 5);
    M32(result) = GOG_DUMMY_REGKEY;
    RET(GOG_ERROR_SUCCESS, 5);
}
static void gog_reg_query_value_ex_a(CPU *c) {
    uint32_t key = ARG(0), value_name = ARG(1);
    uint32_t type_out = ARG(3), data_out = ARG(4), size_out = ARG(5);
    if (key != GOG_DUMMY_REGKEY ||
        !gog_ansi_equals_ascii(value_name, "Installed Path"))
        RET(GOG_ERROR_FILE_NOT_FOUND, 6);
    if (!size_out) RET(GOG_ERROR_INVALID_PARAMETER, 6);

    const char *path = GAME_WIN_DIR;
    size_t chars = strlen(path);
    char value[1024];
    if (chars + 2 > sizeof value) RET(GOG_ERROR_INVALID_PARAMETER, 6);
    memcpy(value, path, chars);
    if (chars && value[chars - 1] != '/' && value[chars - 1] != '\\')
        value[chars++] = '\\';
    value[chars++] = 0;
    uint32_t supplied = M32(size_out);
    uint32_t needed = (uint32_t)chars;
    if (type_out) M32(type_out) = GOG_REG_SZ;
    M32(size_out) = needed;
    if (!data_out) RET(GOG_ERROR_SUCCESS, 6);
    if (supplied < needed) RET(GOG_ERROR_MORE_DATA, 6);
    memcpy(MEM + data_out, value, needed);
    RET(GOG_ERROR_SUCCESS, 6);
}

static const ShimDef g_gog_registry_defs[] = {
    {"ADVAPI32.dll", "RegOpenKeyExA", gog_reg_open_key_ex_a},
    {"ADVAPI32.dll", "RegQueryValueExA", gog_reg_query_value_ex_a},
    {"ADVAPI32.dll", "RegOpenKeyExW", gog_reg_open_key_ex_w},
    {"ADVAPI32.dll", "RegQueryValueExW", gog_reg_query_value_ex_w},
    {NULL, NULL, NULL}
};

/* ---- Process-level Galaxy/Steamworks compatibility ---- */
static void gog_api_init(CPU *c) { LOG("GalaxyWrp: offline GOG mode"); RETC(1); }
static void gog_api_shutdown(CPU *c) { RETC(0); }
static void gog_api_restart(CPU *c) { RETC(0); }
static void gog_api_restart_if_needed(CPU *c) { RETC(0); }
static void gog_api_running(CPU *c) { RETC(1); }
static void gog_api_callbacks(CPU *c) { RETC(0); }
static void gog_api_register_callback(CPU *c) { RETC(0); }
static void gog_api_unregister_callback(CPU *c) { RETC(0); }
static void gog_api_register_call_result(CPU *c) { RETC(0); }
static void gog_api_unregister_call_result(CPU *c) { RETC(0); }
static void gog_api_minidump_comment(CPU *c) { RETC(0); }
static void gog_api_try_catch(CPU *c) { RETC(0); }
static void gog_api_write_minidump(CPU *c) { RETC(0); }
static void gog_api_pipe(CPU *c) { RETC(1); }
static void gog_api_user(CPU *c) { RETC(1); }
static void gog_api_install_path(CPU *c) {
    if (!g_install_path) g_install_path = gstrdup(GAME_WIN_DIR);
    RETC(g_install_path);
}

/* Every 64-bit Steamworks result is returned in EDX:EAX on x86.
   The method's thiscall arguments are still popped by the callee. */
static void gog_ret64(CPU *c, uint64_t value, unsigned pop_dwords) {
    c->r[0] = (uint32_t)value;
    c->r[2] = (uint32_t)(value >> 32);
    c->r[4] += 4u + 4u * pop_dwords;
}
#define GOG_RET64(value, count) do { gog_ret64(c, (uint64_t)(value), (count)); return; } while (0)

static uint32_t gog_empty_string(void) {
    pthread_mutex_lock(&g_gog_state_lock);
    if (!g_empty_string_value) g_empty_string_value = gstrdup("");
    uint32_t value = g_empty_string_value;
    pthread_mutex_unlock(&g_gog_state_lock);
    return value;
}
static uint32_t gog_english_string(void) {
    pthread_mutex_lock(&g_gog_state_lock);
    if (!g_english_string_value) g_english_string_value = gstrdup("english");
    uint32_t value = g_english_string_value;
    pthread_mutex_unlock(&g_gog_state_lock);
    return value;
}

/* ---- ISteamUser: SteamUser016 compatible base layout ---- */
static void gog_user_handle(CPU *c) { RET(1, 0); }
static void gog_user_logged_on(CPU *c) { RET(1, 0); }
static void gog_user_steam_id(CPU *c) {
    /* Stable offline identity, CSteamID 76561197960265729. */
    GOG_RET64(0x0110000100000001ull, 0);
}
static void gog_user_initiate_connection(CPU *c) { RET(0, 7); }
static void gog_user_terminate_connection(CPU *c) { RET(0, 2); }
static void gog_user_track_usage(CPU *c) { RET(0, 4); }
static void gog_user_data_folder(CPU *c) {
    uint32_t output = ARG(0), capacity = ARG(1);
    const char *path = GAME_WIN_DIR;
    size_t n = strlen(path) + 1;
    if (output && capacity) {
        size_t copy = n < capacity ? n : capacity;
        memcpy(MEM + output, path, copy);
        MEM[output + (uint32_t)copy - 1] = 0;
    }
    RET(output && capacity && n <= capacity, 2);
}
static void gog_user_voice_start(CPU *c) { RET(0, 0); }
static void gog_user_voice_stop(CPU *c) { RET(0, 0); }
static void gog_user_voice_available(CPU *c) {
    if (ARG(0)) M32(ARG(0)) = 0;
    if (ARG(1)) M32(ARG(1)) = 0;
    RET(0, 3);
}
static void gog_user_voice_get(CPU *c) {
    if (ARG(3)) M32(ARG(3)) = 0;
    if (ARG(7)) M32(ARG(7)) = 0;
    RET(0, 9);
}
static void gog_user_voice_decompress(CPU *c) {
    if (ARG(4)) M32(ARG(4)) = 0;
    RET(0, 6);
}
static void gog_user_voice_rate(CPU *c) { RET(0, 0); }
static void gog_user_auth_ticket(CPU *c) {
    if (ARG(2)) M32(ARG(2)) = 0;
    RET(0, 3);
}
static void gog_user_begin_auth(CPU *c) { RET(0, 4); }
static void gog_user_end_auth(CPU *c) { RET(0, 2); }
static void gog_user_cancel_auth(CPU *c) { RET(0, 1); }
static void gog_user_license(CPU *c) { RET(0, 3); }
static void gog_user_behind_nat(CPU *c) { RET(0, 0); }
static void gog_user_advertise_game(CPU *c) { RET(0, 4); }
static void gog_user_request_ticket(CPU *c) { GOG_RET64(0, 2); }
static void gog_user_get_ticket(CPU *c) {
    if (ARG(2)) M32(ARG(2)) = 0;
    RET(0, 3);
}
static const ShimFn k_user_methods[] = {
    gog_user_handle, gog_user_logged_on, gog_user_steam_id,
    gog_user_initiate_connection, gog_user_terminate_connection,
    gog_user_track_usage, gog_user_data_folder, gog_user_voice_start,
    gog_user_voice_stop, gog_user_voice_available, gog_user_voice_get,
    gog_user_voice_decompress, gog_user_voice_rate, gog_user_auth_ticket,
    gog_user_begin_auth, gog_user_end_auth, gog_user_cancel_auth,
    gog_user_license, gog_user_behind_nat, gog_user_advertise_game,
    gog_user_request_ticket, gog_user_get_ticket
};

/* ---- ISteamApps: SteamApps004 ---- */
static const struct { uint32_t id; const char *name; } g_gog_dlcs[] = {
    {22470, "Dead Money"}, {22471, "Honest Hearts"},
    {22472, "Old World Blues"}, {22473, "Lonesome Road"},
    {22474, "Courier's Stash"}, {22475, "Gun Runners' Arsenal"}
};
static int gog_known_app(uint32_t app) {
    if (app == 22380) return 1;
    for (unsigned i = 0; i < sizeof(g_gog_dlcs) / sizeof(g_gog_dlcs[0]); ++i)
        if (g_gog_dlcs[i].id == app) return 1;
    return 0;
}
static void gog_apps_true(CPU *c) { RET(1, 0); }
static void gog_apps_false(CPU *c) { RET(0, 0); }
static void gog_apps_language(CPU *c) { RET(gog_english_string(), 0); }
static void gog_apps_subscribed_app(CPU *c) { RET(gog_known_app(ARG(0)), 1); }
static void gog_apps_dlc_installed(CPU *c) { RET(ARG(0) == 22380 ? 0 : gog_known_app(ARG(0)), 1); }
static void gog_apps_earliest_purchase(CPU *c) { RET(0, 1); }
static void gog_apps_free_weekend(CPU *c) { RET(0, 0); }
static void gog_apps_dlc_count(CPU *c) {
    RET((uint32_t)(sizeof(g_gog_dlcs) / sizeof(g_gog_dlcs[0])), 0);
}
static void gog_apps_dlc_data(CPU *c) {
    uint32_t index = ARG(0), name = ARG(3), capacity = ARG(4);
    if (index >= sizeof(g_gog_dlcs) / sizeof(g_gog_dlcs[0])) RET(0, 5);
    if (ARG(1)) M32(ARG(1)) = g_gog_dlcs[index].id;
    if (ARG(2)) M8(ARG(2)) = 1;
    if (name && capacity) {
        const char *src = g_gog_dlcs[index].name;
        size_t n = strlen(src) + 1;
        size_t copy = n < capacity ? n : capacity;
        memcpy(MEM + name, src, copy);
        MEM[name + (uint32_t)copy - 1] = 0;
    }
    RET(1, 5);
}
static void gog_apps_install_dlc(CPU *c) { RET(0, 1); }
static void gog_apps_uninstall_dlc(CPU *c) { RET(0, 1); }
static const ShimFn k_apps_methods[] = {
    gog_apps_true, gog_apps_false, gog_apps_false, gog_apps_false,
    gog_apps_language, gog_apps_language, gog_apps_subscribed_app,
    gog_apps_dlc_installed, gog_apps_earliest_purchase,
    gog_apps_free_weekend, gog_apps_dlc_count, gog_apps_dlc_data,
    gog_apps_install_dlc, gog_apps_uninstall_dlc
};

/* ---- ISteamUtils: append-only SteamUtils interface ---- */
static void gog_utils_zero(CPU *c) { RETC(0); }
static void gog_utils_universe(CPU *c) { RETC(1); }
static void gog_utils_app_id(CPU *c) { RETC(22380); }
static void gog_utils_ip_country(CPU *c) { RETC(gog_empty_string()); }
static void gog_utils_image_size(CPU *c) {
    if (ARG(1)) M32(ARG(1)) = 0;
    if (ARG(2)) M32(ARG(2)) = 0;
    RET(0, 3);
}
static void gog_utils_image_rgba(CPU *c) { RET(0, 3); }
static void gog_utils_cser_ip_port(CPU *c) {
    if (ARG(0)) M32(ARG(0)) = 0;
    if (ARG(1)) M16(ARG(1)) = 0;
    RET(0, 2);
}
static void gog_utils_battery(CPU *c) { RETC(255); }
static void gog_utils_overlay_position(CPU *c) { RET(0, 1); }
static void gog_utils_call_completed(CPU *c) {
    if (ARG(2)) M8(ARG(2)) = 0;
    RET(0, 3);
}
static void gog_utils_call_failure(CPU *c) { RET(0, 2); }
static void gog_utils_call_result(CPU *c) {
    /* hCall (64-bit), callback pointer, callback size, callback ID, failure flag. */
    if (ARG(4)) M8(ARG(4)) = 0;
    RET(0, 5);
}
static void gog_utils_warning_hook(CPU *c) { RET(0, 1); }
static void gog_utils_overlay_enabled(CPU *c) { RETC(0); }
static void gog_utils_overlay_present(CPU *c) { RETC(0); }
static void gog_utils_check_signature(CPU *c) { GOG_RET64(0, 1); }
static void gog_utils_show_gamepad_text(CPU *c) { RET(0, 5); }
static void gog_utils_entered_text_length(CPU *c) { RETC(0); }
static void gog_utils_entered_text(CPU *c) {
    if (ARG(0) && ARG(1)) M8(ARG(0)) = 0;
    RET(0, 2);
}
static void gog_utils_steam_language(CPU *c) { gog_apps_language(c); }
static const ShimFn k_utils_methods[] = {
    gog_utils_zero, gog_utils_zero, gog_utils_universe, gog_utils_zero,
    gog_utils_ip_country, gog_utils_image_size, gog_utils_image_rgba,
    gog_utils_cser_ip_port, gog_utils_battery, gog_utils_app_id,
    gog_utils_overlay_position, gog_utils_call_completed,
    gog_utils_call_failure, gog_utils_call_result, gog_utils_zero,
    gog_utils_zero, gog_utils_warning_hook, gog_utils_overlay_enabled,
    gog_utils_overlay_present, gog_utils_check_signature,
    gog_utils_show_gamepad_text, gog_utils_entered_text_length,
    gog_utils_entered_text, gog_utils_steam_language
};

/* ---- ISteamUserStats: SteamUserStats interface, offline/local result model ---- */
static void gog_stats_true(CPU *c) { RET(1, 0); }
static void gog_stats_true2(CPU *c) { RET(1, 2); }
static void gog_stats_true4(CPU *c) { RET(1, 4); }
static void gog_stats_clear_achievement(CPU *c) { RET(1, 1); }
static void gog_stats_false2(CPU *c) { RET(0, 2); }
static void gog_stats_set_achievement(CPU *c) {
    LOG("GalaxyWrp: local achievement %s", GSTR(ARG(0)));
    RET(1, 1);
}
static void gog_stats_get_achievement(CPU *c) {
    if (ARG(1)) M8(ARG(1)) = 0;
    RET(1, 2);
}
static void gog_stats_get_unlock_time(CPU *c) {
    if (ARG(1)) M8(ARG(1)) = 0;
    if (ARG(2)) M32(ARG(2)) = 0;
    RET(1, 3);
}
static void gog_stats_get_icon(CPU *c) { RET(0, 1); }
static void gog_stats_get_display_attribute(CPU *c) { RET(gog_empty_string(), 2); }
static void gog_stats_indicate_progress(CPU *c) { RET(1, 3); }
static void gog_stats_request_user(CPU *c) { GOG_RET64(0, 2); }
static void gog_stats_user_stat_i32(CPU *c) {
    if (ARG(3)) M32(ARG(3)) = 0;
    RET(0, 4);
}
static void gog_stats_user_stat_float(CPU *c) {
    if (ARG(3)) M32(ARG(3)) = 0;
    RET(0, 4);
}
static void gog_stats_user_achievement(CPU *c) {
    if (ARG(3)) M8(ARG(3)) = 0;
    RET(1, 4);
}
static void gog_stats_user_achievement_time(CPU *c) {
    if (ARG(3)) M8(ARG(3)) = 0;
    if (ARG(4)) M32(ARG(4)) = 0;
    RET(1, 5);
}
static void gog_stats_reset(CPU *c) { RET(1, 1); }
static void gog_stats_find_or_create_leaderboard(CPU *c) { GOG_RET64(0, 3); }
static void gog_stats_find_leaderboard(CPU *c) { GOG_RET64(0, 1); }
static void gog_stats_leaderboard_name(CPU *c) { RET(gog_empty_string(), 2); }
static void gog_stats_leaderboard_count(CPU *c) { RET(0, 2); }
static void gog_stats_leaderboard_sort(CPU *c) { RET(0, 2); }
static void gog_stats_leaderboard_display(CPU *c) { RET(0, 2); }
static void gog_stats_download_entries(CPU *c) { GOG_RET64(0, 5); }
static void gog_stats_download_users(CPU *c) { GOG_RET64(0, 4); }
static void gog_stats_downloaded_entry(CPU *c) { RET(0, 6); }
static void gog_stats_upload_score(CPU *c) { GOG_RET64(0, 6); }
static void gog_stats_attach_ugc(CPU *c) { GOG_RET64(0, 4); }
static void gog_stats_current_players(CPU *c) { GOG_RET64(0, 0); }
static void gog_stats_global_percentages(CPU *c) { GOG_RET64(0, 0); }
static void gog_stats_most_achieved(CPU *c) { RET(0xFFFFFFFFu, 4); }
static void gog_stats_next_most_achieved(CPU *c) { RET(0xFFFFFFFFu, 5); }
static void gog_stats_achievement_percent(CPU *c) {
    if (ARG(1)) M32(ARG(1)) = 0;
    RET(0, 2);
}
static void gog_stats_request_global(CPU *c) { GOG_RET64(0, 1); }
static void gog_stats_global_i64(CPU *c) {
    if (ARG(1)) { M32(ARG(1)) = 0; M32(ARG(1) + 4) = 0; }
    RET(0, 2);
}
static void gog_stats_global_double(CPU *c) {
    if (ARG(1)) { M32(ARG(1)) = 0; M32(ARG(1) + 4) = 0; }
    RET(0, 2);
}
static void gog_stats_global_history(CPU *c) { RET(0, 3); }
static const ShimFn k_stats_methods[] = {
    gog_stats_true, gog_stats_false2, gog_stats_false2,
    gog_stats_true2, gog_stats_true2, gog_stats_true4,
    gog_stats_get_achievement, gog_stats_set_achievement,
    gog_stats_clear_achievement, gog_stats_get_unlock_time,
    gog_stats_true, gog_stats_get_icon, gog_stats_get_display_attribute,
    gog_stats_indicate_progress, gog_stats_request_user,
    gog_stats_user_stat_i32, gog_stats_user_stat_float,
    gog_stats_user_achievement, gog_stats_user_achievement_time,
    gog_stats_reset, gog_stats_find_or_create_leaderboard,
    gog_stats_find_leaderboard, gog_stats_leaderboard_name,
    gog_stats_leaderboard_count, gog_stats_leaderboard_sort,
    gog_stats_leaderboard_display, gog_stats_download_entries,
    gog_stats_download_users, gog_stats_downloaded_entry,
    gog_stats_upload_score, gog_stats_attach_ugc,
    gog_stats_current_players, gog_stats_global_percentages,
    gog_stats_most_achieved, gog_stats_next_most_achieved,
    gog_stats_achievement_percent, gog_stats_request_global,
    gog_stats_global_i64, gog_stats_global_double,
    gog_stats_global_history, gog_stats_global_history
};

/* ---- ISteamRemoteStorage: SteamRemoteStorage004, local-only file storage ---- */
static void gog_cloud_path(const char *name, char *out, size_t capacity) {
    char dir[700];
    snprintf(dir, sizeof dir, "%s/gog-cloud", g_save_dir);
    mkdir(dir, 0755);
    size_t n = (size_t)snprintf(out, capacity, "%s/", dir);
    for (const char *p = name ? name : ""; *p && n + 1 < capacity; ++p) {
        char ch = *p;
        out[n++] = (ch == '/' || ch == '\\' || ch == ':') ? '_' : ch;
    }
    out[n] = 0;
}
static void gog_rs_write(CPU *c) {
    char path[1000];
    gog_cloud_path(GSTR(ARG(0)), path, sizeof path);
    FILE *f = fopen(path, "wb");
    int ok = f && fwrite(MEM + ARG(1), 1, ARG(2), f) == ARG(2);
    if (f) fclose(f);
    RET(ok, 3);
}
static void gog_rs_read(CPU *c) {
    char path[1000];
    gog_cloud_path(GSTR(ARG(0)), path, sizeof path);
    FILE *f = fopen(path, "rb");
    size_t count = f ? fread(MEM + ARG(1), 1, ARG(2), f) : 0;
    if (f) fclose(f);
    RET((uint32_t)count, 3);
}
static void gog_rs_forget(CPU *c) { RET(1, 1); }
static void gog_rs_delete(CPU *c) {
    char path[1000];
    gog_cloud_path(GSTR(ARG(0)), path, sizeof path);
    RET(remove(path) == 0, 1);
}
static void gog_rs_share(CPU *c) { GOG_RET64(0, 1); }
static void gog_rs_set_sync_platforms(CPU *c) { RET(1, 2); }
static void gog_rs_exists(CPU *c) {
    char path[1000];
    struct stat st;
    gog_cloud_path(GSTR(ARG(0)), path, sizeof path);
    RET(stat(path, &st) == 0, 1);
}
static void gog_rs_persisted(CPU *c) { gog_rs_exists(c); }
static void gog_rs_size(CPU *c) {
    char path[1000];
    struct stat st;
    gog_cloud_path(GSTR(ARG(0)), path, sizeof path);
    RET(stat(path, &st) == 0 ? (uint32_t)st.st_size : 0, 1);
}
static void gog_rs_timestamp(CPU *c) {
    char path[1000];
    struct stat st;
    gog_cloud_path(GSTR(ARG(0)), path, sizeof path);
    uint64_t value = stat(path, &st) == 0 ? (uint64_t)st.st_mtime : 0;
    GOG_RET64(value, 1);
}
static void gog_rs_get_sync_platforms(CPU *c) { RET(0xFFFFFFFFu, 1); }
static void gog_rs_count(CPU *c) {
    char dir[700];
    snprintf(dir, sizeof dir, "%s/gog-cloud", g_save_dir);
    int count = 0;
    DIR *d = opendir(dir);
    struct dirent *entry;
    while (d && count < GOG_CLOUD_FILES && (entry = readdir(d))) {
        if (entry->d_name[0] == '.') continue;
        char path[1000];
        struct stat st;
        snprintf(path, sizeof path, "%s/%s", dir, entry->d_name);
        if (stat(path, &st) || !S_ISREG(st.st_mode)) continue;
        if (!g_cloud_names[count]) g_cloud_names[count] = gmalloc(260);
        snprintf(GSTR(g_cloud_names[count]), 260, "%s", entry->d_name);
        g_cloud_sizes[count] = (uint32_t)st.st_size;
        count++;
    }
    if (d) closedir(d);
    for (int i = count; i < GOG_CLOUD_FILES; ++i) {
        g_cloud_names[i] = 0;
        g_cloud_sizes[i] = 0;
    }
    RET(count, 0);
}
static void gog_rs_name_and_size(CPU *c) {
    uint32_t index = ARG(0);
    if (index >= GOG_CLOUD_FILES || !g_cloud_names[index]) RET(0, 2);
    if (ARG(1)) M32(ARG(1)) = g_cloud_sizes[index];
    RET(g_cloud_names[index], 2);
}
static void gog_rs_quota(CPU *c) {
    if (ARG(0)) M32(ARG(0)) = 100u << 20;
    if (ARG(1)) M32(ARG(1)) = 100u << 20;
    RET(1, 2);
}
static void gog_rs_cloud_enabled(CPU *c) { RET(1, 0); }
static void gog_rs_set_cloud_disabled(CPU *c) { RET(0, 1); }
static void gog_rs_ugc_download(CPU *c) { GOG_RET64(0, 2); }
static void gog_rs_ugc_details(CPU *c) {
    if (ARG(2)) M32(ARG(2)) = 0;
    if (ARG(3)) M32(ARG(3)) = 0;
    if (ARG(4)) M32(ARG(4)) = 0;
    if (ARG(5)) { M32(ARG(5)) = 0; M32(ARG(5) + 4) = 0; }
    RET(0, 6);
}
static void gog_rs_ugc_read(CPU *c) { RET(0, 4); }
static void gog_rs_cached_count(CPU *c) { RET(0, 0); }
static void gog_rs_cached_handle(CPU *c) { GOG_RET64(0, 1); }
static const ShimFn k_storage_methods[] = {
    gog_rs_write, gog_rs_read, gog_rs_forget, gog_rs_delete,
    gog_rs_share, gog_rs_set_sync_platforms, gog_rs_exists,
    gog_rs_persisted, gog_rs_size, gog_rs_timestamp,
    gog_rs_get_sync_platforms, gog_rs_count, gog_rs_name_and_size,
    gog_rs_quota, gog_rs_cloud_enabled, gog_rs_cloud_enabled,
    gog_rs_set_cloud_disabled, gog_rs_ugc_download, gog_rs_ugc_details,
    gog_rs_ugc_read, gog_rs_cached_count, gog_rs_cached_handle
};

/* ---- ISteamFriends: SteamFriends009 vtable, deterministic offline identity ---- */
static void gog_friends_name(CPU *c) {
    pthread_mutex_lock(&g_gog_state_lock);
    if (!g_local_persona_name) g_local_persona_name = gstrdup("Player");
    uint32_t value = g_local_persona_name;
    pthread_mutex_unlock(&g_gog_state_lock);
    RET(value, 0);
}
static void gog_friends_set_name(CPU *c) {
    const char *name = GSTR(ARG(0));
    pthread_mutex_lock(&g_gog_state_lock);
    g_local_persona_name = gstrdup(name ? name : "Player");
    pthread_mutex_unlock(&g_gog_state_lock);
    RET(0, 1);
}
static void gog_friends_state(CPU *c) { RET(0, 0); }
static void gog_friends_count(CPU *c) { RET(0, 1); }
static void gog_friends_count_zero(CPU *c) { RET(0, 0); }
static void gog_friends_id_by_index(CPU *c) { GOG_RET64(0, 2); }
static void gog_friends_zero2(CPU *c) { RET(0, 2); }
static void gog_friends_zero3(CPU *c) { RET(0, 3); }
static void gog_friends_zero4(CPU *c) { RET(0, 4); }
static void gog_friends_empty2(CPU *c) { RET(gog_empty_string(), 2); }
static void gog_friends_empty3(CPU *c) { RET(gog_empty_string(), 3); }
static void gog_friends_clan_owner(CPU *c) { GOG_RET64(0, 2); }
static void gog_friends_clan_index(CPU *c) { GOG_RET64(0, 1); }
static void gog_friends_steamid_zero3(CPU *c) { GOG_RET64(0, 3); }
static void gog_friends_overlay_dialog(CPU *c) { RET(0, 1); }
static void gog_friends_overlay_to_user(CPU *c) { RET(0, 3); }
static void gog_friends_overlay_to_web(CPU *c) { RET(0, 1); }
static void gog_friends_overlay_to_store(CPU *c) { RET(0, 1); }
static void gog_friends_restrictions(CPU *c) { RET(0, 0); }
static void gog_friends_rich_presence_set(CPU *c) { RET(0, 2); }
static void gog_friends_rich_presence_clear(CPU *c) { RET(0, 0); }
static const ShimFn k_friends_methods[] = {
    gog_friends_name,                    /*  0 GetPersonaName */
    gog_friends_set_name,                /*  1 SetPersonaName */
    gog_friends_state,                   /*  2 GetPersonaState */
    gog_friends_count,                   /*  3 GetFriendCount */
    gog_friends_id_by_index,             /*  4 GetFriendByIndex */
    gog_friends_zero2,                   /*  5 GetFriendRelationship */
    gog_friends_zero2,                   /*  6 GetFriendPersonaState */
    gog_friends_empty2,                  /*  7 GetFriendPersonaName */
    gog_friends_zero3,                   /*  8 GetFriendGamePlayed */
    gog_friends_empty3,                  /*  9 GetFriendPersonaNameHistory */
    gog_friends_zero3,                   /* 10 HasFriend */
    gog_friends_count_zero,              /* 11 GetClanCount */
    gog_friends_clan_index,              /* 12 GetClanByIndex */
    gog_friends_empty2,                  /* 13 GetClanName */
    gog_friends_empty2,                  /* 14 GetClanTag */
    gog_friends_zero2,                   /* 15 GetFriendCountFromSource */
    gog_friends_steamid_zero3,           /* 16 GetFriendFromSourceByIndex */
    gog_friends_zero4,                   /* 17 IsUserInSource */
    gog_friends_zero3,                   /* 18 SetInGameVoiceSpeaking */
    gog_friends_overlay_dialog,          /* 19 ActivateGameOverlay */
    gog_friends_overlay_to_user,         /* 20 ActivateGameOverlayToUser */
    gog_friends_overlay_to_web,          /* 21 ActivateGameOverlayToWebPage */
    gog_friends_overlay_to_store,        /* 22 ActivateGameOverlayToStore */
    gog_friends_zero2,                   /* 23 SetPlayedWith */
    gog_friends_zero2,                   /* 24 ActivateGameOverlayInviteDialog */
    gog_friends_zero2,                   /* 25 GetSmallFriendAvatar */
    gog_friends_zero2,                   /* 26 GetMediumFriendAvatar */
    gog_friends_zero2,                   /* 27 GetLargeFriendAvatar */
    gog_friends_zero3,                   /* 28 RequestUserInformation */
    gog_friends_clan_owner,              /* 29 RequestClanOfficerList */
    gog_friends_clan_owner,              /* 30 GetClanOwner */
    gog_friends_zero2,                   /* 31 GetClanOfficerCount */
    gog_friends_steamid_zero3,           /* 32 GetClanOfficerByIndex */
    gog_friends_restrictions,            /* 33 GetUserRestrictions */
    gog_friends_rich_presence_set,       /* 34 SetRichPresence */
    gog_friends_rich_presence_clear,     /* 35 ClearRichPresence */
    gog_friends_empty3,                  /* 36 GetFriendRichPresence */
    gog_friends_zero2,                   /* 37 GetFriendRichPresenceKeyCount */
    gog_friends_empty3,                  /* 38 GetFriendRichPresenceKeyByIndex */
    gog_friends_zero3,                   /* 39 InviteUserToGame */
    gog_friends_count_zero,              /* 40 GetCoplayFriendCount */
    gog_friends_clan_index,              /* 41 GetCoplayFriend */
    gog_friends_zero2,                   /* 42 GetFriendCoplayTime */
    gog_friends_zero2                    /* 43 GetFriendCoplayGame */
};

#undef GOG_RET64

/* ISteamClient016 vtable. Getters return the same local-only interface
 * objects exposed by the direct GalaxyWrp exports above. */
static uint32_t gog_interface(unsigned index);
static void gog_client_create_pipe(CPU *c) { RET(1, 0); }
static void gog_client_release_pipe(CPU *c) { RET(1, 1); }
static void gog_client_connect_global(CPU *c) { RET(1, 1); }
static void gog_client_create_local(CPU *c) {
    if (ARG(0)) M32(ARG(0)) = 1;
    RET(1, 2);
}
static void gog_client_release_user(CPU *c) { RET(0, 2); }
static void gog_client_get_user(CPU *c) { RET(gog_interface(0), 3); }
static void gog_client_get_game_server(CPU *c) { RET(gog_interface(9), 3); }
static void gog_client_set_binding(CPU *c) { RET(0, 2); }
static void gog_client_get_friends(CPU *c) { RET(gog_interface(5), 3); }
static void gog_client_get_utils(CPU *c) { RET(gog_interface(2), 2); }
static void gog_client_get_matchmaking(CPU *c) { RET(gog_interface(12), 3); }
static void gog_client_get_matchmaking_servers(CPU *c) { RET(gog_interface(13), 3); }
static void gog_client_get_generic(CPU *c) {
    const char *version = ARG(2) ? GSTR(ARG(2)) : "";
    uint32_t result = 0;
    if (!strncmp(version, "SteamGameServerStats", 20)) result = 0;
    else if (!strncmp(version, "SteamUserStats", 14)) result = gog_interface(3);
    else if (!strncmp(version, "SteamMatchmakingServers", 23)) result = gog_interface(13);
    else if (!strncmp(version, "SteamContentServerUtils", 23)) result = gog_interface(8);
    else if (!strncmp(version, "SteamUser", 9)) result = gog_interface(0);
    else if (!strncmp(version, "SteamGameServer", 15)) result = gog_interface(9);
    else if (!strncmp(version, "SteamFriends", 12)) result = gog_interface(5);
    else if (!strncmp(version, "SteamUtils", 10)) result = gog_interface(2);
    else if (!strncmp(version, "SteamApps", 9)) result = gog_interface(1);
    else if (!strncmp(version, "SteamNetworking", 15)) result = gog_interface(14);
    else if (!strncmp(version, "SteamRemoteStorage", 18)) result = gog_interface(4);
    else if (!strncmp(version, "SteamMatchmaking", 16)) result = gog_interface(12);
    else if (!strncmp(version, "SteamContentServer", 18)) result = gog_interface(7);
    RET(result, 3);
}
static void gog_client_get_user_stats(CPU *c) { RET(gog_interface(3), 3); }
static void gog_client_get_gameserver_stats(CPU *c) { RET(0, 3); }
static void gog_client_get_apps(CPU *c) { RET(gog_interface(1), 3); }
static void gog_client_get_networking(CPU *c) { RET(gog_interface(14), 3); }
static void gog_client_get_storage(CPU *c) { RET(gog_interface(4), 3); }
static void gog_client_get_screenshots(CPU *c) { RET(0, 3); }
static void gog_client_run_frame(CPU *c) { RET(0, 0); }
static void gog_client_ipc_count(CPU *c) { RET(0, 0); }
static void gog_client_warning_hook(CPU *c) { RET(0, 1); }
static void gog_client_shutdown_if_closed(CPU *c) { RET(1, 0); }
static void gog_client_get_http(CPU *c) { RET(0, 3); }
static void gog_client_get_unified(CPU *c) { RET(0, 3); }
static void gog_client_get_controller(CPU *c) { RET(0, 3); }
static void gog_client_get_ugc(CPU *c) { RET(0, 3); }
static void gog_client_get_applist(CPU *c) { RET(0, 3); }
static void gog_client_get_music(CPU *c) { RET(0, 3); }
static void gog_client_get_music_remote(CPU *c) { RET(0, 3); }
static void gog_client_get_html(CPU *c) { RET(0, 3); }
static void gog_client_post_result_hook(CPU *c) { RET(0, 1); }
static void gog_client_remove_result_hook(CPU *c) { RET(0, 1); }
static void gog_client_check_callback_hook(CPU *c) { RET(0, 1); }
static const ShimFn k_client_methods[] = {
    gog_client_create_pipe, gog_client_release_pipe, gog_client_connect_global,
    gog_client_create_local, gog_client_release_user, gog_client_get_user,
    gog_client_get_game_server, gog_client_set_binding, gog_client_get_friends,
    gog_client_get_utils, gog_client_get_matchmaking,
    gog_client_get_matchmaking_servers, gog_client_get_generic,
    gog_client_get_user_stats, gog_client_get_gameserver_stats,
    gog_client_get_apps, gog_client_get_networking, gog_client_get_storage,
    gog_client_get_screenshots, gog_client_run_frame, gog_client_ipc_count,
    gog_client_warning_hook, gog_client_shutdown_if_closed, gog_client_get_http,
    gog_client_get_unified, gog_client_get_controller, gog_client_get_ugc,
    gog_client_get_applist, gog_client_get_music, gog_client_get_music_remote,
    gog_client_get_html, gog_client_post_result_hook,
    gog_client_remove_result_hook, gog_client_check_callback_hook
};

static GOGInterface g_interfaces[] = {
    {"ISteamUser", 0, k_user_methods, sizeof(k_user_methods) / sizeof(k_user_methods[0])},
    {"ISteamApps", 0, k_apps_methods, sizeof(k_apps_methods) / sizeof(k_apps_methods[0])},
    {"ISteamUtils", 0, k_utils_methods, sizeof(k_utils_methods) / sizeof(k_utils_methods[0])},
    {"ISteamUserStats", 0, k_stats_methods, sizeof(k_stats_methods) / sizeof(k_stats_methods[0])},
    {"ISteamRemoteStorage", 0, k_storage_methods, sizeof(k_storage_methods) / sizeof(k_storage_methods[0])},
    {"ISteamFriends", 0, k_friends_methods, sizeof(k_friends_methods) / sizeof(k_friends_methods[0])},
    {"ISteamClient", 0, k_client_methods, sizeof(k_client_methods) / sizeof(k_client_methods[0])},
    {"ISteamContentServer", 0, NULL, 0},
    {"ISteamContentServerUtils", 0, NULL, 0},
    {"ISteamGameServer", 0, NULL, 0},
    {"ISteamGameServerUtils", 0, NULL, 0},
    {"ISteamMasterServerUpdater", 0, NULL, 0},
    {"ISteamMatchmaking", 0, NULL, 0},
    {"ISteamMatchmakingServers", 0, NULL, 0},
    {"ISteamNetworking", 0, NULL, 0}
};

static uint32_t gog_interface(unsigned index) {
    if (index >= sizeof(g_interfaces) / sizeof(g_interfaces[0])) return 0;
    pthread_mutex_lock(&g_gog_state_lock);
    GOGInterface *iface = &g_interfaces[index];
    if (iface->object) {
        uint32_t object = iface->object;
        pthread_mutex_unlock(&g_gog_state_lock);
        return object;
    }
    uint32_t vtable = gmalloc(GOG_VTABLE_SLOTS * 4);
    for (unsigned i = 0; i < GOG_VTABLE_SLOTS; ++i) {
        char *label = malloc(80);
        if (!label) rt_fatal("GalaxyWrp: cannot allocate interface label");
        snprintf(label, 80, "%s#%u", iface->name, i);
        ShimFn fn = i < iface->method_count ? iface->methods[i] : NULL;
        M32(vtable + i * 4) = rt_thunk(fn, label);
    }
    iface->object = gmalloc(4);
    M32(iface->object) = vtable;
    uint32_t object = iface->object;
    pthread_mutex_unlock(&g_gog_state_lock);
    return object;
}

/* ---- Steamworks-compatible interface factories ---- */
static void gog_get_user(CPU *c) { RETC(gog_interface(0)); }
static void gog_get_apps(CPU *c) { RETC(gog_interface(1)); }
static void gog_get_utils(CPU *c) { RETC(gog_interface(2)); }
static void gog_get_stats(CPU *c) { RETC(gog_interface(3)); }
static void gog_get_storage(CPU *c) { RETC(gog_interface(4)); }
static void gog_get_friends(CPU *c) { RETC(gog_interface(5)); }
static void gog_get_client(CPU *c) { RETC(gog_interface(6)); }
static void gog_get_content_server(CPU *c) { RETC(gog_interface(7)); }
static void gog_get_content_server_utils(CPU *c) { RETC(gog_interface(8)); }
static void gog_get_game_server(CPU *c) { RETC(gog_interface(9)); }
static void gog_get_game_server_utils(CPU *c) { RETC(gog_interface(10)); }
static void gog_get_master_updater(CPU *c) { RETC(gog_interface(11)); }
static void gog_get_matchmaking(CPU *c) { RETC(gog_interface(12)); }
static void gog_get_matchmaking_servers(CPU *c) { RETC(gog_interface(13)); }
static void gog_get_networking(CPU *c) { RETC(gog_interface(14)); }

/* ---- Server / legacy compatibility exports ---- */
static void gog_server_true(CPU *c) { RETC(1); }
static void gog_server_false(CPU *c) { RETC(0); }
static void gog_server_steam_id(CPU *c) {
    /* SteamGameServer_GetSteamID returns uint64 in EDX:EAX (cdecl). */
    c->r[2] = 0x01100001u;
    RETC(1);
}
static void gog_noop(CPU *c) { RETC(0); }

/* Authoritative GalaxyWrp import allow-list, validated against FalloutNV.exe. */
#define GOG_IMPORT(name, fn) {"GalaxyWrp.dll", name, fn},
#define GOG_DATA(name) name,
static const ShimDef g_gog_defs[] = {
    GOG_IMPORT("GetHSteamPipe", gog_api_pipe)
    GOG_IMPORT("GetHSteamUser", gog_api_user)
    GOG_IMPORT("SteamAPI_GetHSteamPipe", gog_api_pipe)
    GOG_IMPORT("SteamAPI_GetHSteamUser", gog_api_user)
    GOG_IMPORT("SteamAPI_GetSteamInstallPath", gog_api_install_path)
    GOG_IMPORT("SteamAPI_Init", gog_api_init)
    GOG_IMPORT("SteamAPI_InitSafe", gog_api_init)
    GOG_IMPORT("SteamAPI_IsSteamRunning", gog_api_running)
    GOG_IMPORT("SteamAPI_RegisterCallResult", gog_api_register_call_result)
    GOG_IMPORT("SteamAPI_RegisterCallback", gog_api_register_callback)
    GOG_IMPORT("SteamAPI_RestartApp", gog_api_restart)
    GOG_IMPORT("SteamAPI_RestartAppIfNecessary", gog_api_restart_if_needed)
    GOG_IMPORT("SteamAPI_RunCallbacks", gog_api_callbacks)
    GOG_IMPORT("SteamAPI_SetMiniDumpComment", gog_api_minidump_comment)
    GOG_IMPORT("SteamAPI_SetTryCatchCallbacks", gog_api_try_catch)
    GOG_IMPORT("SteamAPI_Shutdown", gog_api_shutdown)
    GOG_IMPORT("SteamAPI_UnregisterCallResult", gog_api_unregister_call_result)
    GOG_IMPORT("SteamAPI_UnregisterCallback", gog_api_unregister_callback)
    GOG_IMPORT("SteamAPI_WriteMiniDump", gog_api_write_minidump)
    GOG_IMPORT("SteamApps", gog_get_apps)
    GOG_IMPORT("SteamClient", gog_get_client)
    GOG_IMPORT("SteamContentServer", gog_get_content_server)
    GOG_IMPORT("SteamContentServerUtils", gog_get_content_server_utils)
    GOG_IMPORT("SteamContentServer_Init", gog_server_true)
    GOG_IMPORT("SteamContentServer_RunCallbacks", gog_noop)
    GOG_IMPORT("SteamContentServer_Shutdown", gog_noop)
    GOG_IMPORT("SteamFriends", gog_get_friends)
    GOG_IMPORT("SteamGameServer", gog_get_game_server)
    GOG_IMPORT("SteamGameServerUtils", gog_get_game_server_utils)
    GOG_IMPORT("SteamGameServer_BSecure", gog_server_true)
    GOG_IMPORT("SteamGameServer_GetHSteamPipe", gog_api_pipe)
    GOG_IMPORT("SteamGameServer_GetHSteamUser", gog_api_user)
    GOG_IMPORT("SteamGameServer_GetIPCCallCount", gog_server_false)
    GOG_IMPORT("SteamGameServer_GetSteamID", gog_server_steam_id)
    GOG_IMPORT("SteamGameServer_Init", gog_server_true)
    GOG_IMPORT("SteamGameServer_InitSafe", gog_server_true)
    GOG_IMPORT("SteamGameServer_RunCallbacks", gog_noop)
    GOG_IMPORT("SteamGameServer_Shutdown", gog_noop)
    GOG_IMPORT("SteamMasterServerUpdater", gog_get_master_updater)
    GOG_IMPORT("SteamMatchmaking", gog_get_matchmaking)
    GOG_IMPORT("SteamMatchmakingServers", gog_get_matchmaking_servers)
    GOG_IMPORT("SteamNetworking", gog_get_networking)
    GOG_IMPORT("SteamRemoteStorage", gog_get_storage)
    GOG_IMPORT("SteamUser", gog_get_user)
    GOG_IMPORT("SteamUserStats", gog_get_stats)
    GOG_IMPORT("SteamUtils", gog_get_utils)
    GOG_IMPORT("Steam_GetHSteamUserCurrent", gog_api_user)
    GOG_IMPORT("Steam_RegisterInterfaceFuncs", gog_noop)
    GOG_IMPORT("Steam_RunCallbacks", gog_noop)
    /* API spellings found in some GalaxyWrp builds. */
    GOG_IMPORT("SteamApi_RestartAppIfNecessary", gog_api_restart_if_needed)
    GOG_IMPORT("SteamApi_Init", gog_api_init)
    GOG_IMPORT("SteamApi_Shutdown", gog_api_shutdown)
    GOG_IMPORT("SteamApi_RunCallbacks", gog_api_callbacks)
    GOG_IMPORT("SteamApi_RegisterCallback", gog_api_register_callback)
    GOG_IMPORT("SteamApi_UnregisterCallback", gog_api_unregister_callback)
    GOG_IMPORT("SteamApi_IsSteamRunning", gog_api_running)
    {NULL, NULL, NULL}
};
static const char *const g_gog_data[] = {
    GOG_DATA("g_pSteamClientGameServer")
    NULL
};
#undef GOG_IMPORT
#undef GOG_DATA

void gog_compat_init(void) {
    rt_register_shims(g_gog_registry_defs);
    rt_register_shims(g_gog_defs);
    for (unsigned i = 0; g_gog_data[i]; ++i) {
        uint32_t slot = gmalloc(4);
        /* GalaxyWrp exports this pointer as the server-side SteamClient
           accessor. Keep it non-null and backed by our local offline client
           interface, matching the pointer's actual ABI semantics. */
        M32(slot) = !strcmp(g_gog_data[i], "g_pSteamClientGameServer")
            ? gog_interface(6) : 0;
        rt_register_data("GalaxyWrp.dll", g_gog_data[i], slot);
    }
    LOG("GalaxyWrp: registered dedicated GOG API handlers (offline/local mode)");
}
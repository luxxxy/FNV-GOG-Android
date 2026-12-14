/* Offline GalaxyWrp ABI for the GOG New Vegas executable. Based on this
 * repository's GOG handlers at 7838a9cb. Only expose the 11 game imports.
 * Windows Galaxy services and their MSVC runtime are not loaded on Android. */
#include "rt.h"
#define GOG_VTABLE_SLOTS 64

typedef struct {
    const char *name;
    uint32_t object;
    const ShimFn *methods;
    unsigned method_count;
} GOGInterface;

static void gog_api_init(CPU *c) { LOG("GalaxyWrp: offline GOG mode"); RETC(1); }
static void gog_api_shutdown(CPU *c) { RETC(0); }
static void gog_api_running(CPU *c) { RETC(1); }
static void gog_api_callbacks(CPU *c) { RETC(0); }
static void gog_api_register_callback(CPU *c) { RETC(0); }
static void gog_api_unregister_callback(CPU *c) { RETC(0); }

/* ---- ISteamUser ---- */
static void gog_user_handle(CPU *c) { RET(1, 0); }
static void gog_user_logged_on(CPU *c) { RET(1, 0); }
/* The caller passes the address of the returned CSteamID. */
static void gog_user_steam_id(CPU *c) {
    M32(ARG(0)) = 1;
    M32(ARG(0) + 4) = 0x01100001u;
    RET(ARG(0), 1);
}
static const ShimFn k_user_methods[] = {
    gog_user_handle, gog_user_logged_on, gog_user_steam_id
};

/* ---- ISteamApps ---- */
static void gog_apps_true(CPU *c) { RET(1, 0); }
static void gog_apps_false(CPU *c) { RET(0, 0); }
static void gog_apps_language(CPU *c) {
    static uint32_t value;
    if (!value) value = gstrdup("english");
    RET(value, 0);
}
static void gog_apps_subscribed_app(CPU *c) { RET(1, 1); }
static const ShimFn k_apps_methods[] = {
    gog_apps_true, gog_apps_false, gog_apps_false, gog_apps_false,
    gog_apps_language, gog_apps_language, gog_apps_subscribed_app
};

/* ---- ISteamUtils ---- */
static void gog_utils_zero(CPU *c) { RET(0, 0); }
static void gog_utils_universe(CPU *c) { RET(1, 0); }
static void gog_utils_app_id(CPU *c) { RET(22380, 0); }
static const ShimFn k_utils_methods[] = {
    gog_utils_zero, gog_utils_zero, gog_utils_universe, gog_utils_zero,
    NULL, NULL, NULL, NULL, NULL, gog_utils_app_id
};

/* ---- ISteamUserStats ---- */
static void gog_stats_true(CPU *c) { RET(1, 0); }
static void gog_stats_false1(CPU *c) { RET(0, 1); }
static void gog_stats_false2(CPU *c) { RET(0, 2); }
static void gog_stats_false3(CPU *c) { RET(0, 3); }
static void gog_stats_false4(CPU *c) { RET(0, 4); }
static void gog_stats_set_achievement(CPU *c) {
    LOG("GalaxyWrp: local achievement %s", GSTR(ARG(0)));
    RET(1, 1);
}
static void gog_stats_get_achievement(CPU *c) {
    if (ARG(1)) M8(ARG(1)) = 0;
    RET(1, 2);
}
static const ShimFn k_stats_methods[] = {
    gog_stats_true, gog_stats_false2, gog_stats_false2, gog_stats_false2,
    gog_stats_false2, gog_stats_false4, gog_stats_get_achievement,
    gog_stats_set_achievement, gog_stats_false1, gog_stats_false3,
    gog_stats_true, gog_stats_false1, gog_stats_false2, gog_stats_false3
};


/* ---- ISteamFriends: local identity, no network-backed friends ---- */
static void gog_friends_name(CPU *c) {
    static uint32_t value;
    if (!value) value = gstrdup("Player");
    RET(value, 0);
}
static const ShimFn k_friends_methods[] = {
    gog_friends_name
};


static GOGInterface g_interfaces[] = {
    {"ISteamUser", 0, k_user_methods, sizeof(k_user_methods) / sizeof(k_user_methods[0])},
    {"ISteamApps", 0, k_apps_methods, sizeof(k_apps_methods) / sizeof(k_apps_methods[0])},
    {"ISteamUtils", 0, k_utils_methods, sizeof(k_utils_methods) / sizeof(k_utils_methods[0])},
    {"ISteamUserStats", 0, k_stats_methods, sizeof(k_stats_methods) / sizeof(k_stats_methods[0])},
    {"ISteamFriends", 0, k_friends_methods, sizeof(k_friends_methods) / sizeof(k_friends_methods[0])},
};

static uint32_t gog_interface(unsigned index) {
    if (index >= sizeof(g_interfaces) / sizeof(g_interfaces[0])) return 0;
    GOGInterface *iface = &g_interfaces[index];
    if (iface->object) return iface->object;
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
    return iface->object;
}

/* ---- Steamworks-compatible interface factories ---- */
static void gog_get_user(CPU *c) { RETC(gog_interface(0)); }
static void gog_get_apps(CPU *c) { RETC(gog_interface(1)); }
static void gog_get_utils(CPU *c) { RETC(gog_interface(2)); }
static void gog_get_stats(CPU *c) { RETC(gog_interface(3)); }
static void gog_get_friends(CPU *c) { RETC(gog_interface(4)); }

static const ShimDef offline_exports[] = {
    {"GalaxyWrp.dll", "SteamAPI_Init", gog_api_init},
    {"GalaxyWrp.dll", "SteamAPI_IsSteamRunning", gog_api_running},
    {"GalaxyWrp.dll", "SteamAPI_RegisterCallback", gog_api_register_callback},
    {"GalaxyWrp.dll", "SteamAPI_RunCallbacks", gog_api_callbacks},
    {"GalaxyWrp.dll", "SteamAPI_Shutdown", gog_api_shutdown},
    {"GalaxyWrp.dll", "SteamAPI_UnregisterCallback", gog_api_unregister_callback},
    {"GalaxyWrp.dll", "SteamApps", gog_get_apps},
    {"GalaxyWrp.dll", "SteamFriends", gog_get_friends},
    {"GalaxyWrp.dll", "SteamUser", gog_get_user},
    {"GalaxyWrp.dll", "SteamUserStats", gog_get_stats},
    {"GalaxyWrp.dll", "SteamUtils", gog_get_utils},
    {NULL, NULL, NULL}
};

void gog_offline_init(void) {
    rt_register_shims(offline_exports);
}

/*
 * GOG registry compatibility for Fallout: New Vegas.
 *
 * The original GalaxyWrp.dll and Galaxy.dll are recompiled as guest modules.
 * This file only supplies the install-path registry value that the Windows
 * GOG runtime expects. It does not emulate Steamworks or replace Galaxy code.
 */
#include "rt.h"
#include <ctype.h>
#include <string.h>
#include <strings.h>

#define GOG_HKEY_LOCAL_MACHINE 0x80000002u
#define GOG_REGISTRY_HANDLE    0x7F00000Du
#define GOG_ERROR_SUCCESS      0u
#define GOG_ERROR_FILE_NOT_FOUND 2u
#define GOG_ERROR_INVALID_HANDLE 6u
#define GOG_ERROR_INVALID_PARAMETER 87u
#define GOG_ERROR_MORE_DATA    234u
#define GOG_REG_SZ             1u

static int ansi_equals_ascii(uint32_t guest, const char *expected) {
    if (!guest || !expected) return 0;
    for (size_t i = 0; expected[i]; ++i) {
        unsigned char actual = M8(guest + (uint32_t)i);
        if (!actual || tolower(actual) != tolower((unsigned char)expected[i]))
            return 0;
    }
    return M8(guest + (uint32_t)strlen(expected)) == 0;
}

static int wide_equals_ascii(uint32_t guest, const char *expected) {
    if (!guest || !expected) return 0;
    for (size_t i = 0; expected[i]; ++i) {
        uint16_t actual = M16(guest + (uint32_t)(i * 2));
        unsigned char wanted = (unsigned char)expected[i];
        if (actual > 0x7Fu || tolower((unsigned char)actual) != tolower(wanted))
            return 0;
    }
    return M16(guest + (uint32_t)(strlen(expected) * 2)) == 0;
}

static size_t install_path_a(char *out, size_t capacity) {
    const char *path = GAME_WIN_DIR;
    size_t length = strlen(path);
    if (length + 2 > capacity) return 0;
    memcpy(out, path, length);
    if (length && out[length - 1] != '\\' && out[length - 1] != '/')
        out[length++] = '\\';
    out[length++] = '\0';
    return length;
}

static size_t install_path_w(uint16_t *out, size_t capacity) {
    char path[512];
    size_t length = install_path_a(path, sizeof(path));
    if (!length || length > capacity) return 0;
    for (size_t i = 0; i < length; ++i)
        out[i] = (uint8_t)path[i];
    return length;
}

static uint32_t open_key_common(uint32_t root, uint32_t subkey,
                                uint32_t result, int wide) {
    if (result) M32(result) = 0;
    if (!result || !subkey) return GOG_ERROR_INVALID_PARAMETER;
    if (root != GOG_HKEY_LOCAL_MACHINE) return GOG_ERROR_FILE_NOT_FOUND;

    int match = wide
        ? wide_equals_ascii(subkey, "Software\\Bethesda Softworks\\FalloutNV")
        : ansi_equals_ascii(subkey, "Software\\Bethesda Softworks\\FalloutNV");
    if (!match) return GOG_ERROR_FILE_NOT_FOUND;

    M32(result) = GOG_REGISTRY_HANDLE;
    return GOG_ERROR_SUCCESS;
}

static uint32_t query_value_common(uint32_t key, uint32_t value_name,
                                   uint32_t reserved, uint32_t type_out,
                                   uint32_t data_out, uint32_t size_out,
                                   int wide) {
    if (key != GOG_REGISTRY_HANDLE) return GOG_ERROR_INVALID_HANDLE;
    if (reserved || !size_out || !value_name) return GOG_ERROR_INVALID_PARAMETER;

    int match = wide
        ? wide_equals_ascii(value_name, "Installed Path")
        : ansi_equals_ascii(value_name, "Installed Path");
    if (!match) return GOG_ERROR_FILE_NOT_FOUND;

    if (type_out) M32(type_out) = GOG_REG_SZ;

    char path_a[512];
    size_t chars = install_path_a(path_a, sizeof(path_a));
    if (!chars) return GOG_ERROR_INVALID_PARAMETER;

    if (!wide) {
        uint32_t required = (uint32_t)chars;
        uint32_t supplied = M32(size_out);
        M32(size_out) = required;
        if (!data_out) return GOG_ERROR_SUCCESS;
        if (supplied < required) return GOG_ERROR_MORE_DATA;
        memcpy(MEM + data_out, path_a, required);
        return GOG_ERROR_SUCCESS;
    }

    uint32_t required = (uint32_t)(chars * sizeof(uint16_t));
    uint32_t supplied = M32(size_out);
    M32(size_out) = required;
    if (!data_out) return GOG_ERROR_SUCCESS;
    if (supplied < required) return GOG_ERROR_MORE_DATA;
    for (size_t i = 0; i < chars; ++i)
        M16(data_out + (uint32_t)(i * sizeof(uint16_t))) = (uint8_t)path_a[i];
    return GOG_ERROR_SUCCESS;
}

static void gog_RegOpenKeyExA(CPU *c) {
    RET(open_key_common(ARG(0), ARG(1), ARG(4), 0), 5);
}
static void gog_RegOpenKeyExW(CPU *c) {
    RET(open_key_common(ARG(0), ARG(1), ARG(4), 1), 5);
}
static void gog_RegOpenKeyA(CPU *c) {
    RET(open_key_common(ARG(0), ARG(1), ARG(2), 0), 3);
}
static void gog_RegOpenKeyW(CPU *c) {
    RET(open_key_common(ARG(0), ARG(1), ARG(2), 1), 3);
}
static void gog_RegQueryValueExA(CPU *c) {
    RET(query_value_common(ARG(0), ARG(1), ARG(2), ARG(3),
                           ARG(4), ARG(5), 0), 6);
}
static void gog_RegQueryValueExW(CPU *c) {
    RET(query_value_common(ARG(0), ARG(1), ARG(2), ARG(3),
                           ARG(4), ARG(5), 1), 6);
}
static void gog_RegCloseKey(CPU *c) {
    RET(ARG(0) == GOG_REGISTRY_HANDLE ? GOG_ERROR_SUCCESS
                                      : GOG_ERROR_INVALID_HANDLE, 1);
}

static const ShimDef gog_registry_shims[] = {
    {"ADVAPI32.dll", "RegOpenKeyExA", gog_RegOpenKeyExA},
    {"ADVAPI32.dll", "RegOpenKeyExW", gog_RegOpenKeyExW},
    {"ADVAPI32.dll", "RegOpenKeyA", gog_RegOpenKeyA},
    {"ADVAPI32.dll", "RegOpenKeyW", gog_RegOpenKeyW},
    {"ADVAPI32.dll", "RegQueryValueExA", gog_RegQueryValueExA},
    {"ADVAPI32.dll", "RegQueryValueExW", gog_RegQueryValueExW},
    {"ADVAPI32.dll", "RegCloseKey", gog_RegCloseKey},
    {NULL, NULL, NULL}
};

void gog_registry_init(void) {
    rt_register_shims(gog_registry_shims);
    LOG("GOG: install-path registry compatibility registered");
}

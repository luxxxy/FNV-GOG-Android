/* Host regression test. The guest supplies synthetic in-memory WAV and MP3
 * streams. No GOG files, BSA extraction, Android device or speakers needed. */
#include "oblivion_shims.c"
#include "dshow.c"
#include <assert.h>
#include <stdarg.h>

uint8_t *MEM;
int g_log_level = 1;
void *g_hcom_slots[HCOM_MAX];
float test_mix(int frames, uint32_t wav, uint32_t size);
static uint32_t next_addr = 0x500000, stream;
static unsigned char file[128 * 1024];
static uint32_t length, offset, closed, missing;

uint32_t gmalloc(uint32_t size) {
    uint32_t a = next_addr;
    next_addr += (size + 7) & ~7u;
    assert(next_addr < 0x1200000);
    return a;
}
void gfree(uint32_t p) { assert(p); }
void rt_fatal(const char *fmt, ...) { abort(); }
void rt_set_last_error(CPU *c, uint32_t e) { abort(); }
int rt_host_path(const char *name, char *out, size_t n) { abort(); }

static uint32_t copy_bytes(uint32_t buf, uint32_t size) {
    if (size > length - offset) size = length - offset;
    if (size > 193) size = 193; /* deliberate partial reads */
    memcpy(MEM + buf, file + offset, size);
    offset += size;
    return size;
}

uint32_t rt_invoke(CPU *c, uint32_t fn, int argc, const uint32_t *args) {
    if (fn == 0xaf0400) {
        assert(argc == 4 && M32(args[0]) == 0x10000);
        switch (args[1]) {
            case 3: offset = 0; return missing ? 257 : 0;
            case 0: return copy_bytes(args[2], args[3]);
            case 4: ++closed; return 0;
            default: abort();
        }
    }
    assert(c->r[1] == stream);
    if (fn == 0x82f570) {
        assert(argc == 1);
        M32(args[0]) = length;
        M32(args[0] + 4) = 0;
        return length;
    }
    if (fn == 0x82f310) {
        assert(argc == 2 && !args[0] && !args[1]);
        offset = 0;
        return 0;
    }
    assert(fn == 0x82f3c0 && argc == 4 && !args[2]);
    M32(args[3]) = copy_bytes(args[0], args[1]);
    return 0;
}

static uint32_t run(ShimFn fn, int n, uint32_t *args) {
    CPU guest = {0};
    CPU *c = &guest;
    c->r[4] = 0x10000;
    for (int i = 0; i < n; ++i) ARG(i) = args[i];
    fn(c);
    assert(c->r[4] == 0x10004 + 4 * n);
    return c->r[0];
}
#define CALL(fn, ...) run(shim_##fn, sizeof((uint32_t[]){__VA_ARGS__}) / 4, (uint32_t[]){__VA_ARGS__})

static void load(const char *path) {
    FILE *f = fopen(path, "rb");
    assert(f);
    length = fread(file, 1, sizeof file, f);
    assert(length > 200 && feof(f));
    fclose(f);
}

static void wave_test(const char *path) {
    load(path);
    uint32_t name = gmalloc(80), info = gmalloc(72), root = gmalloc(20), ck = gmalloc(20);
    strcpy(GSTR(name), "sound\\fx\\test.wav");
    M32(info + 4) = 0x564157;
    M32(info + 8) = 0xaf0400;
    uint32_t h = CALL(mmioOpenA, name, info, 0x10000);
    assert(h && closed == 1);
    M32(root + 8) = 0x45564157;
    assert(!CALL(mmioDescend, h, root, 0, MMIO_FINDRIFF));
    M32(ck) = 0x20746d66;
    assert(!CALL(mmioDescend, h, ck, root, MMIO_FINDCHUNK));
    uint32_t fmt = gmalloc(16);
    assert(CALL(mmioRead, h, fmt, 16) == 16 && M16(fmt) == 1 && M16(fmt + 14) == 16);
    assert(!CALL(mmioAscend, h, ck, 0));
    M32(ck) = 0x61746164;
    assert(!CALL(mmioDescend, h, ck, root, MMIO_FINDCHUNK));
    uint32_t data = gmalloc(72);
    assert(!CALL(mmioGetInfo, h, data, 0));
    uint32_t pcm = M32(data + 28), n = M32(ck + 4);
    assert(n && !memcmp(MEM + pcm, file + M32(ck + 12), n));
    assert(test_mix(4096, pcm, n) > 0.05f);
    assert(!CALL(mmioClose, h, 0));
    --length;
    assert(!CALL(mmioOpenA, name, info, 0x10000) && closed == 2);
    missing = 1;
    assert(!CALL(mmioOpenA, name, info, 0x10000) && closed == 2);
    M32(data + 4) = FOURCC_MEM;
    M32(data + 24) = fmt;
    M32(data + 20) = 16;
    h = CALL(mmioOpenA, 0, data, 0);
    assert(h && mm_get(h)->buf == fmt && !mm_get(h)->owned);
    assert(!CALL(mmioClose, h, 0));
    puts("PASS WAV callback, PCM output, short reads, truncation, open failure, memory playback");
}

static void music_test(const char *path) {
    load(path);
    uint32_t filter = gmalloc(0x1e8), guid = gmalloc(16), time = gmalloc(8), event = gmalloc(4);
    stream = gmalloc(0x138);
    M32(filter) = 0x0107cd6c;
    M32(filter + 0x74) = stream;
    M32(stream) = 0x0107cb4c;
    M32(M32(stream) + 4) = 0x82f310;
    M32(M32(stream) + 8) = 0x82f3c0;
    M32(M32(stream) + 12) = 0x82f570;
    strcpy(GSTR(stream + 4), "Data\\Music\\Special\\MainTitle.mp3");
    memcpy(MEM + guid, IID_IGraphBuilder, 16);
    uint32_t g = ds_query(calloc(1, sizeof(Graph)), guid);
    assert(!CALL(ds_AddFilter, g, filter, 0) && graphs->track);
    memcpy(MEM + guid, IID_IMediaControl, 16);
    uint32_t obj = gmalloc(4);
    assert(!CALL(ds_QueryInterface, g, guid, obj));
    uint32_t mc = M32(obj);
    assert(!CALL(ds_Release, g) && graphs->views == 1);
    assert(!CALL(mp_get_Duration, mc, time));
    double duration;
    memcpy(&duration, MEM + time, 8);
    assert(duration > 0.95 && duration < 1.1);
    assert(!test_mix(1024, 0, 0));
    assert(!CALL(mc_Run, mc));
    float peak = test_mix(4410, 0, 0);
    assert(peak > 0.05f);
    assert(!CALL(mc_Pause, mc) && !test_mix(1024, 0, 0));
    assert(!CALL(mp_get_CurrentPosition, mc, time));
    double pos;
    memcpy(&pos, MEM + time, 8);
    assert(fabs(pos - 0.1) < 0.001);
    assert(!CALL(ba_put_Volume, mc, -2000) && !CALL(mc_Run, mc));
    float quiet = test_mix(4410, 0, 0);
    assert(quiet > peak * 0.07f && quiet < peak * 0.13f);
    assert(!CALL(ba_put_Volume, mc, -10000) && !test_mix(1024, 0, 0));
    assert(!CALL(ba_put_Volume, mc, 0));
    assert(!CALL(mp_put_CurrentPosition, mc, 0, 0x3fe00000)); /* 0.5 seconds */
    assert(test_mix(30000, 0, 0) > 0.05f);
    assert(!CALL(me_GetEvent, mc, event, 0, 0, 0) && M32(event) == 1);
    assert(CALL(me_GetEvent, mc, event, 0, 0, 0) == E_ABORT_);
    assert(!CALL(mp_put_CurrentPosition, mc, 0, 0) && test_mix(2048, 0, 0) > 0.05f);
    assert(!CALL(mc_Stop, mc) && !test_mix(1024, 0, 0));
    assert(!CALL(ds_Release, mc) && !graphs && !test_mix(1024, 0, 0));
    puts("PASS MP3 output, duration, volume, pause, seek, completion, stop, interface lifetime");
}
int main(int argc, char **argv) {
    assert(argc >= 3);
    MEM = calloc(1, 0x1200000);
    assert(MEM);
    wave_test(argv[1]);
    for (int i = 2; i < argc; ++i) music_test(argv[i]);
    free(MEM);
}

/* NV uses file timestamps to sort enabled plugins. Return ordered dates to
 * the guest only when a launcher-managed list is available. */
static char nv_plugins[256][260];
static unsigned nv_count;
static char nv_list[1152];
static pthread_once_t nv_once = PTHREAD_ONCE_INIT;
static void nv_load_list(void) {
    snprintf(nv_list, sizeof nv_list, "%s/Documents/FalloutNV/plugins.txt", g_save_dir);
    FILE *f = fopen(nv_list, "r");
    if (!f) return;
    char line[512];
    while (nv_count < 256 && fgets(line,sizeof line,f)) {
        line[strcspn(line,"\r\n")] = 0;
        if (!*line || line[0]=='#' || strlen(line)>=260) continue;
        strcpy(nv_plugins[nv_count++],line);
    }
    fclose(f);
}
static time_t nv_filetime(const char *path, time_t normal) {
    const char *name = strrchr(path,'/');
    name = name ? name+1 : path;
    const char *ext = strrchr(name,'.');
    if (!ext || (strcasecmp(ext,".esm") && strcasecmp(ext,".esp"))) return normal;
    pthread_once(&nv_once,nv_load_list);
    for (unsigned i=0;i<nv_count;i++)
        if (!strcasecmp(name,nv_plugins[i])) return (time_t)1262304000 + 60*i;
    return normal;
}

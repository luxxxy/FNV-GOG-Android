/* Only expose a diagnostic log stream to the extender. */
extern size_t guest_vformat(char *, size_t, const char *, uint32_t);
#define IO "api-ms-win-crt-stdio-l1-1-0.dll"
static FILE *streams[32];
static uint32_t files;
static FILE *lookup_file(uint32_t p) {
    unsigned i=(p-files)/32;
    return i<32 && (p-files)%32==0 ? streams[i]:NULL;
}
SHIM(fsopen) {
    const char *path=GSTR(ARG(0)),*mode=GSTR(ARG(1));
    LOG("xNVSE file %s (%s)",path,mode);
    if(!path || !mode || *mode!='w') RETC(0);
    for(int i=3;i<32;i++) if(!streams[i]) {
#ifdef __ANDROID__
        if(strcmp(path,"nvse.log")) RETC(0);
        streams[i]=fopen("port/nvse.log","w");
#else
        streams[i]=tmpfile();
#endif
        RETC(streams[i]?files+i*32:0);
    }
    RETC(0);
}
SHIM(close_file) {
    uint32_t p=ARG(0);
    FILE *f=lookup_file(p);
    if (!f || p<files+96) RETC(EOF);
    streams[(p-files)/32]=NULL;
    RETC(fclose(f));
}
SHIM(flush_file) {
    FILE *f=lookup_file(ARG(0));
    RETC(f || !ARG(0)?fflush(f):EOF);
}
SHIM(put_char) {
    FILE *f=lookup_file(ARG(1));
    RETC(f?fputc(ARG(0),f):EOF);
}
SHIM(put_str) {
    FILE *f=lookup_file(ARG(1));
    if (f && ARG(0)) LOG("nvse.log %s",GSTR(ARG(0)));
    RETC(f?fputs(GSTR(ARG(0)),f):EOF);
}
SHIM(write_file) {
    FILE *f=lookup_file(ARG(3));
    RETC(f?fwrite(GSTR(ARG(0)),ARG(1),ARG(2),f):0);
}
SHIM(iob) { RETC(ARG(0)<3?files+32*ARG(0):0); }
SHIM(format) {
    uint32_t p=ARG(2),len=ARG(3);
    if (len>1048576 || !p) RETC(-1);
    size_t r=guest_vformat(GSTR(p),len,GSTR(ARG(4)),ARG(6));
    RETC(r<len?(int)r:-1);
}
SHIM(print_file) {
    FILE *f=lookup_file(ARG(2));
    if(!f) RETC(-1);
    char text[8192];
    size_t n=guest_vformat(text,sizeof text,GSTR(ARG(3)),ARG(5));
    RETC(n<sizeof text ? (int)fwrite(text,1,n,f) : -1);
}
static const ShimDef io_shims[]={
    {IO,"_fsopen",shim_fsopen},{IO,"fclose",shim_close_file},
    {IO,"fflush",shim_flush_file},{IO,"fwrite",shim_write_file},
    {IO,"fputc",shim_put_char},{IO,"fputs",shim_put_str},
    {IO,"__acrt_iob_func",shim_iob},
    {IO,"__stdio_common_vsprintf",shim_format},
    {IO,"__stdio_common_vsprintf_s",shim_format},
    {IO,"__stdio_common_vfprintf",shim_print_file},
    {NULL,NULL,NULL}
};
static void io_init(void) {
    files=gmalloc(32*32);
    memset(MEM+files,0,32*32);
    streams[0]=stdin;streams[1]=stdout;streams[2]=stderr;
    rt_register_shims(io_shims);
}

#include <errno.h>
extern size_t guest_vformat(char *, size_t, const char *, uint32_t);
#define IO "api-ms-win-crt-stdio-l1-1-0.dll"
static FILE *streams[32];
static uint32_t files;
static FILE *lookup_file(uint32_t p) {
    unsigned i=(p-files)/32;
    return i<32 && (p-files)%32==0 ? streams[i]:NULL;
}
/* Only the three known diagnostic streams can be opened by xNVSE. */
static uint32_t nv_log_open(const char *path,const char *mode) {
    if(!path || !mode || (*mode!='w' && *mode!='a')) return 0;
    const char *target;
    if(!strcmp(path,"nvse.log")) target="port/nvse.log";
    else if(!strcmp(path,"falloutnv_error.log")) target="port/falloutnv_error.log";
    else if(!strcmp(path,"falloutnv_havok.log")) target="port/falloutnv_havok.log";
    else return 0;
    for(int i=3;i<32;i++) if(!streams[i]) {
        streams[i]=fopen(target,*mode=='a'?"a":"w");
        return streams[i]?files+i*32:0;
    }
    return 0;
}
SHIM(fsopen) {
    RETC(nv_log_open(GSTR(ARG(0)),GSTR(ARG(1))));
}
SHIM(nv_fopen_s) {
    if(!ARG(0)) RETC(EINVAL);
    uint32_t file=nv_log_open(GSTR(ARG(1)),GSTR(ARG(2)));
    M32(ARG(0))=file;
    RETC(file?0:EACCES);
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
/* xNVSE 6.4.9 reads numeric INI options with sscanf(text, "%lu", &value).
 * UCRT passes 64-bit options, text, count, format, locale and a guest va_list.
 * Windows unsigned long and guest pointers stay 32 bits on arm64. */
SHIM(nv_scan) {
    uint32_t src=ARG(2), count=ARG(3), fmt=ARG(4), args=ARG(6);
    if (!src || !count || !fmt || !args || !M32(args)) RETC(EOF);
    if (strcmp(GSTR(fmt),"%lu")) RETC(0);
    const char *s=GSTR(src);
    size_t n=strnlen(s,count);
    if (!n) RETC(EOF);
    char *buf=malloc(n+1);
    if (!buf) RETC(EOF);
    memcpy(buf,s,n);
    buf[n]=0;
    char *end;
    unsigned long value=strtoul(buf,&end,10);
    int matched=end!=buf;
    if (matched) M32(M32(args))=(uint32_t)value;
    free(buf);
    RETC(matched);
}
static const ShimDef io_shims[]={
    {IO,"__stdio_common_vsscanf",shim_nv_scan},
    {IO,"fopen_s",shim_nv_fopen_s},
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

static int copy_string(uint32_t d,uint32_t cap,uint32_t s,int append) {
    if (!d || !cap || cap>UINT32_MAX-d) return EINVAL;
    size_t off=append?strnlen(GSTR(d),cap):0;
    if(!s || off>=cap){M8(d)=0;return EINVAL;}
    size_t n=strnlen(GSTR(s),cap-off);
    if(n>=cap-off){ M8(d)=0;return ERANGE; }
    memmove(GSTR(d)+off,GSTR(s),n+1);
    return 0;
}
SHIM(copy_s) { RETC(copy_string(ARG(0),ARG(1),ARG(2),0)); }
SHIM(cat_s) { RETC(copy_string(ARG(0),ARG(1),ARG(2),1)); }
#define STR_DLL "api-ms-win-crt-string-l1-1-0.dll"
static const ShimDef str_shims[]={
    {STR_DLL,"strcpy_s",shim_copy_s},{STR_DLL,"strcat_s",shim_cat_s},
    {NULL,NULL,NULL}
};

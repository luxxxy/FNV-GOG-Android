/* One entry per physical button, trigger and half-axis. SDL and the
 * touch overlay still supply standard XInput state to the game. */
static const uint16_t nv_bits[] = {4096,8192,16384,32768,256,512,16,32,64,128,1,2,4,8};
static int nv_mapping[24], nv_digital;
static SDL_Sensor *nv_gyro;
static int nv_gain, nv_sign_x, nv_sign_y, nv_hold;
static int nv_opt(const char *k, int def) {
    const char *s = getenv(k);
    return s ? atoi(s) : def;
}
void nv_input_start(void) {
    const char *map=getenv("NV_PAD");
    for(int i=0;i<24;i++) {
        int n=map ? atoi(map) : i;
        nv_mapping[i]=(n<0 || n>=24)?i:n;
        if(map) { map=strchr(map,','); if(map) ++map; }
    }
    nv_digital=nv_opt("NV_DIGITAL",0);
    nv_gain=nv_opt("NV_GYRO",0);
    nv_hold=nv_opt("NV_AIM",0);
    nv_sign_x=nv_opt("NV_HORIZ",1);
    nv_sign_y=nv_opt("NV_VERT",1);
    if(!nv_gain || SDL_InitSubSystem(SDL_INIT_SENSOR)!=0) return;
    for(int i=0;i<SDL_NumSensors();i++)
        if(SDL_SensorGetDeviceType(i)==SDL_SENSOR_GYRO && (nv_gyro=SDL_SensorOpen(i))) break;
    if(!nv_gyro) LOG("No gyroscope available");
}
static int16_t nv_clamp(int n) { return n>32767?32767:n< -32767?-32767:n; }
static void nv_pad(uint16_t *b, uint8_t *lt, uint8_t *rt, int16_t *lx, int16_t *ly, int16_t *rx, int16_t *ry) {
    int val[24]={0}, axes[]={*lx,*ly,*rx,*ry};
    for(int i=0;i<24;i++) {
        int a=axes[i>=16 ? (i-16)/2 : 0];
        int n=i<14 ? ((*b & nv_bits[i])?32767:0) :
            i==14 ? *lt*128 : i==15 ? *rt*128 : (i&1 ? a : -a);
        if(n>val[nv_mapping[i]]) val[nv_mapping[i]]=n;
    }
    *b=0;
    for(int i=0;i<14;i++) if(val[i]>14000) *b|=nv_bits[i];
    *lt=nv_clamp(val[14])>>7; *rt=nv_clamp(val[15])>>7;
    *lx=nv_clamp(val[17]-val[16]); *ly=nv_clamp(val[19]-val[18]);
    *rx=nv_clamp(val[21]-val[20]); *ry=nv_clamp(val[23]-val[22]);
}
static void nv_motion(uint16_t b, uint8_t lt, int16_t *lx, int16_t *ly, int16_t *rx, int16_t *ry) {
    if(nv_digital) {
        *lx=(b&8)?32767:(b&4)?-32767:*lx;
        *ly=(b&1)?32767:(b&2)?-32767:*ly;
    }
    float d[3];
    if(nv_gyro && (!nv_hold || lt>32) && SDL_SensorGetData(nv_gyro,d,3)==0) {
        int sign=SDL_GetDisplayOrientation(0)==SDL_ORIENTATION_LANDSCAPE_FLIPPED?-1:1;
        float x=d[0]*sign*nv_sign_x, y=d[1]*sign*nv_sign_y;
        if(fabsf(x)>0.035f) *rx=nv_clamp(*rx+(int)(x*nv_gain));
        if(fabsf(y)>0.035f) *ry=nv_clamp(*ry+(int)(y*nv_gain));
    }
}

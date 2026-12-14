#include "rt.h"
#include <SDL2/SDL.h>
#include <assert.h>
#include "nv_input.h"
int g_log_level;
int main(void) {
    nv_input_start();
    uint16_t b=0x1000;uint8_t lt=127,rt=255;
    int16_t lx=-32000,ly=1234,rx=-4567,ry=5678;
    nv_pad(&b,&lt,&rt,&lx,&ly,&rx,&ry);
    assert(b==4096 && lt==127 && rt==255 && lx==-32000 && ly==1234 && rx==-4567 && ry==5678);
    setenv("NV_PAD","1,0",1);
    setenv("NV_DIGITAL","1",1);
    nv_input_start();
    nv_pad(&b,&lt,&rt,&lx,&ly,&rx,&ry);
    assert(b==8192);
    nv_motion(8,lt,&lx,&ly,&rx,&ry);
    assert(lx==32767 && ry==5678);
    puts("PASS controller mapping and digital input");
}

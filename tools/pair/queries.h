/* Each script reads one axis. Keep the latest XInput values independent
 * of the querying thread and avoid extra polls or synthetic input events. */
static int nv_pad_axes[6];
void nv_capture_pad(int lx,int ly,int rx,int ry,int lt,int rt) {
    const int state[]={lx,ly,rx,ry,lt,rt};
    for(unsigned i=0;i<6;i++)
        __atomic_store_n(&nv_pad_axes[i],state[i],__ATOMIC_RELAXED);
}
static double nv_pad_value(unsigned axis) {
    const int left=7849, right=8689;
    if(axis>=6) return (axis==6?left:right)*(1.0/32767);
    int v=__atomic_load_n(&nv_pad_axes[axis],__ATOMIC_RELAXED);
    if(axis>=4) return v*(1.0/255);
    int dz=axis<2?left:right;
    /* The negative half of a signed XInput axis has one extra step. */
    if(v>dz) return (v-dz)*(1.0/(32767-dz));
    if(v< -dz-1) return (v+dz+1)*(1.0/(32767-dz));
    return 0;
}
/* GOG 1.4.0.525. Run read-only queries against the active game state.
 * Validate virtual dispatch against the port's compiled function table. */
extern int nv_game_target(uint32_t addr);
static uint32_t nv_method(uint32_t self,unsigned offset) {
    if(!jip_ptr(self)) return 0;
    uint32_t vt=M32(self);
    if(!jip_ptr(vt)) return 0;
    uint32_t fn=M32(vt+offset);
    return nv_game_target(fn)?fn:0;
}
static uint32_t nv_proc_call(CPU *c,uint32_t self,unsigned offset) {
    uint32_t fn=nv_method(self,offset);
    if(!fn) return 0;
    c->r[1]=self;
    return rt_invoke(c,fn,0,NULL);
}
static double nv_read_float(CPU *c,uint32_t self,uint32_t fn,int argc,const uint32_t *args) {
    if(!jip_ptr(self) || !nv_game_target(fn)) return 0;
    uint32_t top=c->top;
    c->r[1]=self;
    rt_invoke(c,fn,argc,args);
    double value=c->top==((top-1)&7)?ST(0):0;
    c->top=top;
    return value;
}
static double nv_query(CPU *c,unsigned op,uint32_t ref) {
    if(op>=0x2205 && op<=0x220C) return nv_pad_value(op-0x2205);
    uint32_t player=M32(0x11DEA3C), hud=M32(0x11D96C0);
    uint32_t proc=jip_actor(ref)?M32(ref+0x68):0;
    if(!jip_ptr(proc)) proc=0;
    switch(op) {
    case 0x2605: {
        if(!jip_actor(ref)) return 0;
        uint32_t node=nv_proc_call(c,ref+0x94,8);
        for(unsigned n=0;n<4096 && jip_ptr(node);++n,node=M32(node+4)){
            uint32_t effect=M32(node);
            if(jip_ptr(effect) && M32(effect+0x2C)==5) return 1;
        }
        return 0;
    }
    case 0x2734: return proc?(int32_t)M32(proc+0x28):-1;
    case 0x273B: case 0x273C: case 0x273D: {
        unsigned offset=op==0x273B?0x734:op==0x273C?0x5AC:0x300;
        double v=nv_read_float(c,proc,nv_method(proc,offset),0,NULL);
        return op==0x273B?(float)v:v;
    }
    case 0x274A: {
        if(!jip_ptr(player) || !M32(player+0x40)) return -1;
        if(M8(player+0xDF1)) return 1;
        if(M8(player+0xDF0)) return 3;
        c->r[1]=0x11E0E80;
        return (int32_t)rt_invoke(c,0x973710,2,(uint32_t[]){player,0})>0?2:0;
    }
    case 0x275A: return jip_actor(ref) && !(M8(ref+0x105)&4);
    case 0x2769: {
        unsigned state=nv_proc_call(c,proc,0x3E4)&0xFFFF;
        return state>=2 && state<=5;
    }
    case 0x276A: return jip_ptr(hud)?M8(hud+0x1FC):0;
    case 0x276C: case 0x276D: case 0x27B5: case 0x28E7: {
        if(!proc || M8(proc+0x28)>1) return 0;
        uint32_t control=M32(proc+0x138);
        if(!jip_ptr(control)) return 0;
        if(op==0x27B5) return !!(M8(control+0x3F0)&2);
        return MF32(control+(op==0x276C?0x548:op==0x276D?0x530:0x54C));
    }
    case 0x277A: return jip_ptr(player) && M32(player+0xE34) &&
        (nv_proc_call(c,M32(player+0x68),0x454)&255);
    case 0x27A2: {
        uint32_t ammo=proc && M8(proc+0x28)<=1?M32(proc+0x118):0;
        return jip_ptr(ammo)?(int32_t)M32(ammo+4):0;
    }
    case 0x27AD: return proc && M32(proc+0x28)<=1 && M8(proc+0x13C)==1;
    case 0x2802: case 0x2803: case 0x290A: case 0x290B: {
        uint32_t hit=proc && M32(proc+0x28)<=1?M32(proc+0x240):0;
        if(!jip_ptr(hit)) return 0;
        if(op!=0x2802) return MF32(hit+(op==0x2803?0x20:op==0x290A?0x18:0x1C));
        if(!jip_ptr(player) || M32(player+0x7B8)>4) return 0;
        uint32_t factor=M32(0x119B310+(M32(hit+4)==player?0:20)+4*M32(player+0x7B8));
        return jip_ptr(factor)?(double)MF32(hit+0x14)*MF32(factor+4):0;
    }
    case 0x282A: {
        uint32_t menus=M32(0x11F350C);
        return jip_ptr(menus) && (M32(menus+0xBC)||M32(menus+0xEC)||M32(menus+0x124)||M32(menus+0x14C));
    }
    case 0x2830: return proc && M8(ref+0x14C) && !M8(proc+0x28)?
        nv_read_float(c,ref,0x885560,2,(uint32_t[]){M32(ref+0x38),M32(ref+0x40)}):0;
    case 0x283C: {
        uint32_t pkg=nv_proc_call(c,proc,0x27C);
        if(!jip_ptr(pkg)) return 0;
        unsigned kind=M8(pkg+0x20);
        if(kind!=0x12) return kind==10 || kind==22;
        c->r[1]=pkg;
        return !!(rt_invoke(c,0x981990,0,NULL)&255);
    }
    case 0x2849: {
        uint32_t state=jip_actor(ref)?M32(ref+0x190):0;
        return jip_ptr(state) && M32(state+0x1C) && !M32(state+0x20);
    }
    case 0x287C: return M32(0x11F2258)==4 && jip_ptr(player) && MF32(player+0xE18)>0;
    case 0x3135: return nv_read_float(c,ref,0x567400,0,NULL);
    case 0x3141: return M32(0x866EA0)>>20;
    case 0x3162: return jip_actor(ref)?nv_read_float(c,ref,0x884EB0,0,NULL):0;
    case 0x3187: {
        if(!jip_ptr(player) || !jip_ptr(ref)) return 0;
        uint32_t node=M32(player+0xD48);
        for(unsigned n=0;n<4096 && jip_ptr(node);++n,node=M32(node+4)){
            uint32_t marker=M32(node);
            if(jip_ptr(marker) && M8(marker+4) && M32(marker)==ref) return 1;
        }
        return 0;
    }
    case 0x31AF: return M8(0x11CABB8);
    case 0x31E6: return (int32_t)M32(0x11CCA80);
    case 0x3C97: return jip_ptr(player) && !M8(player+0x66E);
    case 0x3C9E: case 0x3CA0: case 0x3CCC: {
        if(!jip_actor(ref)) return 0;
        uint32_t data=nv_proc_call(c,proc,0x148);
        uint32_t form=jip_ptr(data)?M32(data+8):0;
        if(!jip_ptr(form)) return op==0x3C9E;
        unsigned kind=M8(form+0xF4);
        return op==0x3CCC?kind:op==0x3C9E?kind<=2:(kind>=3 && kind<=13);
    }
    case 0x3CA4: {
        if(!jip_ptr(hud) || !M32(hud+0x18C)) return 0;
        unsigned n=1;
        for(uint32_t p=M32(hud+0x190);jip_ptr(p);p=M32(p+4))
            if(++n>4096) return 0;
        return n;
    }
    case 0x3CCF: return jip_actor(ref)?nv_read_float(c,ref,0x8A0C20,0,NULL):0;
    case 0x3CDC: return jip_ptr(ref) && (M32(ref+8)&0x4000);
    case 0x3CDD: return jip_ptr(player) && !(M8(player+0x66D)&1);
    case 0x3CE9: {
        uint32_t menu=M32(0x11D9FDC);
        return jip_ptr(menu)?(double)M32(menu+0x28):-1;
    }
    default: return 0;
    }
}

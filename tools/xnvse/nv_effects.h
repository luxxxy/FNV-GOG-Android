/* GOG 1.4.0.525 active effects and radiation queries. Data offsets follow
 * JIP LN GameObjects.h, GameEffects.h, GameData.h and GameProcess.h. */
#include <math.h>

static uint32_t nv_magic_item(uint32_t form) {
    switch(jip_type(form)) {
        case 0x13: case 0x14: return form+0x18;
        case 0x1D: case 0x2F: return form+0x30;
        default: return 0;
    }
}

static int nv_spell_target(uint32_t ref,uint32_t target,int list) {
    if(!jip_actor(ref) || !jip_ptr(target) || (list && jip_type(target)!=0x55)) return 0;
    uint32_t effects=0;
    if(ref==M32(0x11DEA3C)) effects=M32(ref+0x210);
    else {
        uint32_t process=M32(ref+0x68);
        if(jip_ptr(process) && M32(process+0x28)<=1) effects=M32(process+0x1B8);
    }
    unsigned remaining=131072;
    while(jip_ptr(effects) && remaining) {
        remaining--;
        uint32_t effect=M32(effects);
        effects=M32(effects+4);
        if(!jip_ptr(effect) || !M8(effect+0x10) || M8(effect+0x13)) continue;
        uint32_t magic=M32(effect+8);
        if(!jip_ptr(magic)) continue;
        /* The GOG condition loader resolves a MagicItem argument to its
           embedded object. A FormList instead contains base forms. */
        if(!list) {
            if(magic==target) return 1;
            continue;
        }
        for(uint32_t n=target+0x18;jip_ptr(n) && remaining;n=M32(n+4)) {
            remaining--;
            if(nv_magic_item(M32(n))==magic) return 1;
        }
    }
    return 0;
}

static uint32_t nv_extra(uint32_t ref,unsigned type) {
    uint32_t n=M32(ref+0x48);
    for(unsigned i=0;i<4096 && jip_ptr(n);i++,n=M32(n+8))
        if(M8(n+4)==type) return n;
    return 0;
}

static float nv_emission(uint32_t ref) {
    uint32_t loaded=M32(0x11C95C8);
    if(!jip_ptr(loaded)) return 0;
    uint32_t count=M32(loaded+0x94), buckets=M32(loaded+0x98);
    if(!jip_ptr(buckets) || count>65536 || !M32(loaded+0x9C)) return 0;
    float sum=0;
    unsigned budget=65536;
    for(unsigned i=0;i<count && budget;i++) {
        for(uint32_t n=M32(buckets+i*4);jip_ptr(n) && budget;n=M32(n)) {
            budget--;
            uint32_t source=M32(n+8);
            if(!jip_ptr(source)) continue;
            uint32_t rad=nv_extra(source,0x5C), level=nv_extra(source,0x5D);
            if(!rad || !level) continue;
            float radius=MF32(rad+12);
            float x=MF32(ref+0x30)-MF32(source+0x30);
            float y=MF32(ref+0x34)-MF32(source+0x34);
            float z=MF32(ref+0x38)-MF32(source+0x38);
            float d=sqrtf(x*x+y*y+z*z);
            if(radius>d) sum+=MF32(level+12)*(radius-d)/radius;
        }
    }
    return sum;
}

static double nv_radiation(CPU *c,uint32_t ref) {
    if(!jip_actor(ref)) return 0;
    uint32_t proc=M32(ref+0x68);
    if(!jip_ptr(proc) || M32(proc+0x28)!=0) return 0;
    if(ref==M32(0x11DEA3C)) {
        /* HighProcess::GetRadsSec at 008D97A0 returns the larger rate. */
        return MF32(proc+0x23C)+MF32(proc+0x238)+
               fmaxf(MF32(proc+0x234),MF32(proc+0x440));
    }
    float total=nv_emission(ref);
    if(M8(ref+0x14C)) {
        uint32_t state=M32(ref+0x64), water=0;
        uint32_t placed=jip_ptr(state)?M32(state):0;
        if(jip_ptr(placed)) {
            uint32_t base=M32(placed+0x20);
            if(jip_type(base)==0x23) water=M32(base+0x4C);
            if(jip_ptr(water) && jip_ptr(M32(water+0x80))) water=M32(water+0x80);
        } else if(jip_ptr(M32(ref+0x40))) {
            c->r[1]=M32(ref+0x40);
            water=rt_invoke(c,0x547770,0,NULL);
        }
        if(jip_ptr(water)) total+=M8(water+0x188)*MF32(M8(ref+0x14D)?0x11D0464:0x11D1468);
    }
    if(total) {
        /* Use the game's character/creature actor-value calculation. */
        uint32_t owner=ref+0xA4, table=M32(owner);
        if(table==0x10869A4 || table==0x1086FE4 || table==0x108418C) {
            uint32_t top=c->top;
            c->r[1]=owner;
            rt_invoke(c,M32(table+12),1,(uint32_t[]){0x14});
            if(c->top==((top-1)&7)) total*=1.0f-(float)ST(0)*0.01f;
            c->top=top;
        }
    }
    return total;
}

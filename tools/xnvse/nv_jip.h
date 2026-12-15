/* Native subsets of JIP LN, JohnnyGuitar and ShowOff for GOG 1.4.0.525.
 * References: carxt/JohnnyGuitarNVSE JG/internal/CommandOpcodes.h,
 * Demorome/ShowOff-NVSE SHOWOFF-NVSE/ShowOffNVSE.cpp.
 * IDs and field layout reference: jazzisparis/JIP-LN-NVSE, jip_nvse.cpp
 * and nvse/Game{Objects,Forms,ExtraData}.h. No Windows DLL is loaded. */
#include <strings.h>

static int jip_ptr(uint32_t p) {
    return p>=0x10000u && p<GUEST_VA_END-0x1000u;
}

static int jip_type(uint32_t p) { return jip_ptr(p)?M8(p+4):-1; }
static int jip_actor(uint32_t p) {
    int t=jip_type(p);
    return t==0x3B || t==0x3C;
}

static int jip_armor(uint32_t item) {
    if(jip_type(item)!=0x18) return 0;
    uint32_t flags=M32(item+0x78);
    return (flags&128)?3:((flags&8)?2:1);
}

static int jip_equipped(uint32_t ref) {
    if(jip_type(ref)!=0x3B) return 0;
    uint32_t equipment=M32(ref+0x1B4);
    if(!jip_ptr(equipment)) return 1;
    for(unsigned i=0;i<20;i++) {
        uint32_t item=M32(equipment+0x2C+16*i);
        if(jip_type(item)==0x18 && (M32(item+0x74)&4)) return jip_armor(item);
    }
    return 0;
}

/* tList stores its first node inline. Bound traversal even on cyclic lists. */
static int jip_list(uint32_t list,uint32_t form) {
    if(jip_type(list)!=0x55 || !jip_ptr(form)) return 0;
    uint32_t node=list+0x18;
    for(unsigned i=0;i<65536 && jip_ptr(node);i++,node=M32(node+4))
        if(M32(node)==form) return 1;
    return 0;
}

static int jip_factions(uint32_t ref,uint32_t list) {
    if(!jip_actor(ref) || jip_type(list)!=0x55) return 0;
    uint32_t base=M32(ref+0x20), changes=0;
    if(!jip_ptr(base)) return 0;
    uint32_t extra=M32(ref+0x48);
    for(unsigned i=0;i<4096 && jip_ptr(extra);i++,extra=M32(extra+8)) {
        if(M8(extra+4)==0x5E) { changes=M32(extra+12); break; }
    }
    uint32_t node=list+0x18;
    unsigned budget=262144;
    while(jip_ptr(node) && budget) {
        --budget;
        uint32_t faction=M32(node);
        node=M32(node+4);
        if(!jip_ptr(faction)) continue;
        int member=0;
        for(uint32_t p=base+0x5C;jip_ptr(p) && budget;p=M32(p+4)) {
            --budget;
            uint32_t data=M32(p);
            if(jip_ptr(data) && M32(data)==faction) {member=1;break;}
        }
        /* Negative runtime ranks remove membership inherited from the base. */
        for(uint32_t p=changes;jip_ptr(p) && budget;p=M32(p+4)) {
            --budget;
            uint32_t data=M32(p);
            if(jip_ptr(data) && M32(data)==faction)
                member=(int8_t)M8(data+4)>=0;
        }
        if(member && budget) return 1;
    }
    return 0;
}

#include "nv_effects.h"

static double jip_value(unsigned op,uint32_t ref,uint32_t arg,int script) {
    uint32_t player=M32(0x11DEA3C);
    switch(op) {
    case 0x27EC: return nv_spell_target(ref,arg,0);
    case 0x291A: return nv_spell_target(ref,arg,1);
    /* JohnnyGuitarNVSE CommandOpcodes.h and ShowOffNVSE.cpp */
    case 0x3147: return jip_actor(ref)?(int32_t)M32(ref+0x108):-1;
    case 0x3165: return jip_type(arg)==0x47 && (M8(arg+0x3C)&0x40);
    case 0x3168: {
        uint32_t ui=M32(0x11D8A80);
        return jip_ptr(ui)?M32(ui+0x4BC):0;
    }
    case 0x3CC3: return jip_ptr(player) && M8(player+0xE08);
    case 0x3CC4: return jip_ptr(player) && M8(player+0x79A);
    case 0x3CDA: return jip_ptr(ref) && M8(ref+0xF)==0xFF;
    case 0x2264: return script && arg?jip_armor(arg):jip_equipped(ref);
    case 0x2265: {
        if(jip_type(ref)!=0x3B) return 0;
        uint32_t base=M32(ref+0x20);
        return jip_type(base)==0x2A && jip_list(arg,M32(base+0x110));
    }
    case 0x28D9: return jip_factions(ref,arg);
    case 0x277D: return jip_actor(ref) && M8(ref+0x14C);
    case 0x273F: return jip_ptr(player)?(int32_t)M32(player+0x7B8):0;
    case 0x26FC: return jip_ptr(player) && M8(player+0xDF0) && !M8(player+0xDF1);
    case 0x27AA: return jip_ptr(player) && M8(player+0x651);
    case 0x27AB: return jip_ptr(player) && M8(player+0x652);
    default: return 0;
    }
}

static void jip_run(CPU *c,unsigned op,int script,int has_param) {
    uint32_t ref=ARG(script?2:0), arg=script?0:ARG(1), out=ARG(script?6:3);
    if(!jip_ptr(out)) RETC(0);
    if(script && has_param) {
        if(!ARG(1) || !ARG(7)) RETC(0);
        /* Use the game's ExtractArgs for the standard single form argument. */
        uint32_t temp=c->r[4]-4;
        uint32_t args[]={ARG(0),ARG(1),ARG(7),ref,ARG(3),ARG(4),ARG(5),temp};
        M32(temp)=0;
        c->r[4]=temp;
        unsigned ok=rt_invoke(c,0x5ACCB0,8,args);
        c->r[4]=temp+4;
        if(!(ok&255)) RETC(0);
        arg=M32(temp);
    }
    /* Record actual calls separately from registration, once per opcode. */
    static unsigned seen[0x4000/32];
    unsigned bit=1u<<(op%32);
    if(!(__atomic_load_n(&seen[op/32],__ATOMIC_RELAXED)&bit) &&
       !(__atomic_fetch_or(&seen[op/32],bit,__ATOMIC_RELAXED)&bit))
        LOG("Native NVSE command 0x%04X called (%s)",op,script?"script":"condition");
    double v=op==0x277C?nv_radiation(c,ref):jip_value(op,ref,arg,script);
    memcpy(MEM+out,&v,8);
    RETC(1);
}

#define JIP_COMMANDS(X) \
 X(GetArmorClass,0x2264,"GetAC",0,3) \
 X(IsRaceInList,0x2265,"",1,0x25) \
 X(GetInFactionList,0x28D9,"",1,0x25) \
 X(IsInWater,0x277D,"",1,0) \
 X(GetGameDifficulty,0x273F,"",0,0) \
 X(IsPCInCombat,0x26FC,"",0,0) \
 X(GetAlwaysRun,0x27AA,"",0,0) \
 X(GetAutoMove,0x27AB,"",0,0) \
 X(IsSpellTargetAlt,0x27EC,"",1,0x0B) \
 X(IsSpellTargetList,0x291A,"",1,0x25) \
 X(GetRadiationLevelAlt,0x277C,"",1,0) \
 X(GetLifeState,0x3147,"",1,0) \
 X(GetQuestFailed,0x3165,"GetQF",0,0x0E) \
 X(GetPipBoyMode,0x3168,"",0,0) \
 X(PlayerHasNightVisionActive,0x3CC3,"",0,0) \
 X(PlayerIsDrinkingPlacedWater,0x3CC4,"",0,0) \
 X(IsReferenceCloned,0x3CDA,"IsRefrCloned",1,0)
#define JIP_FN(name,op,alias,ref,param) \
 static void jip_eval_##name(CPU *c){jip_run(c,op,0,param);} \
 static void jip_exec_##name(CPU *c){jip_run(c,op,1,param);}
JIP_COMMANDS(JIP_FN)
#undef JIP_FN
typedef struct {
    const char *name,*alias;
    unsigned op,ref,param;
    ShimFn eval,exec;
    uint32_t entry;
} JipCommand;
#define JIP_ROW(name,op,alias,ref,param) {#name,alias,op,ref,param,jip_eval_##name,jip_exec_##name,0},
static JipCommand jip_commands[]={ JIP_COMMANDS(JIP_ROW) };
#undef JIP_ROW
#undef JIP_COMMANDS
#define JIP_COUNT (sizeof(jip_commands)/sizeof(jip_commands[0]))

/* Sparse IDs must never raise the contiguous xNVSE table limit. */
unsigned nv_jip_lookup(unsigned opcode) {
    for(unsigned i=0;i<JIP_COUNT;i++)
        if(jip_commands[i].op==opcode) return jip_commands[i].entry;
    return 0;
}
unsigned nv_jip_name(unsigned token) {
    if(!jip_ptr(token)) return 0;
    for(unsigned i=0;i<JIP_COUNT;i++) {
        JipCommand *cmd=jip_commands+i;
        if(!cmd->entry) continue;
        if(!strcasecmp(GSTR(token),cmd->name) ||
           (*cmd->alias && !strcasecmp(GSTR(token),cmd->alias))) {
            M8(token+0x204)=0x58;
            M32(token+0x208)=cmd->op;
            return 1;
        }
    }
    return 0;
}
static unsigned nv_group(unsigned op) {
    return op<0x3000?0:op<0x3C00?1:2;
}
static void jip_init(void) {
    const char *keys[]={"NV_JIP","NV_JG","NV_SO"};
    const char *labels[]={"JIP LN compatibility","JohnnyGuitar compatibility","ShowOff compatibility"};
    unsigned counts[3]={0};
    for(unsigned i=0;i<JIP_COUNT;i++) {
        JipCommand *cmd=jip_commands+i;
        unsigned group=nv_group(cmd->op);
        const char *on=getenv(keys[group]);
        if(!on || strcmp(on,"1")) continue;
        counts[group]++;
        uint32_t p=gmalloc(52);
        memset(MEM+p,0,52);
        M32(p)=gstrdup(cmd->name);
        M32(p+4)=gstrdup(cmd->alias);
        M32(p+8)=cmd->op;
        M32(p+12)=gstrdup(labels[group]);
        M16(p+16)=cmd->ref;
        if(cmd->param) {
            M16(p+18)=1; M32(p+20)=p+40;
            M32(p+40)=gstrdup(cmd->param==3?"ObjectID":cmd->param==11?"MagicItem":cmd->param==14?"Quest":"FormList");
            M32(p+44)=cmd->param;
            M32(p+48)=cmd->param==3;
        }
        M32(p+24)=rt_thunk(cmd->exec,cmd->name);
        M32(p+28)=0x5B1BA0;
        M32(p+32)=rt_thunk(cmd->eval,cmd->name);
        M32(p+36)=1;
        cmd->entry=p;
    }
    for(unsigned i=0;i<3;i++)
        if(counts[i]) LOG("%s: %u native commands ready",labels[i],counts[i]);
}

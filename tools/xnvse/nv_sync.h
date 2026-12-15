/* Windows SRW locks and condition variables keyed by guest address. */
#include <errno.h>
#include <time.h>
typedef struct NvSync {
    uint32_t key;
    pthread_rwlock_t rw;
    pthread_mutex_t gate;
    pthread_cond_t cv;
    struct NvSync *next;
} NvSync;
static NvSync *sync_for(uint32_t key) {
    static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
    static NvSync *list;
    pthread_mutex_lock(&lock);
    NvSync *s=list;
    while(s && s->key!=key) s=s->next;
    if(!s) {
        s=calloc(1,sizeof *s);
        s->key=key;
        if(pthread_rwlock_init(&s->rw,NULL) || pthread_mutex_init(&s->gate,NULL) ||
            pthread_cond_init(&s->cv,NULL)) rt_fatal("Cannot create sync object");
        s->next=list; list=s;
    }
    pthread_mutex_unlock(&lock);
    return s;
}
static void take(NvSync *s,int shared) {
    if(shared?pthread_rwlock_rdlock(&s->rw):pthread_rwlock_wrlock(&s->rw))
        rt_fatal("SRW lock failed");
}
SHIM(take_ex) { take(sync_for(ARG(0)),0); RET(0,1); }
SHIM(take_sh) { take(sync_for(ARG(0)),1); RET(0,1); }
SHIM(drop_lock) { pthread_rwlock_unlock(&sync_for(ARG(0))->rw); RET(0,1); }
SHIM(cv_signal) {
    NvSync *s=sync_for(ARG(0));
    pthread_mutex_lock(&s->gate);
    pthread_cond_broadcast(&s->cv);
    pthread_mutex_unlock(&s->gate);
    RET(0,1);
}
SHIM(cv_wait) {
    NvSync *s=sync_for(ARG(0)),*l=sync_for(ARG(1));
    uint32_t ms=ARG(2);
    pthread_mutex_lock(&s->gate);
    pthread_rwlock_unlock(&l->rw);
    int rc;
    if(ms==UINT32_MAX) rc=pthread_cond_wait(&s->cv,&s->gate);
    else {
        struct timespec t;
        clock_gettime(CLOCK_REALTIME,&t);
        t.tv_nsec+=(ms%1000)*1000000L;
        t.tv_sec+=ms/1000+t.tv_nsec/1000000000L;
        t.tv_nsec%=1000000000L;
        rc=pthread_cond_timedwait(&s->cv,&s->gate,&t);
    }
    pthread_mutex_unlock(&s->gate);
    take(l,ARG(3)&1);
    if(rc) rt_set_last_error(c,rc==ETIMEDOUT?1460:87);
    RET(rc==0,4);
}
static const ShimDef sync_shims[]={
    {"kernel32","AcquireSRWLockExclusive",shim_take_ex},
    {"kernel32","AcquireSRWLockShared",shim_take_sh},
    {"kernel32","ReleaseSRWLockExclusive",shim_drop_lock},
    {"kernel32","ReleaseSRWLockShared",shim_drop_lock},
    {"kernel32","SleepConditionVariableSRW",shim_cv_wait},
    {"kernel32","WakeAllConditionVariable",shim_cv_signal},
    {NULL,NULL,NULL}
};

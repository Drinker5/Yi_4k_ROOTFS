#include "adapter.h"
#include <assert.h>
#include <stddef.h>
#include <string.h>

struct fixture {
    struct stock_adapter a;
    admission state;
    int placement, idle, ready, fresh, rc, early, redraws;
    int event;
    enum admission_mode early_mode;
    char trace[64];
    size_t n;
};
static void mark(struct fixture *f, char c) { f->trace[f->n++] = c; f->trace[f->n] = 0; }
static int placement(void *p, admission *s) { struct fixture *f=p; mark(f,'P'); return s == &f->state && f->placement; }
static int idle(void *p) { struct fixture *f=p; mark(f,'I'); return f->idle; }
static int ready(void *p) { struct fixture *f=p; mark(f,'B'); return f->ready; }
static int fresh(void *p, const void *e) { struct fixture *f=p; mark(f,'C'); return e == &f->event && f->fresh; }
static void redraw(void *p) { struct fixture *f=p; mark(f,'D'); ++f->redraws; }
static int enqueue(void *p, const void *e) {
    struct fixture *f=p; mark(f,'Q');
    if (f->early) f->early_mode = stock_adapter_connect_consume(&f->a, e);
    return f->rc;
}
static int success(void *p, int rc) { struct fixture *f=p; mark(f,'R'); return rc == 42; }
static struct stock_ops ops(struct fixture *f) {
    struct stock_ops o = {f, placement, idle, ready, fresh, enqueue, success, redraw};
    return o;
}
static void setup(struct fixture *f) {
    struct stock_ops o;
    memset(f, 0, sizeof *f);
    f->placement=f->idle=f->ready=f->fresh=1;
    f->rc=42; o=ops(f);
    assert(stock_adapter_init(&f->a, &f->state, &o));
}
int main(void) {
    struct fixture f;
    struct stock_ops o;
    int rc;
    setup(&f);
    assert(stock_adapter_menu_uvc(&f.a));
    f.early=1; rc=-1;
    assert(stock_adapter_connect_produce(&f.a,&f.event,&rc) && rc==42);
    assert(f.early_mode==ADMISSION_UVC && !strcmp(f.trace,"PIDBQCR"));
    assert(!stock_adapter_menu_uvc(&f.a) && f.redraws==1);
    assert(stock_adapter_connect_consume(&f.a,&f.event)==ADMISSION_NONE);
    setup(&f); f.rc=-7; rc=99;
    assert(stock_adapter_connect_produce(&f.a,&f.event,&rc) && rc==-7);
    assert(!strcmp(f.trace,"PBQR"));
    assert(stock_adapter_connect_consume(&f.a,&f.event)==ADMISSION_NONE);
    setup(&f);
    assert(stock_adapter_connect_produce(&f.a,&f.event,&rc));
    assert(!stock_adapter_menu_uvc(&f.a));
    assert(stock_adapter_connect_consume(&f.a,&f.event)==ADMISSION_FILES);
    setup(&f); f.fresh=0;
    assert(stock_adapter_connect_consume(&f.a,&f.event)==ADMISSION_NONE);
    assert(!stock_adapter_connect_produce(&f.a,&f.event,&rc));
    setup(&f); f.idle=0;
    assert(!stock_adapter_menu_uvc(&f.a) && f.redraws==0);
    assert(stock_adapter_connect_produce(&f.a,&f.event,&rc));
    assert(stock_adapter_connect_consume(&f.a,&f.event)==ADMISSION_FILES);
    setup(&f);
    assert(stock_adapter_connect_produce(&f.a,&f.event,&rc));
    f.fresh=0;
    assert(stock_adapter_connect_consume(&f.a,&f.event)==ADMISSION_NONE);
    f.fresh=1;
    assert(stock_adapter_connect_consume(&f.a,&f.event)==ADMISSION_NONE);
    setup(&f); f.ready=0;
    assert(!stock_adapter_connect_produce(&f.a,&f.event,&rc));
    assert(!stock_adapter_menu_uvc(&f.a));
    memset(&f,0,sizeof f); o=ops(&f);
    assert(!stock_adapter_init(&f.a,&f.state,&o));
    assert(!stock_adapter_menu_uvc(&f.a));
    assert(!stock_adapter_connect_produce(&f.a,&f.event,&rc));
    assert(stock_adapter_connect_consume(&f.a,&f.event)==ADMISSION_NONE);
    assert(!stock_adapter_init(&f.a,NULL,&o));
    assert(!stock_adapter_init(&f.a,(admission *)((char *)&f.state+1),&o));
    f.placement=1; o.enqueue=NULL;
    assert(!stock_adapter_init(&f.a,&f.state,&o));
    return 0;
}

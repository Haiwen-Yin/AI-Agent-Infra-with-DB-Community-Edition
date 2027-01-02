#pragma once
#include "native_json.h"
#include <stdio.h>
#ifdef _WIN32
void cx_native_diagnostic(const char *stage);
#endif

#define CX_NATIVE_RESPONSE_MAX (512u*1024u)
#define CX_NATIVE_COOKIE_MAX 1024
#define CX_NATIVE_CSRF_MAX 256
static inline int cx_show_citations(const char *source) {
    return source && (!strcmp(source,"KNOWLEDGE_GROUNDED") ||
                      !strcmp(source,"KNOWLEDGE_EXTRACTS") || !strcmp(source,"MIXED_SOURCES"));
}
typedef struct {
    char origin[280],host[254],pin[65]; unsigned port;
    char cookie[CX_NATIVE_COOKIE_MAX],csrf[CX_NATIVE_CSRF_MAX];
    char username[256],principal_id[256]; int authenticated,mfa_setup;
} cx_native_client;
typedef struct { int status; char body[CX_NATIVE_RESPONSE_MAX]; char set_cookie[CX_NATIVE_COOKIE_MAX]; } cx_native_response;
typedef int (*cx_native_transport)(cx_native_client *,const char *,const char *,const char *,cx_native_response *);

static inline int cx_native_quote(const char *text,char *out,size_t cap) {
    if(!text||!out||!cap) return 0;
    size_t n=0;
    if(n+1>=cap)return 0;
    out[n++]='"';
    for(const unsigned char *p=(const unsigned char*)text;*p;p++) {
        const char *escape=NULL; char small[7]; size_t k=0;
        if(*p=='"')escape="\\\""; else if(*p=='\\')escape="\\\\";
        else if(*p=='\n')escape="\\n"; else if(*p=='\r')escape="\\r"; else if(*p=='\t')escape="\\t";
        else if(*p<0x20) { snprintf(small,sizeof small,"\\u%04x",*p); escape=small; }
        if(escape) { k=strlen(escape); if(n+k>=cap)return 0; memcpy(out+n,escape,k); n+=k; }
        else { if(n+1>=cap)return 0; out[n++]=(char)*p; }
    }
    if(n+2>cap)return 0;
    out[n++]='"'; out[n]=0; return 1;
}
static inline int cx_native_object(cx_json *j,cx_native_response *r,cx_json_token *tokens,size_t cap) {
    return cx_json_parse(j,r->body,strlen(r->body),tokens,cap) && j->tokens[0].type=='{';
}
static inline int cx_native_get(cx_native_client *c,cx_native_transport tx,const char *path,cx_native_response *r) {
    if(!c||!c->authenticated||!tx||!path||strncmp(path,"/portal/api/",12)||strstr(path,"..")) return 0;
    memset(r,0,sizeof *r); return tx(c,"GET",path,NULL,r);
}
static inline int cx_native_post(cx_native_client *c,cx_native_transport tx,const char *path,const char *body,cx_native_response *r) {
    if(!c||!c->authenticated||!tx||!path||strncmp(path,"/portal/api/",12)||strstr(path,"..")) return 0;
    memset(r,0,sizeof *r); return tx(c,"POST",path,body,r);
}
static inline int cx_native_login(cx_native_client *c,cx_native_transport tx,const char *username,const char *password,
                           const char *mfa_code,char *error,size_t error_cap) {
    char u[1024],p[2048],m[128],body[3400];
    if(!cx_native_quote(username,u,sizeof u)||!cx_native_quote(password,p,sizeof p)||
       !cx_native_quote(mfa_code?mfa_code:"",m,sizeof m)) return 0;
    int n=snprintf(body,sizeof body,"{\"username\":%s,\"password\":%s,\"mfa_code\":%s,\"auth_mode\":\"local\"}",u,p,m);
    memset(p,0,sizeof p); if(n<0||(size_t)n>=sizeof body)return 0;
    cx_native_response r={0};
#ifdef _WIN32
    cx_native_diagnostic("login_payload_ready");cx_native_diagnostic("login_transport_call_started");
#endif
    if(!tx(c,"POST","/portal/api/login",body,&r)) {
#ifdef _WIN32
        cx_native_diagnostic("login_transport_call_failed");
#endif
        if(error&&error_cap)snprintf(error,error_cap,"HTTPS 请求失败。请检查站点地址、证书指纹和网络连接 / HTTPS request failed. Check the site, certificate fingerprint and network.");
        return 0;
    }
#ifdef _WIN32
    cx_native_diagnostic("login_transport_call_finished");
#endif
    cx_json_token tokens[256]; cx_json j;
    if(!cx_native_object(&j,&r,tokens,256)) { if(error&&error_cap)snprintf(error,error_cap,"Invalid server response"); return 0; }
#ifdef _WIN32
    cx_native_diagnostic("login_json_parsed");
#endif
    size_t item=cx_json_get(&j,0,"success");
    int ok=item<j.count&&j.tokens[item].type=='b'&&r.body[j.tokens[item].start]=='t';
    if(!ok) { item=cx_json_get(&j,0,"error"); if(error&&error_cap&&item<j.count)cx_json_text(&j,item,error,error_cap);
        if(error&&error_cap&&!error[0])snprintf(error,error_cap,"Sign-in failed (%d)",r.status);
        return 0; }
    item=cx_json_get(&j,0,"csrf_token");
    if(item>=j.count||!cx_json_text(&j,item,c->csrf,sizeof c->csrf)||!c->csrf[0]||!r.set_cookie[0]) {
        if(error&&error_cap)snprintf(error,error_cap,"Session response was incomplete");
        return 0; }
    snprintf(c->cookie,sizeof c->cookie,"%s",r.set_cookie);
    snprintf(c->username,sizeof c->username,"%s",username);
    item=cx_json_get(&j,0,"principal_id");
    if(!cx_json_text(&j,item,c->principal_id,sizeof c->principal_id))c->principal_id[0]=0;
    item=cx_json_get(&j,0,"mfa_setup_required");
    c->mfa_setup=item<j.count&&j.tokens[item].type=='b'&&r.body[j.tokens[item].start]=='t';
    c->authenticated=1; return 1;
}
static inline int cx_native_logout(cx_native_client *c,cx_native_transport tx) {
    if(!c->authenticated)return 1;
    cx_native_response r={0};
    const char *path=c->mfa_setup?"/portal/api/auth/logout":"/portal/api/agent/release";
    int sent=cx_native_post(c,tx,path,"{}",&r);
    memset(c->cookie,0,sizeof c->cookie); memset(c->csrf,0,sizeof c->csrf);
    c->principal_id[0]=0;
    c->authenticated=0;c->mfa_setup=0; return sent&&r.status>=200&&r.status<300;
}

static inline void cx_message_field(cx_json *j,size_t row,const char *key,char *out,size_t cap){
    if(!cx_json_text(j,cx_json_get(j,row,key),out,cap))out[0]=0;
}
static inline int cx_read_id(const char *id){
    return id && *id && strlen(id)<=128 &&
        strspn(id,"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_:-")==strlen(id);
}
/* Only acknowledge successfully rendered messages from the foreground history request. */
static inline void cx_ack_history(cx_native_client *c,cx_native_transport tx,const char *type,
                                  const char *target,cx_json *page){
    int channel=!strcmp(type,"channel");
    if((!channel && strcmp(type,"agent")) || !cx_read_id(target))return;
    size_t rows=cx_json_get(page,0,"items");
    if(rows>=page->count||page->tokens[rows].type!='['||!page->tokens[rows].children)return;
    cx_native_response *r=calloc(1,sizeof *r);
    if(!r)return;
    char ids[13400]={0},body[14000],path[384],id[129];
    unsigned count=0;
    for(unsigned n=0;n<page->tokens[rows].children && n<100;n++){
        size_t row=cx_json_child(page,rows,n);
        cx_message_field(page,row,channel?"message_id":"execution_id",id,sizeof id);
        if(!cx_read_id(id))continue;
        if(channel){
            char sender[256],first[134];
            cx_message_field(page,row,"principal_id",sender,sizeof sender);
            size_t text=cx_json_get(page,row,"body_text");
            if(!strcmp(sender,c->principal_id)||text>=page->count||page->tokens[text].type!='s'
               ||page->tokens[text].end-page->tokens[text].start<=2)continue;
            snprintf(first,sizeof first,"%s\"%s\"",count?",":"",id);
            strcat(ids,first);
            count++;
        }else{
            char status[32];
            cx_message_field(page,row,"status",status,sizeof status);
            size_t unread=cx_json_get(page,row,"unread");
            if(strcmp(status,"COMPLETED")||unread>=page->count||page->tokens[unread].type!='b'
               ||page->data[page->tokens[unread].start]!='t')continue;
            snprintf(path,sizeof path,"/portal/api/desktop/agents/%s/turns/%s/read",target,id);
            if(!cx_native_post(c,tx,path,"{}",r)||r->status!=200)break;
        }
    }
    if(channel && count){
        const char *route="/portal/api/desktop/channel-reads";
        snprintf(body,sizeof body,"{\"channel_ids\":[\"%s\"]}",target);
        cx_json j;cx_json_token tokens[64];char reader[65];
        if(cx_native_post(c,tx,route,body,r)&&r->status==200&&cx_native_object(&j,r,tokens,64)){
            cx_message_field(&j,cx_json_get(&j,0,target),"reader",reader,sizeof reader);
            if(cx_read_id(reader)){
                snprintf(body,sizeof body,"{\"channel_ids\":[\"%s\"],\"reader\":\"%s\",\"message_ids\":[%s]}",target,reader,ids);
                cx_native_post(c,tx,route,body,r);
            }
        }
    }
    free(r);
}
typedef void (*cx_message_sink)(cx_json *,size_t,int,int,int,const char *,const char *,const char *);
static inline int cx_messages(cx_json j,const cx_native_client *client,const char *type,
                              const char *current_name,char conversation[65],char *body,cx_message_sink emit){
    int portal=!strcmp(type,"portal"),channel=!strcmp(type,"channel");
    size_t rows=cx_json_get(&j,0,portal?"messages":"items");
    if(rows>=j.count||j.tokens[rows].type!='[')return 0;
    char expert[256];
    size_t info=cx_json_get(&j,0,"expert");
    cx_message_field(&j,info,"name",expert,sizeof expert);
    if(!*expert)cx_message_field(&j,info,"key",expert,sizeof expert);
    if(!portal&&!channel)cx_message_field(&j,0,"conversation",conversation,65);
    for(unsigned i=0;i<j.tokens[rows].children;i++){
        size_t row=cx_json_child(&j,rows,i);
        char role[64],time[96],name[512],id[256];
        if(portal){
            cx_message_field(&j,row,"role",role,sizeof role);
            cx_message_field(&j,row,"timestamp",time,sizeof time);
            cx_message_field(&j,row,"content",body,CX_NATIVE_RESPONSE_MAX);
            int mine=!strcmp(role,"user");
            emit(&j,row,0,mine,!mine,mine?client->username:*expert?expert:"Portal",time,body);
        }else if(channel){
            cx_message_field(&j,row,"sender_principal_type",role,sizeof role);
            cx_message_field(&j,row,"principal_id",id,sizeof id);
            cx_message_field(&j,row,"sender_display_name",name,sizeof name);
            cx_message_field(&j,row,"created_at",time,sizeof time);
            cx_message_field(&j,row,"body_text",body,CX_NATIVE_RESPONSE_MAX);
            int mine=*id&&!strcmp(id,client->principal_id);
            emit(&j,row,1,mine,!strcmp(role,"AGENT"),mine?client->username:*name?name:id,time,body);
        }else{
            cx_message_field(&j,row,"body",body,CX_NATIVE_RESPONSE_MAX);
            emit(&j,row,2,1,0,client->username,"",body);
            cx_message_field(&j,row,"reply",body,CX_NATIVE_RESPONSE_MAX);
            if(!*body)cx_message_field(&j,row,"status",body,CX_NATIVE_RESPONSE_MAX);
            emit(&j,row,2,0,1,current_name,"",body);
        }
    }
    return 1;
}

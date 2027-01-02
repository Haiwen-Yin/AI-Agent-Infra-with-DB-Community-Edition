#pragma once
#include "native_client.h"
#ifndef _WIN32
#include <strings.h>
#define _strnicmp strncasecmp
#endif

/* The wire buffer is bounded by the caller and grows across Schannel records.
 * HTTP chunks, UTF-8 characters and Portal events have independent boundaries. */
typedef struct {
    cx_native_response *response;
    void (*emit)(const char *);
    size_t pos, length, event_start, scan, expected;
    int chunked, events, done, ended, seen;
} cx_wire_reader;

static inline int cx_event(cx_wire_reader *s, const char *line, size_t n) {
    if(!n || *line==':')return 1;
    if(s->done || n<5 || memcmp(line,"data:",5))return 0;
    cx_json j;
    cx_json_token *tokens=calloc(16384,sizeof *tokens);
    int ok=0;
    char type[24];
    if(!tokens || !cx_json_parse(&j,line+5,n-5,tokens,16384) ||
       !cx_json_text(&j,cx_json_get(&j,0,"type"),type,sizeof type))goto out;
    if(!strcmp(type,"token")){
        char *part=malloc(n+1);
        if(part && cx_json_text(&j,cx_json_get(&j,0,"content"),part,n+1)){
            if(*part){s->emit(part);s->seen=1;}
            ok=1;
        }
        free(part);
    } else if(!strcmp(type,"done")){
        size_t flag=cx_json_get(&j,0,"success");
        ok=s->seen && flag<j.count && j.tokens[flag].type=='b' && j.data[j.tokens[flag].start]=='t';
        s->done=ok;
    }
out:
    free(tokens);
    return ok;
}

static inline int cx_payload(cx_wire_reader *s,const char *p,size_t n){
    char *body=s->response->body;
    if(n>=CX_NATIVE_RESPONSE_MAX-s->length || memchr(p,0,n))return 0;
    memcpy(body+s->length,p,n);
    s->length+=n;
    body[s->length]=0;
    if(s->events)while(s->scan<s->length){
        if(body[s->scan++]!='\n')continue;
        size_t len=s->scan-1-s->event_start;
        const char *line=body+s->event_start;
        if(len && line[len-1]=='\r')len--;
        if(!cx_event(s,line,len))return 0;
        s->event_start=s->scan;
    }
    return 1;
}

static inline int cx_headers(cx_wire_reader *s,const char *wire,const char *split){
    const char *end=strstr(wire,"\r\n");
    if(!end || end<wire+12 || strncmp(wire,"HTTP/1.",7) || wire[8]!=' ')return 0;
    for(int i=9;i<12;i++)if(!isdigit((unsigned char)wire[i]))return 0;
    cx_native_response *r=s->response;
    r->status=(wire[9]-'0')*100+(wire[10]-'0')*10+wire[11]-'0';
    s->expected=SIZE_MAX;
    for(const char *h=end+2;h<split;){
        const char *line=strstr(h,"\r\n");
        if(!line || line>split)return 0;
        const char *v=memchr(h,':',(size_t)(line-h));
        if(!v)return 0;
        size_t k=(size_t)(v++-h);
        while(v<line && (*v==' '||*v=='\t'))v++;
        size_t n=(size_t)(line-v);
        if(k==10 && !_strnicmp(h,"Set-Cookie",k)){
            size_t bytes=strcspn(v,";\r\n");
            if(bytes && bytes<sizeof r->set_cookie){
                memcpy(r->set_cookie,v,bytes);r->set_cookie[bytes]=0;
            }
        }else if(k==14 && !_strnicmp(h,"Content-Length",k)){
            if(s->expected!=SIZE_MAX || !n)return 0;
            s->expected=0;
            for(;v<line;v++){
                if(!isdigit((unsigned char)*v))return 0;
                s->expected=s->expected*10+(*v-'0');
                if(s->expected>=sizeof r->body)return 0;
            }
        }else if(k==17 && !_strnicmp(h,"Transfer-Encoding",k)){
            if(s->chunked || n!=7 || _strnicmp(v,"chunked",7))return 0;
            s->chunked=1;
        }else if(k==12 && !_strnicmp(h,"Content-Type",k)){
            s->events=s->emit && r->status==200 && n>=17 && !_strnicmp(v,"text/event-stream",17);
        }
        h=line+2;
    }
    s->pos=(size_t)(split-wire)+4;
    return !s->chunked || s->expected==SIZE_MAX;
}

static inline int cx_feed(cx_wire_reader *s,const char *wire,size_t got){
    if(!s->pos){
        const char *split=strstr(wire,"\r\n\r\n");
        if(!split)return got<16384;
        if(split-wire>=16384 || !cx_headers(s,wire,split))return 0;
    }
    if(!s->chunked){
        if(!cx_payload(s,wire+s->pos,got-s->pos))return 0;
        s->pos=got;
        return s->length<=s->expected;
    }
    while(s->pos<got){
        if(s->ended)return 0;
        const char *start=wire+s->pos,*line=strstr(start,"\r\n");
        if(!line)return got-s->pos<=17;
        if(line==start || line-start>16)return 0;
        size_t n=0;
        for(const char *p=start;p<line;p++){
            int c=tolower((unsigned char)*p);
            if(!isxdigit(c))return 0;
            n=n*16+(isdigit(c)?c-'0':c-'a'+10);
            if(n>=CX_NATIVE_RESPONSE_MAX-s->length)return 0;
        }
        size_t offset=(size_t)(line+2-wire);
        if(got-offset<n+2)return 1;
        if(memcmp(wire+offset+n,"\r\n",2))return 0;
        if(!n)s->ended=1;
        else if(!cx_payload(s,wire+offset,n))return 0;
        s->pos=offset+n+2;
    }
    return 1;
}
static inline int cx_complete(const cx_wire_reader *s,size_t got){
    return s->pos && s->pos==got && (s->chunked?s->ended:s->length==s->expected)
        && (!s->events || (s->done && s->event_start==s->length));
}

/* Only a new, unambiguous user/answer pair in the same workspace can settle a
 * lost acknowledgement. Identical prompts in an older turn are not evidence. */
static inline int cx_history_pair(const char *before,const char *after,const char *prompt){
    cx_json old,now;
    cx_json_token *t=calloc(40000,sizeof *t);
    char *text=malloc(CX_NATIVE_RESPONSE_MAX);
    char a[160],b[160],role[32];
    int ok=0;
    if(!t || !text || !cx_json_parse(&old,before,strlen(before),t,20000) ||
       !cx_json_parse(&now,after,strlen(after),t+20000,20000))goto out;
    cx_message_field(&old,0,"workspace_id",a,sizeof a);
    cx_message_field(&now,0,"workspace_id",b,sizeof b);
    if(!*a || strcmp(a,b))goto out;
    size_t x=cx_json_get(&old,0,"messages"), y=cx_json_get(&now,0,"messages");
    if(x>=old.count || y>=now.count || old.tokens[x].type!='[' || now.tokens[y].type!='[')goto out;
    unsigned n=old.tokens[x].children;
    if(now.tokens[y].children!=n+2)goto out;
    if(n){
        cx_message_field(&old,cx_json_child(&old,x,n-1),"context_id",a,sizeof a);
        cx_message_field(&now,cx_json_child(&now,y,n-1),"context_id",b,sizeof b);
        if(!*a || strcmp(a,b))goto out;
    }
    size_t user=cx_json_child(&now,y,n),agent=cx_json_child(&now,y,n+1);
    cx_message_field(&now,user,"role",role,sizeof role);
    cx_message_field(&now,user,"content",text,CX_NATIVE_RESPONSE_MAX);
    if(strcmp(role,"user") || strcmp(text,prompt))goto out;
    cx_message_field(&now,agent,"role",role,sizeof role);
    cx_message_field(&now,agent,"content",text,CX_NATIVE_RESPONSE_MAX);
    cx_message_field(&now,user,"context_id",a,sizeof a);
    cx_message_field(&now,agent,"context_id",b,sizeof b);
    ok=!strcmp(role,"agent") && *text && *a && *b && strcmp(a,b);
out:
    free(text);free(t);return ok;
}

#pragma once
#include <ctype.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

/* Small bounded JSON reader. Tokens refer to the original response buffer and
 * never allocate based on untrusted lengths. Decoding is used only for text. */
typedef struct { size_t start,end,next; unsigned children; char type; } cx_json_token;
typedef struct { const char *data; size_t length,count,capacity; cx_json_token *tokens; } cx_json;

static inline int cx_json_space(cx_json *j,size_t *p) {
    while (*p<j->length && (j->data[*p]==' '||j->data[*p]=='\n'||j->data[*p]=='\r'||j->data[*p]=='\t')) ++*p;
    return 1;
}
static inline int cx_json_utf8(char *out,size_t cap,size_t *n,uint32_t cp) {
    unsigned char b[4]; size_t k;
    if (cp<=0x7f) b[0]=(unsigned char)cp,k=1;
    else if (cp<=0x7ff) b[0]=0xc0|(cp>>6),b[1]=0x80|(cp&63),k=2;
    else if (cp<=0xffff && !(cp>=0xd800&&cp<=0xdfff)) b[0]=0xe0|(cp>>12),b[1]=0x80|((cp>>6)&63),b[2]=0x80|(cp&63),k=3;
    else if (cp<=0x10ffff) b[0]=0xf0|(cp>>18),b[1]=0x80|((cp>>12)&63),b[2]=0x80|((cp>>6)&63),b[3]=0x80|(cp&63),k=4;
    else return 0;
    if (*n+k>=cap) return 0;
    memcpy(out+*n,b,k); *n+=k; return 1;
}
static inline int cx_json_hex4(cx_json *j,size_t *p,uint32_t *v) {
    if (*p+4>j->length) return 0;
    *v=0;
    for (int i=0;i<4;i++) { char c=j->data[(*p)++]; unsigned d;
        if(c>='0'&&c<='9')d=c-'0'; else if(c>='a'&&c<='f')d=c-'a'+10; else if(c>='A'&&c<='F')d=c-'A'+10; else return 0;
        *v=(*v<<4)|d;
    } return 1;
}
static inline int cx_json_string_end(cx_json *j,size_t *p) {
    if (*p>=j->length||j->data[*p]!='"') return 0;
    ++*p;
    while (*p<j->length) { unsigned char c=j->data[(*p)++];
        if(c=='"') return 1;
        if(c<0x20) return 0;
        if(c>=0x80) {
            unsigned need=(c>=0xc2&&c<=0xdf)?1:(c>=0xe0&&c<=0xef)?2:(c>=0xf0&&c<=0xf4)?3:0;
            if(!need||*p+need>j->length) return 0;
            unsigned char first=(unsigned char)j->data[*p];
            if((c==0xe0&&first<0xa0)||(c==0xed&&first>=0xa0)||(c==0xf0&&first<0x90)||(c==0xf4&&first>=0x90)) return 0;
            for(unsigned i=0;i<need;i++) if(((unsigned char)j->data[(*p)++]&0xc0)!=0x80) return 0;
        }
        if(c=='\\') { if(*p>=j->length) return 0; char e=j->data[(*p)++];
            if(strchr("\\\"/bfnrt",e)) continue;
            if(e!='u') return 0;
            uint32_t cp;
            if(!cx_json_hex4(j,p,&cp)) return 0;
            if(cp>=0xd800&&cp<=0xdbff) { uint32_t low; if(*p+2>j->length||j->data[*p]!='\\'||j->data[*p+1]!='u') return 0; *p+=2;
                if(!cx_json_hex4(j,p,&low)||low<0xdc00||low>0xdfff) return 0; }
            else if(cp>=0xdc00&&cp<=0xdfff) return 0;
        }
    } return 0;
}
static inline int cx_json_value(cx_json *j,size_t *p,unsigned depth,size_t *index) {
    if(depth>32||j->count>=j->capacity||j->count>=100000) return 0;
    cx_json_space(j,p);
    if(*p>=j->length) return 0;
    size_t id=j->count++; cx_json_token *t=&j->tokens[id]; t->start=*p;t->children=0;t->type=0;
    char c=j->data[*p];
    if(c=='{'||c=='[') { t->type=c; ++*p; cx_json_space(j,p); char close=c=='{'?'}':']';
        if(*p<j->length&&j->data[*p]==close) ++*p;
        else for (;;) {
            if(c=='{') {
                if(j->count>=j->capacity) return 0;
                size_t key=j->count++; cx_json_token *kt=&j->tokens[key];
                kt->start=*p; kt->type='s'; kt->children=0;
                if(!cx_json_string_end(j,p)) return 0;
                kt=&j->tokens[key]; kt->end=*p; kt->next=j->count;
                t=&j->tokens[id]; t->children++;
                cx_json_space(j,p); if(*p>=j->length||j->data[(*p)++]!=':') return 0;
            }
            size_t child; if(!cx_json_value(j,p,depth+1,&child)) return 0; t=&j->tokens[id]; t->children++;
            cx_json_space(j,p); if(*p>=j->length) return 0; if(j->data[*p]==close) { ++*p; break; }
            if(j->data[(*p)++]!=',') return 0;
            cx_json_space(j,p);
        }
    } else if(c=='"') { t->type='s'; if(!cx_json_string_end(j,p)) return 0; }
    else { size_t s=*p; while(*p<j->length&&!strchr(",]} \r\n\t",j->data[*p])) ++*p;
        if(*p==s) return 0;
        const char *v=j->data+s; size_t n=*p-s;
        if((n==4&&!memcmp(v,"true",4))||(n==5&&!memcmp(v,"false",5))) t->type='b';
        else if(n==4&&!memcmp(v,"null",4)) t->type='0';
        else {
            size_t q=0; if(q<n&&v[q]=='-') q++;
            if(q>=n) return 0;
            if(v[q]=='0') q++;
            else if(v[q]>='1'&&v[q]<='9') { while(q<n&&isdigit((unsigned char)v[q]))q++; }
            else return 0;
            if(q<n&&v[q]=='.') { q++; size_t start=q; while(q<n&&isdigit((unsigned char)v[q]))q++; if(q==start)return 0; }
            if(q<n&&(v[q]=='e'||v[q]=='E')) { q++; if(q<n&&(v[q]=='+'||v[q]=='-'))q++; size_t start=q; while(q<n&&isdigit((unsigned char)v[q]))q++; if(q==start)return 0; }
            if(q!=n) return 0;
            t->type='n';
        }
    }
    t=&j->tokens[id]; t->end=*p; t->next=j->count; *index=id; return 1;
}
static inline int cx_json_parse(cx_json *j,const char *data,size_t length,cx_json_token *tokens,size_t capacity) {
    *j=(cx_json){data,length,0,capacity,tokens}; if(!data||!tokens||!capacity||length>8*1024*1024) return 0;
    size_t p=0,id; if(!cx_json_value(j,&p,0,&id)) return 0; cx_json_space(j,&p);
    return p==length && j->count<=capacity;
}
static inline size_t cx_json_child(cx_json *j,size_t parent,unsigned wanted) {
    if(parent>=j->count) return SIZE_MAX;
    size_t at=parent+1;
    for(unsigned i=0;i<wanted&&at<j->tokens[parent].next;i++) at=j->tokens[at].next;
    return at<j->tokens[parent].next?at:SIZE_MAX;
}
static inline int cx_json_key_equal(cx_json *j,size_t token,const char *key) {
    if(token>=j->count||j->tokens[token].type!='s') return 0;
    size_t p=j->tokens[token].start+1,n=0; char decoded[256];
    while(p+1<j->tokens[token].end) { unsigned char c=j->data[p++]; if(c=='\\') { char e=j->data[p++];
        if(e=='u') { uint32_t cp; if(!cx_json_hex4(j,&p,&cp)||!cx_json_utf8(decoded,sizeof decoded,&n,cp)) return 0; continue; }
        c=e=='b'?'\b':e=='f'?'\f':e=='n'?'\n':e=='r'?'\r':e=='t'?'\t':e;
    } if(n+1>=sizeof decoded) return 0; decoded[n++]=(char)c; }
    return strlen(key)==n&&!memcmp(decoded,key,n);
}
static inline size_t cx_json_get(cx_json *j,size_t object,const char *key) {
    if(object>=j->count||j->tokens[object].type!='{') return SIZE_MAX;
    size_t at=object+1; unsigned pairs=j->tokens[object].children/2;
    for(unsigned i=0;i<pairs&&at<j->tokens[object].next;i++) { size_t value=j->tokens[at].next; if(value>=j->tokens[object].next) return SIZE_MAX;
        if(cx_json_key_equal(j,at,key)) return value;
        at=j->tokens[value].next; }
    return SIZE_MAX;
}
static inline int cx_json_text(cx_json *j,size_t token,char *out,size_t cap) {
    if(token>=j->count||j->tokens[token].type!='s'||!cap) return 0;
    size_t p=j->tokens[token].start+1,n=0;
    while(p+1<j->tokens[token].end) { unsigned char c=j->data[p++]; if(c=='\\') { char e=j->data[p++];
        if(e=='u') { uint32_t cp; if(!cx_json_hex4(j,&p,&cp)) return 0;
            if(cp>=0xd800&&cp<=0xdbff) { uint32_t lo; p+=2; if(!cx_json_hex4(j,&p,&lo)) return 0; cp=0x10000+((cp-0xd800)<<10)+(lo-0xdc00); }
            if(!cx_json_utf8(out,cap,&n,cp)) return 0;
            continue; }
        c=e=='b'?'\b':e=='f'?'\f':e=='n'?'\n':e=='r'?'\r':e=='t'?'\t':e;
    } if(n+1>=cap) return 0; out[n++]=(char)c; }
    out[n]=0; return 1;
}

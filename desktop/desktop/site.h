#pragma once
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* The configured origin is not a URL template. Only canonical DNS or IPv4
 * and an optional non-default port enter the native HTTPS client. */
static char origin[280], landing[320], site_pin[65], site_host[254];
static unsigned site_port;

static bool ipv4_address(const char *s) {
    unsigned parts=0;
    while (*s) {
        const char *start=s;
        unsigned v=0;
        while (*s>='0' && *s<='9') {
            v=v*10+(*s++-'0');
            if (v>255 || s-start>3) return false;
        }
        if (start==s || (*start=='0' && s-start>1)) return false;
        parts++;
        if (!*s) return parts==4;
        if (*s++!='.') return false;
    }
    return false;
}

static bool parse_site(const char *value, bool apply) {
    unsigned selected_port=443;
    if (!value || strncmp(value,"https://",8)) return false;
    char address[sizeof origin];
    const char *pin=strchr(value,'#');
    size_t size=pin?(size_t)(pin-value):strlen(value);
    if (size>=sizeof address) return false;
    if (pin && (strncmp(pin,"#sha256=",8) || strlen(pin+8)!=64 ||
                strspn(pin+8,"0123456789abcdef")!=64)) return false;
    memcpy(address,value,size);
    address[size]=0;
    value=address;
    const char *host=value+8, *end=strchr(host,':');
    if (!end) end=host+strlen(host);
    if (end==host || end-host>253) return false;
    unsigned n=0;
    for (const char *p=host; p<end; ++p) {
        if (*p=='.') {
            if (!n || p[-1]=='-') return false;
            n=0;
            continue;
        }
        if (!((*p>='a' && *p<='z') || (*p>='0' && *p<='9') || (*p=='-' && n))) return false;
        if (++n>63) return false;
    }
    if (!n || end[-1]=='-') return false;
    char hostname[254];
    memcpy(hostname,host,end-host);
    hostname[end-host]=0;
    if ((pin || strspn(hostname,".0123456789")==strlen(hostname)) && !ipv4_address(hostname)) return false;
    if (*end) {
        const char *p=end+1;
        if (*p<'1' || *p>'9' || strlen(p)>5) return false;
        unsigned port=0;
        for (; *p; ++p) {
            if (*p<'0'||*p>'9') return false;
            port=10*port+(*p-'0');
        }
        if (port==443 || port>65535) return false;
        selected_port=port;
    }
    if (!apply) return true;
    site_port=selected_port;
    strcpy(site_host,hostname);
    strcpy(site_pin,pin ? pin+8 : "");
    strcpy(origin,value);
#ifdef COMMUNITY_PORTAL
    snprintf(landing,sizeof landing,"%s/portal/login",origin);
#else
    snprintf(landing,sizeof landing,"%s/desktop/connect?protocol=1",origin);
#endif
    return true;
}

static bool configure_site(const char *value) { return parse_site(value,true); }

/* Validate edits separately. Never change the active WebView's origin or trust. */
static inline bool connection_value(char out[360],const char *url,const char *pin) {
    if (!url || !pin || strchr(url,'#')) return false;
    int n=snprintf(out,360,"%s%s%s",url,*pin?"#sha256=":"",pin);
    return n>0 && n<360 && parse_site(out,false);
}

#ifndef CX_NATIVE_DESKTOP
static bool employee_page(const char *url) {
    size_t n=strlen(origin);
    if (!url || !n || strncmp(url,origin,n) || url[n]!='/') return false;
    const char *path=url+n;
    if (!strcmp(url,landing)) return true;
#ifdef COMMUNITY_PORTAL
    return !strcmp(path,"/portal/chat");
#else
    const char *pages[]={"/portal","/portal/login","/portal/chat","/login"};
    size_t length=strcspn(path,"?#");
    for (size_t i=0;i<sizeof pages/sizeof *pages;++i)
        if (strlen(pages[i])==length && !memcmp(path,pages[i],length)) return true;
    /* Dashboard is a client-side application. Permit its canonical entry and
     * nested history routes while keeping the origin and path boundary fixed. */
    if ((length==4 && !memcmp(path,"/app",4)) ||
        (length>5 && !memcmp(path,"/app/",5))) return true;
    return false;
#endif
}
#endif

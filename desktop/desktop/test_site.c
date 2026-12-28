#include <assert.h>
#include "site.h"

int main(void) {
    const char *pinned="https://10.10.10.221:8443#sha256=0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
    assert(configure_site(pinned));
    assert(site_port==8443 && !strcmp(site_host,"10.10.10.221") && strlen(site_pin)==64);
    assert(!strstr(landing,"sha256") && !strstr(landing,"#"));
    assert(!configure_site("https://10.10.10.221#sha256=bad"));
    assert(!configure_site("https://127.1"));
    assert(!configure_site("https://010.0.1.1"));
    assert(!configure_site("https://10.10.10.256"));
    const char *bad[] = {NULL, "", "http://intranet", "https://", "https://-site",
        "https://site.", "https://site/path", "https://site?x", "https://user@site",
        "https://example.com:0", "https://example.com:65536", "https://site:443",
        "https://site:22a", "https://site\\@other", "https://site\n"};
    for (unsigned i=0;i<sizeof bad/sizeof *bad;i++) assert(!configure_site(bad[i]));
    assert(configure_site("https://intranet.example:8443"));
    assert(!site_pin[0]);
    assert(employee_page(landing));
    char edited[360];
    assert(connection_value(edited,"https://other.example",""));
    assert(!strcmp(edited,"https://other.example"));
    assert(!connection_value(edited,"http://other.example",""));
    assert(!connection_value(edited,"https://other.example/portal",""));
    assert(!connection_value(edited,pinned,""));
    assert(!connection_value(edited,"https://other.example",strchr(pinned,'=')+1));
    assert(connection_value(edited,"https://192.0.2.8:8443",strchr(pinned,'=')+1));
    assert(!strcmp(origin,"https://intranet.example:8443") && !*site_pin && site_port==8443);
#ifdef COMMUNITY_PORTAL
    assert(!strcmp(landing,"https://intranet.example:8443/portal/login"));
    assert(!employee_page("https://intranet.example:8443/portal/login?desktop=1"));
    assert(!employee_page("https://intranet.example:8443/desktop/connect?protocol=1"));
    assert(!employee_page("https://intranet.example:8443/portal/chat?desktop=1"));
#endif
    assert(employee_page("https://intranet.example:8443/portal/chat"));
    assert(!employee_page("https://intranet.example:8443/desktop/connect?protocol=2"));
    assert(!employee_page("https://intranet.example:8443/desktop/channels?thread=7"));
    assert(employee_page("https://intranet.example:8443/app"));
    assert(employee_page("https://intranet.example:8443/app/monitor"));
    assert(!employee_page("https://intranet.example:8443/portal/../app"));
    assert(!employee_page("https://intranet.example:8443/portal%2f..%2fapp"));
    assert(!employee_page("https://intranet.example:8443@other/portal"));
    assert(!employee_page("https://intranet.example/portal"));
    assert(!employee_page("file:///portal"));
    assert(!employee_page("javascript:alert(1)"));
    return 0;
}

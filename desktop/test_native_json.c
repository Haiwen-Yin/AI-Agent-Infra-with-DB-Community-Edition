#include <assert.h>
#include "native_json.h"
int main(void) {
    const char *s="{\"name\":\"Agent \\u96ea\",\"items\":[{\"id\":\"one\"},true,null,7]}";
    cx_json_token tokens[64]; cx_json j;
    assert(cx_json_parse(&j,s,strlen(s),tokens,64));
    size_t name=cx_json_get(&j,0,"name"), items=cx_json_get(&j,0,"items");
    char text[64]; assert(cx_json_text(&j,name,text,sizeof text));
    assert(!strcmp(text,"Agent 雪")); assert(j.tokens[items].children==4);
    size_t first=cx_json_child(&j,items,0); assert(cx_json_text(&j,cx_json_get(&j,first,"id"),text,sizeof text));
    assert(!strcmp(text,"one"));
    const char *bad[]={"{\"x\":]}","{\"x\":\"\\uD800\"}","[1,]","true false"};
    for(unsigned i=0;i<sizeof bad/sizeof *bad;i++) assert(!cx_json_parse(&j,bad[i],strlen(bad[i]),tokens,64));
    assert(!cx_json_parse(&j,s,strlen(s),tokens,2));
    return 0;
}

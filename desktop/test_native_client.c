#include <assert.h>
#include "native_client.h"
static int mock(cx_native_client *c,const char *method,const char *path,const char *body,cx_native_response *r) {
    (void)c;
    if(!strcmp(path,"/portal/api/login")) {
        assert(!strcmp(method,"POST")); assert(strstr(body,"\"username\":\"alice\""));
        assert(strstr(body,"p\\\"a\\\\ss"));
        strcpy(r->set_cookie,"cx_portal_session=fixture; Path=/; Secure; HttpOnly");
        strcpy(r->body,"{\"success\":true,\"principal_id\":\"p1\",\"csrf_token\":\"fixture-csrf\",\"mfa_setup_required\":false}");r->status=200;return 1;
    }
    if(!strcmp(method,"POST") && strcmp(path,"/portal/api/chat/send"))assert(!strcmp(path,c->mfa_setup?"/portal/api/auth/logout":"/portal/api/agent/release"));
    assert(!strcmp(method,"GET")||!strcmp(method,"POST"));
    strcpy(r->body,"{\"ok\":true}");r->status=200;return 1;
}
static int count;
static int read_calls;
static int read_transport(cx_native_client *c,const char *method,const char *path,const char *body,cx_native_response *r){
    assert(c->authenticated && !strcmp(method,"POST"));
    if(read_calls<2){
        assert(!strcmp(path,"/portal/api/desktop/channel-reads"));
        if(!read_calls)strcpy(r->body,"{\"ch\":{\"reader\":\"scope\"}}");
        else {
            assert(strstr(body,"\"message_ids\":[\"m1\"]"));
            assert(strstr(body,"\"reader\":\"scope\""));
        }
    }else assert(!strcmp(path,"/portal/api/desktop/agents/ag/turns/ex1/read"));
    read_calls++;r->status=200;return 1;
}
static void check_reads(cx_native_client *c){
    const char *page="{\"items\":[{\"message_id\":\"m1\",\"body_text\":\"visible\"},"
        "{\"message_id\":\"m2\",\"principal_id\":\"p1\",\"body_text\":\"own\"},"
        "{\"execution_id\":\"ex1\",\"unread\":true,\"status\":\"COMPLETED\"},"
        "{\"execution_id\":\"ex2\",\"unread\":false,\"status\":\"COMPLETED\"},"
        "{\"execution_id\":\"ex3\",\"unread\":true,\"status\":\"PENDING\"}]}";
    cx_json j;cx_json_token tokens[80];
    assert(cx_json_parse(&j,page,strlen(page),tokens,80));
    cx_ack_history(c,read_transport,"portal","ch",&j);
    cx_ack_history(c,read_transport,"agent","../",&j);
    assert(read_calls==0);
    cx_ack_history(c,read_transport,"channel","ch",&j);
    cx_ack_history(c,read_transport,"agent","ag",&j);
    assert(read_calls==3);
}
static void check_sender(cx_json *json,size_t row,int kind,int mine,int agent,const char *name,const char *time,const char *body){
    (void)json;(void)row;
    if(count==0)assert((kind==0||kind==1||kind==2)&&mine&&!agent&&!strcmp(name,"alice")&&!strcmp(body,"hello"));
    if(count==1)assert((kind==0||kind==1||kind==2)&&!mine&&agent&&!strcmp(name,"小助手")&&!strcmp(body,"你好"));
    if(count==2)assert(kind==1&&!mine&&!agent&&!strcmp(name,"Bob")&&!strcmp(time,"12:00")&&!strcmp(body,"hi"));
    count++;
}
static void check_history(cx_native_client *c,const char *type,const char *json,int expected){
    cx_json_token tokens[128];cx_json j;
    static char body[CX_NATIVE_RESPONSE_MAX];
    char conversation[65]={0};
    count=0;
    assert(cx_json_parse(&j,json,strlen(json),tokens,128));
    assert(cx_messages(j,c,type,"小助手",conversation,body,check_sender));
    assert(count==expected);
    if(!strcmp(type,"agent"))assert(!strcmp(conversation,"chat1"));
}
int main(void) {
    assert(cx_show_citations("KNOWLEDGE_GROUNDED") && cx_show_citations("MIXED_SOURCES"));
    assert(cx_show_citations("KNOWLEDGE_EXTRACTS") && !cx_show_citations("MODEL_SUPPLEMENT"));
    assert(!cx_show_citations("INSUFFICIENT_KNOWLEDGE") && !cx_show_citations(""));
    cx_native_client c={0}; cx_native_response r={0}; char error[256]={0};
    cx_json_token tokens[4]; cx_json parsed; assert(cx_json_parse(&parsed,"[]",2,tokens,4));
    assert(cx_json_child(&parsed,0,0)==SIZE_MAX);
    assert(!cx_native_get(&c,mock,"/portal/api/desktop/channels",&r));
    assert(cx_native_login(&c,mock,"alice","p\"a\\ss","",error,sizeof error));
    assert(c.authenticated&&!c.mfa_setup&&!strcmp(c.csrf,"fixture-csrf"));
    check_reads(&c);
    check_history(&c,"portal","{\"expert\":{\"name\":\"小助手\"},\"messages\":[{\"role\":\"user\",\"content\":\"hello\"},{\"role\":\"agent\",\"content\":\"你好\"}]}",2);
    check_history(&c,"agent","{\"conversation\":\"chat1\",\"items\":[{\"body\":\"hello\",\"reply\":\"你好\"}]}",2);
    check_history(&c,"channel","{\"items\":[{\"principal_id\":\"p1\",\"body_text\":\"hello\"},"
        "{\"sender_principal_type\":\"AGENT\",\"sender_display_name\":\"小助手\",\"body_text\":\"你好\"},"
        "{\"sender_principal_type\":\"HUMAN\",\"sender_display_name\":\"Bob\",\"created_at\":\"12:00\",\"body_text\":\"hi\"}]}",3);
    check_history(&c,"channel","{\"items\":[]}",0);
    assert(strstr(c.cookie,"cx_portal_session=fixture"));
    assert(cx_native_get(&c,mock,"/portal/api/desktop/channels",&r));
    assert(cx_native_post(&c,mock,"/portal/api/chat/send","{\"message\":\"native\",\"stream\":false}",&r));
    assert(!cx_native_get(&c,mock,"/app/api/private",&r));
    assert(!cx_native_get(&c,mock,"https://evil.example/portal/api/desktop/channels",&r));
    assert(!cx_native_post(&c,mock,"/portal/api/desktop/../login","{}",&r));
    assert(cx_native_get(&c,mock,"/portal/api/desktop/channels",&r));
    assert(cx_native_logout(&c,mock)); assert(!c.authenticated&&!c.cookie[0]&&!c.csrf[0]);
    c.authenticated=c.mfa_setup=1;
    assert(cx_native_logout(&c,mock) && !c.mfa_setup && !c.authenticated);
    return 0;
}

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
    assert(!strcmp(method,"GET")||!strcmp(method,"POST"));
    strcpy(r->body,"{\"ok\":true}");r->status=200;return 1;
}
static int count;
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
    cx_native_client c={0}; cx_native_response r={0}; char error[128]={0};
    cx_json_token tokens[4]; cx_json parsed; assert(cx_json_parse(&parsed,"[]",2,tokens,4));
    assert(cx_json_child(&parsed,0,0)==SIZE_MAX);
    assert(!cx_native_get(&c,mock,"/portal/api/desktop/channels",&r));
    assert(cx_native_login(&c,mock,"alice","p\"a\\ss","",error,sizeof error));
    assert(c.authenticated&&!c.mfa_setup&&!strcmp(c.csrf,"fixture-csrf"));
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
    return 0;
}

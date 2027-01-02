#include "site.h"
#include "windows_stream.h"
#include <dlfcn.h>
#include <strings.h>
#include <unistd.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <time.h>

/* GTK and GIO are resolved at runtime so the standalone binary has no
 * development-library or browser-engine link dependency. */
#define GTK(F) \
 F(void,gtk_widget_grab_focus,(void*)) F(void,gtk_text_buffer_get_bounds,(void*,void*,void*)) \
 F(char*,gtk_text_buffer_get_text,(void*,const void*,const void*,int)) F(void,gtk_text_buffer_insert_at_cursor,(void*,const char*,int)) \
 F(int,gdk_event_get_keyval,(void*,unsigned*)) F(int,gdk_event_get_state,(void*,unsigned*)) \
 F(int,gtk_text_view_im_context_filter_keypress,(void*,void*)) F(void,gtk_text_view_set_accepts_tab,(void*,int)) \
 F(int,gtk_init_check,(int*,char***)) F(void*,gtk_window_new,(int)) \
 F(void,gtk_window_set_title,(void*,const char*)) F(void,gtk_window_set_default_size,(void*,int,int)) \
 F(void,gtk_container_add,(void*,void*)) F(void,gtk_container_set_border_width,(void*,unsigned)) \
 F(void*,gtk_box_new,(int,int)) F(void,gtk_box_pack_start,(void*,void*,int,int,unsigned)) \
 F(void*,gtk_button_new_with_label,(const char*)) F(void*,gtk_entry_new,(void)) F(void*,gtk_image_new_from_pixbuf,(void*)) \
 F(void*,gdk_pixbuf_new_from_file_at_scale,(const char*,int,int,int,void*)) F(void*,gtk_css_provider_new,(void)) F(char*,g_uuid_string_random,(void)) F(void,g_free,(void*)) \
 F(int,gtk_css_provider_load_from_data,(void*,const char*,long,void*)) F(void*,gdk_screen_get_default,(void)) \
 F(void,gtk_style_context_add_provider_for_screen,(void*,void*,unsigned)) F(void,gtk_widget_set_name,(void*,const char*)) \
 F(void,gtk_label_set_line_wrap,(void*,int)) \
 F(void,gtk_entry_set_text,(void*,const char*)) F(void,gtk_entry_set_placeholder_text,(void*,const char*)) \
 F(void,gtk_entry_set_visibility,(void*,int)) F(void,gtk_entry_set_width_chars,(void*,int)) F(const char*,gtk_entry_get_text,(void*)) \
 F(void*,gtk_label_new,(const char*)) F(void,gtk_label_set_text,(void*,const char*)) \
 F(void,gtk_label_set_xalign,(void*,float)) F(void*,gtk_text_view_new,(void)) \
 F(void*,gtk_text_view_get_buffer,(void*)) F(void,gtk_text_buffer_set_text,(void*,const char*,int)) \
 F(void*,gtk_scrolled_window_new,(void*,void*)) F(void,gtk_widget_set_size_request,(void*,int,int)) \
 F(void,gtk_widget_set_sensitive,(void*,int)) F(void,gtk_widget_show_all,(void*)) \
 F(void,gtk_widget_hide,(void*)) F(int,gtk_widget_get_visible,(void*)) \
 F(void,gtk_button_set_label,(void*,const char*)) F(const char*,gtk_button_get_label,(void*)) F(void,gtk_widget_show,(void*)) F(void,gtk_widget_destroy,(void*)) \
 F(void*,gtk_text_buffer_get_insert,(void*)) F(void,gtk_text_buffer_place_cursor,(void*,const void*)) \
 F(void,gtk_text_view_scroll_mark_onscreen,(void*,void*)) \
 F(void,gtk_text_view_set_editable,(void*,int)) F(void,gtk_text_view_set_wrap_mode,(void*,int)) \
 F(void,gtk_text_buffer_get_end_iter,(void*,void*)) F(void*,gtk_text_buffer_create_tag,(void*,const char*,const char*,...)) \
 F(void,gtk_text_buffer_insert_with_tags_by_name,(void*,void*,const char*,int,const char*,...)) \
 F(void*,gtk_text_buffer_create_child_anchor,(void*,void*)) F(void,gtk_text_view_add_child_at_anchor,(void*,void*,void*)) \
 F(void*,gtk_dialog_new_with_buttons,(const char*,void*,int,const char*,...)) F(int,gtk_dialog_run,(void*)) \
 F(void*,gtk_dialog_get_content_area,(void*)) F(void,gtk_container_foreach,(void*,void(*)(void*,void*),void*)) \
 F(void,gtk_main,(void)) F(void,gtk_main_quit,(void))
#define GIO(F) \
 F(void*,g_socket_client_new,(void)) F(void,g_socket_client_set_timeout,(void*,unsigned)) \
 F(void,g_socket_client_set_enable_proxy,(void*,int)) \
 F(void*,g_socket_client_connect_to_host,(void*,const char*,unsigned short,void*,void*)) \
 F(void*,g_network_address_new,(const char*,unsigned short)) \
 F(void*,g_tls_client_connection_new,(void*,void*,void*)) F(int,g_tls_connection_handshake,(void*,void*,void*)) \
 F(void*,g_tls_connection_get_peer_certificate,(void*)) F(unsigned,g_tls_certificate_verify,(void*,void*,void*)) \
 F(void*,g_io_stream_get_input_stream,(void*)) F(void*,g_io_stream_get_output_stream,(void*)) \
 F(long,g_input_stream_read,(void*,void*,size_t,void*,void*)) \
 F(int,g_output_stream_write_all,(void*,const void*,size_t,size_t*,void*,void*)) \
 F(int,g_output_stream_flush,(void*,void*,void*)) F(int,g_app_info_launch_default_for_uri,(const char*,void*,void*))
#define GOBJECT(F) \
 F(void,g_object_get,(void*,const char*,...)) F(unsigned long,g_signal_connect_data,(void*,const char*,void(*)(void),void*,void(*)(void*,void*),int)) \
 F(void,g_object_unref,(void*))
#define GLIB(F) \
 F(const char*,g_get_user_config_dir,(void)) F(int,g_mkdir_with_parents,(const char*,int)) \
 F(char*,g_compute_checksum_for_data,(int,const unsigned char*,size_t)) F(void,g_byte_array_unref,(void*)) \
 F(void,g_free,(void*)) F(int,g_file_set_contents,(const char*,const char*,long,void*)) \
 F(void*,g_thread_new,(const char*,void*(*)(void*),void*)) F(void,g_thread_unref,(void*)) \
 F(void,g_usleep,(unsigned long)) F(unsigned,g_timeout_add,(unsigned,int(*)(void*),void*)) \
 F(unsigned,g_idle_add,(int(*)(void*),void*))
#define DECLARE(ret,name,args) static ret (*name) args;
GTK(DECLARE)
GIO(DECLARE)
GOBJECT(DECLARE)
GLIB(DECLARE)
#undef DECLARE
#define SIGNAL(o,n,f) g_signal_connect_data(o,n,(void(*)(void))f,NULL,NULL,0)
#define SIGNAL_DATA(o,n,f,d) g_signal_connect_data(o,n,(void(*)(void))f,d,NULL,0)
static cx_native_client app;
static void *window_ref,*login_panel,*app_panel,*user_entry,*pass_entry,*mfa_entry,*mfa_confirm_entry,*confirm_mfa_button,*composer,*transcript_buffer,*status_label,*sidebar,*site_entry,*pin_entry,*login_button,*site_panel,*settings_button;
static int english_ui;
static char settings_path[4096],target_type[16]="portal",target_id[256]="",conversation[65]="",mfa_factor[128]="";
#ifndef CX_MARK
#define CX_MARK "chuanxu-mark.svg"
#endif
static int login_busy,send_busy;
static void *view,*toolbar,*send,*side_scroll;
static char current_agent[256]="Agent";
static const char *brand_asset(void) {
    static char path[4096];
    ssize_t n=readlink("/proc/self/exe",path,sizeof path-1);
    if(n<=0 || (size_t)n>=sizeof path-1) return CX_MARK;
    path[n]=0;
    char *slash=strrchr(path,'/');
    if(!slash) return CX_MARK;
    if((size_t)(slash-path)+1+sizeof CX_MARK>sizeof path)return CX_MARK;
    strcpy(slash+1,CX_MARK);
    return path;
}
typedef struct { char username[256],password[1024],mfa[128],error[256]; int success; } login_job;

static int certificate_pin(void *cert) {
    struct { unsigned char *data; unsigned len; } *der=NULL;
    g_object_get(cert,"certificate",&der,NULL); if(!der)return 0;
    char *hash=g_compute_checksum_for_data(2,der->data,der->len);
    int ok=hash&&!strcmp(hash,app.pin); g_free(hash); g_byte_array_unref(der); return ok;
}
static int allow_pinned_self_signed(void *tls,void *cert,unsigned errors,void *data) {
    (void)tls;(void)data; return errors==1&&certificate_pin(cert);
}
static int append(char *out,size_t cap,size_t *used,const char *s,size_t n) {
    if(*used+n>=cap)return 0;
    memcpy(out+*used,s,n);*used+=n;out[*used]=0;return 1;
}
static char instance[40];
static void emit_part(const char *text);
static int native_http(cx_native_client *c,const char *method,const char *path,const char *body,cx_native_response *response) {
    if(!c||!method||!path||path[0]!='/'||strchr(path,'\r')||strchr(path,'\n')||strstr(path,".."))return 0;
    int chat=!strcmp(path,"/portal/api/chat/send");
    int long_post=!strcmp(method,"POST") && (chat || strstr(path,"/turns") || strstr(path,"/messages"));
    void *client=g_socket_client_new();g_socket_client_set_timeout(client,long_post?195:30);g_socket_client_set_enable_proxy(client,0);
    void *stream=g_socket_client_connect_to_host(client,c->host,(unsigned short)c->port,NULL,NULL);
    void *identity=g_network_address_new(c->host,(unsigned short)c->port);void *tls=stream?g_tls_client_connection_new(stream,identity,NULL):NULL;
    int ok=0,stage=1; void *wire=NULL; size_t wire_cap=CX_NATIVE_RESPONSE_MAX+65536,wire_len=0;
    if(!tls)goto done;stage=2;
    if(c->pin[0])SIGNAL(tls,"accept-certificate",allow_pinned_self_signed);
    if(!g_tls_connection_handshake(tls,NULL,NULL))goto done;stage=3;
    void *cert=g_tls_connection_get_peer_certificate(tls);
    unsigned flags=cert?g_tls_certificate_verify(cert,identity,NULL):~0u;
    if(!cert||(c->pin[0]&&(!certificate_pin(cert)||(flags&~1u)))||(!c->pin[0]&&flags))goto done;stage=4;
    size_t body_len=body?strlen(body):0; char head[8192];
    int hn=snprintf(head,sizeof head,"%s %s HTTP/1.1\r\nHost: %s:%u\r\nConnection: close\r\nAccept: application/json\r\nUser-Agent: Chuanxu-Native-Desktop/5.1.6\r\n",method,path,c->host,c->port);
    if(hn<0||(size_t)hn>=sizeof head)goto done;
    size_t used=(size_t)hn;
    if(!strncmp(path,"/portal/api/",12)){
        hn=snprintf(head+used,sizeof head-used,"X-CX-Client-Instance: %s\r\nX-CX-Page-Instance: %s\r\n",instance,instance);
        if(hn<0 || (size_t)hn>=sizeof head-used)goto done;
        used+=(size_t)hn;
    }
    static const char content_type[]="Content-Type: application/json\r\n";
    if(body&&!append(head,sizeof head,&used,content_type,sizeof content_type-1))goto done;
    if(c->cookie[0]) { if(!append(head,sizeof head,&used,"Cookie: ",8)||!append(head,sizeof head,&used,c->cookie,strlen(c->cookie))||!append(head,sizeof head,&used,"\r\n",2))goto done; }
    if(c->csrf[0]) { static const char csrf_header[]="X-CSRF-Token: ";
        if(!append(head,sizeof head,&used,csrf_header,sizeof csrf_header-1)||!append(head,sizeof head,&used,c->csrf,strlen(c->csrf))||!append(head,sizeof head,&used,"\r\n",2))goto done; }
    hn=snprintf(head+used,sizeof head-used,"Content-Length: %zu\r\n\r\n",body_len);if(hn<0||(size_t)hn>=sizeof head-used)goto done;used+=(size_t)hn;
    void *output=g_io_stream_get_output_stream(tls); size_t written=0;
    if(!g_output_stream_write_all(output,head,used,&written,NULL,NULL)||written!=used)goto done;
    if(body_len&&(!g_output_stream_write_all(output,body,body_len,&written,NULL,NULL)||written!=body_len))goto done;
    if(!g_output_stream_flush(output,NULL,NULL))goto done;stage=5;
    wire=malloc(wire_cap);if(!wire)goto done;void *input=g_io_stream_get_input_stream(tls);
    cx_wire_reader reader={.response=response,.emit=chat?emit_part:NULL};
    while(wire_len<wire_cap-1){
        long got=g_input_stream_read(input,(char*)wire+wire_len,wire_cap-1-wire_len,NULL,NULL);
        if(got<=0)break;
        wire_len+=(size_t)got;
        ((char*)wire)[wire_len]=0;
        if(!cx_feed(&reader,wire,wire_len))goto done;
        if(cx_complete(&reader,wire_len)){ok=1;break;}
    }
done:
    if(!ok)fprintf(stderr,"Native HTTPS request stopped at stage %d\n",stage);
    free(wire);if(tls)g_object_unref(tls);if(stream)g_object_unref(stream);if(identity)g_object_unref(identity);if(client)g_object_unref(client);return ok;
}

static void set_notice(const char *text);
typedef struct {char id[256],digest[129];} citation;
static citation links[256];
static unsigned link_count;
/* GTK 3 GtkTextIter is opaque. Reserve aligned storage for its public ABI. */
typedef union {max_align_t align; unsigned char storage[128];} text_iter;
static void put(const char *s,int len,const char *style){
    text_iter end;
    gtk_text_buffer_get_end_iter(transcript_buffer,&end);
    gtk_text_buffer_insert_with_tags_by_name(transcript_buffer,&end,s,len,style,NULL);
}
static void markdown(char *s){
    /* Only apply local text tags. Model output never enters a markup parser. */
    while(*s){
        char *next=strchr(s,'\n');
        if(next)*next++=0;
        size_t len=strlen(s);
        if(len && s[len-1]=='\r')s[len-1]=0;
        while(*s==' ')s++;
        const char *style="body";
        size_t h=strspn(s,"#");
        if(h&&h<=6&&s[h]==' '){style="heading";s+=h+1;}
        else if(!strncmp(s,"> ",2)){style="quote";s+=2;}
        else if(!strncmp(s,"- ",2)||!strncmp(s,"* ",2)){put("• ",-1,style);s+=2;}
        while(*s){
            size_t plain=strcspn(s,"*`");
            if(plain){put(s,(int)plain,style);s+=plain;continue;}
            const char *mark=*s=='`'?"`":s[1]=='*'?"**":"*";
            size_t n=strlen(mark);
            char *end=strstr(s+n,mark);
            if(!end||end==s+n){put(s,(int)n,style);s+=n;continue;}
            put(s+n,(int)(end-s-n),h && !strcmp(style,"heading")?style:*s=='`'?"code":n==2?"bold":"italic");
            s=end+n;
        }
        put("\n",-1,"body");
        if(!next)break;
        s=next;
    }
}
static void open_link(void *w,void *data){
    (void)w;
    citation *link=data;
    char path[512];
    snprintf(path,sizeof path,"/portal/api/knowledge/%s%s%s",link->id,*link->digest?"?digest=":"",link->digest);
    cx_native_response r={0};
    cx_json_token *tokens=calloc(4096,sizeof *tokens);
    char *text=malloc(CX_NATIVE_RESPONSE_MAX);
    cx_json j;
    if(text&&tokens&&cx_native_get(&app,native_http,path,&r)&&r.status==200&&
       cx_json_parse(&j,r.body,strlen(r.body),tokens,4096)&&
       cx_json_text(&j,cx_json_get(&j,cx_json_get(&j,0,"item"),"content"),text,CX_NATIVE_RESPONSE_MAX)&&*text){
        void *dialog=gtk_dialog_new_with_buttons((english_ui?"Citation":"知识库引用"),window_ref,3,(english_ui?"Close":"关闭"),-7,NULL);
        void *scroll=gtk_scrolled_window_new(NULL,NULL),*v=gtk_text_view_new();
        gtk_window_set_default_size(dialog,660,440);
        gtk_text_view_set_editable(v,0);gtk_text_view_set_wrap_mode(v,3);
        gtk_text_buffer_set_text(gtk_text_view_get_buffer(v),text,-1);
        gtk_container_add(scroll,v);
        gtk_box_pack_start(gtk_dialog_get_content_area(dialog),scroll,1,1,8);
        gtk_widget_show_all(dialog);gtk_dialog_run(dialog);gtk_widget_destroy(dialog);
    }else set_notice((english_ui?"Citation unavailable":"引用不可用或权限已变更"));
    free(text);free(tokens);
}
static void message(cx_json *j,size_t row,int kind,int mine,int agent,const char *name,const char *stamp,const char *body){
    if(!body || !*body)return;
    char header[800];
    snprintf(header,sizeof header,"%s  ·  %s    %s\n",mine?(english_ui?"Me":"我"):agent?"Agent":(english_ui?"Member":"成员"),name,stamp);
    put(header,-1,mine?"mine":"other");
    char *copy=strdup(body);
    if(copy){markdown(copy);free(copy);}
    if(kind==0&&!mine){
        char source[96];cx_message_field(j,row,"answer_source",source,sizeof source);
        if(*source)put(!strcmp(source,"KNOWLEDGE_GROUNDED")||!strcmp(source,"KNOWLEDGE_EXTRACTS")?(english_ui?"Knowledge match\n":"命中知识库"):
            !strcmp(source,"MODEL_SUPPLEMENT")?(english_ui?"Model answer\n":"未命中知识库"):
            !strcmp(source,"MIXED_SOURCES")?(english_ui?"Mixed sources\n":"命中知识库"):
            !strcmp(source,"INSUFFICIENT_KNOWLEDGE")?(english_ui?"Insufficient knowledge\n":"知识不足"):source,-1,"other");
        size_t items=cx_show_citations(source)?cx_json_get(j,row,"citations"):j->count;
        if(items<j->count&&j->tokens[items].type=='[')for(unsigned k=0;k<j->tokens[items].children&&link_count<256;k++){
            size_t item=cx_json_child(j,items,k);
            citation *link=&links[link_count];char title[512],label[560];
            cx_message_field(j,item,"entity_id",link->id,sizeof link->id);
            cx_message_field(j,item,"digest",link->digest,sizeof link->digest);
            cx_message_field(j,item,"title",title,sizeof title);
            const char *allowed="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_:-";
            if(!*link->id||strspn(link->id,allowed)!=strlen(link->id)||strspn(link->digest,allowed)!=strlen(link->digest))continue;
            snprintf(label,sizeof label,"[%u] %s",k+1,*title?title:link->id);
            text_iter end;gtk_text_buffer_get_end_iter(transcript_buffer,&end);
            void *anchor=gtk_text_buffer_create_child_anchor(transcript_buffer,&end);
            void *btn=gtk_button_new_with_label(label);
            SIGNAL_DATA(btn,"clicked",open_link,link);
            gtk_text_view_add_child_at_anchor(view,btn,anchor);gtk_widget_show(btn);
            link_count++;put("\n",-1,"body");
        }
    }
    put("\n",-1,"body");
}
static int review_needed;

typedef void (*set_caption)(void *,const char *);
static struct caption {void *widget;set_caption apply;const char *zh,*en;} captions[48];
static size_t caption_count;
static size_t fixed_captions;
static void *localize(void *widget,set_caption apply,const char *zh,const char *en){
    if(caption_count<sizeof captions/sizeof captions[0])
        captions[caption_count++]=(struct caption){widget,apply,zh,en};
    apply(widget,english_ui?en:zh);
    return widget;
}
static void send_caption(void){
    gtk_button_set_label(send,review_needed?(english_ui?"Review":"核对"):(english_ui?"Send":"发送"));
}
static void toggle_language(void *button,void *data){
    (void)data;
    english_ui=!english_ui;
    for(size_t i=0;i<caption_count;i++){
        const struct caption *c=&captions[i];
        c->apply(c->widget,english_ui?c->en:c->zh);
    }
    gtk_button_set_label(button,english_ui?"中文":"English");
    send_caption();
}
static void require_history(int pending){
    review_needed=pending;
    send_caption();
    gtk_widget_set_sensitive(side_scroll,!pending);
}
static int history_valid;
static char history[CX_NATIVE_RESPONSE_MAX];
static char incoming[CX_NATIVE_RESPONSE_MAX];
static size_t received,shown;
static unsigned paint_timer;

static void scroll_end(void){
    text_iter end;
    gtk_text_buffer_get_end_iter(transcript_buffer,&end);
    gtk_text_buffer_place_cursor(transcript_buffer,&end);
    gtk_text_view_scroll_mark_onscreen(view,gtk_text_buffer_get_insert(transcript_buffer));
}
static void clear_composer(void){
    gtk_text_buffer_set_text(gtk_text_view_get_buffer(composer),"",0);
}
static void clear_chat(void){
    clear_composer();
    memset(history,0,sizeof history);
    history_valid=0;link_count=0;
    gtk_text_buffer_set_text(transcript_buffer,"",0);
}

static void render_json_messages(const char *body){
    cx_json_token *tokens=calloc(20000,sizeof *tokens);
    char *text=malloc(CX_NATIVE_RESPONSE_MAX);
    cx_json j;
    history_valid=0;history[0]=0;
    link_count=0;
    gtk_text_buffer_set_text(transcript_buffer,"",0);
    if(!text||!tokens||!cx_json_parse(&j,body,strlen(body),tokens,20000)||
       !cx_messages(j,&app,target_type,current_agent,conversation,text,message))
        set_notice((english_ui?"Invalid history":"无法读取会话"));
    else {
        history_valid=1;
        if(!strcmp(target_type,"portal"))strcpy(history,body);
        cx_ack_history(&app,native_http,target_type,target_id,&j);
    }
    text_iter end;
    gtk_text_buffer_get_end_iter(transcript_buffer,&end);
    gtk_text_buffer_place_cursor(transcript_buffer,&end);
    gtk_text_view_scroll_mark_onscreen(view,gtk_text_buffer_get_insert(transcript_buffer));
    free(tokens);free(text);
}
static void set_notice(const char *text){gtk_label_set_text(status_label,text);}
static void refresh_conversation(void) {
    history_valid=0;history[0]=0;link_count=0;
    gtk_text_buffer_set_text(transcript_buffer,"",0);
    cx_native_response r={0};char path[512];
    if(!strcmp(target_type,"portal")) { if(cx_native_get(&app,native_http,"/portal/api/chat/history",&r)&&r.status==200)render_json_messages(r.body);else set_notice((english_ui?"Portal conversation unavailable":"Portal 会话暂不可用")); }
    else if(!strcmp(target_type,"channel")) { snprintf(path,sizeof path,"/portal/api/desktop/channels/%s/messages",target_id);if(cx_native_get(&app,native_http,path,&r)&&r.status==200)render_json_messages(r.body);else set_notice((english_ui?"Channel unavailable or access changed":"频道读取失败或权限已变化")); }
    else { snprintf(path,sizeof path,"/portal/api/desktop/agents/%s/turns",target_id);if(cx_native_get(&app,native_http,path,&r)&&r.status==200){render_json_messages(r.body);}else set_notice((english_ui?"Agent conversation unavailable":"Agent 会话不可用或权限已变化")); }
}
static void choose_portal(void *w,void *d){(void)w;(void)d;strcpy(target_type,"portal");target_id[0]=0;refresh_conversation();}
static void choose_session(void *w,void *d){(void)w;char quoted[600],body[800];if(!d||!cx_native_quote((const char*)d,quoted,sizeof quoted))return;snprintf(body,sizeof body,"{\"workspace_id\":%s}",quoted);cx_native_response r={0};if(!cx_native_post(&app,native_http,"/portal/api/chat/switch",body,&r)||r.status!=200){set_notice((english_ui?"Could not switch conversation":"无法切换会话"));return;}choose_portal(NULL,NULL);}
static void new_session(void *w,void *d){(void)w;(void)d;cx_native_response r={0};if(!cx_native_post(&app,native_http,"/portal/api/chat/new","{\"expert\":\"general\"}",&r)||r.status!=200){set_notice((english_ui?"Could not start conversation":"无法新建会话"));return;}choose_portal(NULL,NULL);}
static void choose_channel(void *w,void *d){(void)w;snprintf(target_type,sizeof target_type,"channel");snprintf(target_id,sizeof target_id,"%s",(char*)d);refresh_conversation();}
static void choose_agent(void *w,void *d){
    const char *label=gtk_button_get_label(w),*sep=strstr(label," · ");
    snprintf(current_agent,sizeof current_agent,"%s",sep?sep+strlen(" · "):label);
    snprintf(target_type,sizeof target_type,"agent");snprintf(target_id,sizeof target_id,"%s",(char*)d);conversation[0]=0;refresh_conversation();}
static void clear_child(void *widget,void *data){(void)data;gtk_widget_destroy(widget);}
static void free_id(void *id,void *closure){(void)closure;free(id);}
static void *add_button(void *box,const char *label,void(*callback)(void*,void*),void *data){void *b=gtk_button_new_with_label(label);gtk_box_pack_start(box,b,0,0,2);g_signal_connect_data(b,"clicked",(void(*)(void))callback,data,data?free_id:NULL,0);gtk_widget_show_all(b);return b;}
static void list_resources(const char *path,const char *array_key,const char *type) {
    cx_native_response r={0};if(!cx_native_get(&app,native_http,path,&r)||r.status!=200){set_notice((english_ui?"Conversation list unavailable":"无法读取会话列表"));return;}
    cx_json_token *tokens=calloc(16000,sizeof *tokens);cx_json j;if(!tokens||!cx_json_parse(&j,r.body,strlen(r.body),tokens,16000)){free(tokens);return;}
    size_t arr=cx_json_get(&j,0,array_key);if(arr>=j.count||j.tokens[arr].type!='['){free(tokens);return;}
    for(unsigned i=0;i<j.tokens[arr].children;i++){size_t row=cx_json_child(&j,arr,i);char id[256],name[256];const char *idkey=!strcmp(type,"channel")?"channel_id":"agent_id";const char *namekey=!strcmp(type,"channel")?"channel_name":"display_name";
        if(!cx_json_text(&j,cx_json_get(&j,row,idkey),id,sizeof id))continue;
        if(!cx_json_text(&j,cx_json_get(&j,row,namekey),name,sizeof name))snprintf(name,sizeof name,"%s",id);
        char label[520];snprintf(label,sizeof label,"%s %.480s",!strcmp(type,"channel")?"[C] ·":"[A] Agent ·",name);char *saved=malloc(strlen(id)+1);if(!saved)continue;strcpy(saved,id);add_button(sidebar,label,!strcmp(type,"channel")?choose_channel:choose_agent,saved);
    }free(tokens);
}
static void list_sessions(void){cx_native_response r={0};if(!cx_native_get(&app,native_http,"/portal/api/chat/sessions",&r)||r.status!=200)return;cx_json_token *tokens=calloc(12000,sizeof *tokens);cx_json j;if(!tokens||!cx_json_parse(&j,r.body,strlen(r.body),tokens,12000)){free(tokens);return;}size_t rows=cx_json_get(&j,0,"sessions");for(unsigned i=0;rows<j.count&&i<j.tokens[rows].children;i++){size_t row=cx_json_child(&j,rows,i);char id[256],name[256],label[520];if(!cx_json_text(&j,cx_json_get(&j,row,"workspace_id"),id,sizeof id))continue;if(!cx_json_text(&j,cx_json_get(&j,row,"name"),name,sizeof name))snprintf(name,sizeof name,"%s",id);snprintf(label,sizeof label,"[P] · %.460s",name);char *saved=strdup(id);if(saved)add_button(sidebar,label,choose_session,saved);}free(tokens);}
static void load_portal(void){
    if(!fixed_captions)fixed_captions=caption_count;
    caption_count=fixed_captions;
    gtk_container_foreach(sidebar,clear_child,NULL);
    clear_chat();
    conversation[0]=0;
    gtk_widget_hide(mfa_confirm_entry);gtk_widget_hide(confirm_mfa_button);
    set_notice((english_ui?"Connected":"已连接"));
    localize(add_button(sidebar,"",new_session,NULL),gtk_button_set_label,"新建会话","New chat");list_sessions();
    localize(add_button(sidebar,"",choose_portal,NULL),gtk_button_set_label,"[P] 当前会话","[P] Current conversation");
#ifndef COMMUNITY_PORTAL
    if(!app.principal_id[0]){
        cx_native_response me={0};cx_json_token token[128];cx_json j;
        if(cx_native_get(&app,native_http,"/portal/api/continuity/session",&me) && me.status==200 &&
           cx_json_parse(&j,me.body,strlen(me.body),token,128))
            cx_message_field(&j,0,"principal_id",app.principal_id,sizeof app.principal_id);
    }
    cx_native_response r={0};if(cx_native_get(&app,native_http,"/portal/api/desktop/access",&r)&&r.status==200){cx_json_token t[128];cx_json j;if(cx_json_parse(&j,r.body,strlen(r.body),t,128)){
        size_t x=cx_json_get(&j,0,"channels");if(x<j.count&&r.body[j.tokens[x].start]=='t')list_resources("/portal/api/desktop/channels","items","channel");
        x=cx_json_get(&j,0,"direct");if(x<j.count&&r.body[j.tokens[x].start]=='t')list_resources("/portal/api/desktop/agents","agents","agent");}}
#endif
    choose_portal(NULL,NULL);
    gtk_widget_grab_focus(composer);
}
static void open_dashboard(void *w,void *d){(void)w;(void)d;char url[340];snprintf(url,sizeof url,"%s/app",app.origin);if(!g_app_info_launch_default_for_uri(url,NULL,NULL))set_notice((english_ui?"Could not open system browser":"无法打开系统浏览器"));}
static void logout(void *w,void *d){(void)w;(void)d;require_history(0);clear_chat();cx_native_logout(&app,native_http);gtk_widget_hide(app_panel);gtk_widget_show_all(login_panel);set_notice((english_ui?"Signed out":"已退出"));}
typedef struct {
    cx_native_client client;
    char path[512],history_path[512],body[100000],prompt[95000],before[CX_NATIVE_RESPONSE_MAX];
    cx_native_response page;
    int portal,ok,loaded,rejected;
} send_job;
static send_job *completed;
static void sending(int active){
    send_busy=active;
    void *controls[]={send,composer,settings_button,side_scroll,toolbar};
    for(unsigned i=0;i<sizeof controls/sizeof *controls;i++)gtk_widget_set_sensitive(controls[i],!active);
}
static void finish_send(void){
    send_job *job=completed;
    completed=NULL;
    memset(incoming,0,received+1);
    received=shown=0;
    sending(0);
    history_valid=0;
    if(job->loaded)render_json_messages(job->page.body);
    else {history[0]=0;link_count=0;gtk_text_buffer_set_text(transcript_buffer,"",0);}
    if(job->ok && history_valid)set_notice(english_ui?"Submitted":"已提交");
    else if(job->rejected){
        gtk_text_buffer_set_text(gtk_text_view_get_buffer(composer),job->prompt,-1);
        set_notice(english_ui?"Request rejected. Check access and input.":"请求未通过，请检查权限和输入内容。");
    }else{
        require_history(1);
        set_notice(english_ui?"Check history before retrying":"暂时无法确认，请核对记录，避免重复发送。");
    }
    gtk_widget_grab_focus(review_needed?send:composer);
    memset(job,0,sizeof *job);free(job);
}
/* GTK owns the preview. Partial Markdown lines stay buffered until complete. */
static int paint_answer(void *unused){
    (void)unused;
    size_t start=shown;
    for(size_t i=0;i<3+(received-shown)/4096 && shown<received;i++){
        char *end=memchr(incoming+shown,'\n',received-shown);
        if(!end && !completed)break;
        shown=end?(size_t)(end-incoming)+1:received;
    }
    if(shown>start){
        char saved=incoming[shown];incoming[shown]=0;
        if(!start){put("Agent\n",-1,"other");set_notice(english_ui?"Receiving answer…":"正在接收回答…");}
        markdown(incoming+start);
        incoming[shown]=saved;
        scroll_end();
    }
    if(shown!=received && shown!=start)return 1;
    paint_timer=0;
    if(completed)finish_send();
    return 0;
}
static int queue_part(void *data){
    char *part=data;
    size_t n=strlen(part);
    if(n<sizeof incoming-received){
        memcpy(incoming+received,part,n+1);received+=n;
        if(!paint_timer)paint_timer=g_timeout_add(20,paint_answer,NULL);
    }
    free(part);return 0;
}
static void emit_part(const char *text){
    char *part=strdup(text);
    if(part)g_idle_add(queue_part,part);
}
static int complete_send(void *data){
    completed=data;
    if(!paint_timer)paint_timer=g_timeout_add(20,paint_answer,NULL);
    return 0;
}
static void *send_worker(void *data){
    send_job *job=data;
    cx_native_response r={0};
    int posted=cx_native_post(&job->client,native_http,job->path,job->body,&r);
    job->ok=posted && r.status>=200 && r.status<300;
    job->rejected=posted && r.status>=400 && r.status<500 && r.status!=408;
    if(job->ok && job->portal && strncmp(r.body,"data:",5) && r.body[0]!=':'){
        cx_json_token *tokens=calloc(20000,sizeof *tokens);
        cx_json j;
        job->ok=0;
        if(tokens && cx_json_parse(&j,r.body,strlen(r.body),tokens,20000)){
            size_t flag=cx_json_get(&j,0,"success");
            job->ok=flag<j.count && j.tokens[flag].type=='b' && j.data[j.tokens[flag].start]=='t';
        }
        free(tokens);
    }
    /* Retry only reads. A missing acknowledgement never authorizes a second POST. */
    for(int i=0;i<(job->portal && !job->rejected?3:1);i++){
        if(i)g_usleep(1200000u*i);
        int got=cx_native_get(&job->client,native_http,job->history_path,&job->page);
        job->loaded=got && job->page.status==200;
        if(!got || job->page.status>=500)continue;
        if(!job->loaded || job->ok || !job->portal || job->rejected)break;
        if(cx_history_pair(job->before,job->page.body,job->prompt)){job->ok=1;break;}
    }
    g_idle_add(complete_send,job);
    return NULL;
}
static void send_message(void *w,void *d){
    (void)w;(void)d;
    if(send_busy || !app.authenticated || app.mfa_setup)return;
    if(review_needed){
        refresh_conversation();
        if(history_valid){
            require_history(0);
            gtk_widget_grab_focus(composer);
            set_notice(english_ui?"Review history before resending":"请核对历史，已提交的消息请勿重发");
        }
        return;
    }
    text_iter start,end;
    void *buffer=gtk_text_view_get_buffer(composer);
    gtk_text_buffer_get_bounds(buffer,&start,&end);
    char *draft=gtk_text_buffer_get_text(buffer,&start,&end,0);
    char quoted[95000];
    if(!draft || !draft[strspn(draft," \r\n\t")]){g_free(draft);return;}
    if(!cx_native_quote(draft,quoted,sizeof quoted)){
        g_free(draft);set_notice(english_ui?"Message too long":"消息过长");return;
    }
    send_job *job=calloc(1,sizeof *job);
    if(!job){g_free(draft);set_notice(english_ui?"Out of memory":"内存不足");return;}
    job->client=app;
    strcpy(job->prompt,draft);g_free(draft);
    job->portal=!strcmp(target_type,"portal");
    if(job->portal){
        strcpy(job->before,history);
        strcpy(job->path,"/portal/api/chat/send");
        strcpy(job->history_path,"/portal/api/chat/history");
        snprintf(job->body,sizeof job->body,"{\"message\":%s,\"stream\":true}",quoted);
    }else{
        if(!strcmp(target_type,"channel")){
            snprintf(job->path,sizeof job->path,"/portal/api/desktop/channels/%s/messages",target_id);
            snprintf(job->body,sizeof job->body,"{\"body\":%s,\"thread_type\":\"CHANNEL\",\"response_language\":\"zh\"}",quoted);
        }else{
            if(!conversation[0]){free(job);set_notice(english_ui?"Refresh first":"会话标识不可用，请刷新后重试");return;}
            static unsigned sequence;
            snprintf(job->path,sizeof job->path,"/portal/api/desktop/agents/%s/turns",target_id);
            snprintf(job->body,sizeof job->body,"{\"conversation\":\"%s\",\"request_id\":\"desktop_%ld_%ld_%u\",\"body\":%s,\"language\":\"zh\"}",conversation,(long)getpid(),(long)time(NULL),++sequence,quoted);
        }
        strcpy(job->history_path,job->path);
    }
    sending(1);
    void *thread=g_thread_new("desktop-send",send_worker,job);
    if(!thread){sending(0);free(job);set_notice(english_ui?"Cannot send":"无法发送");return;}
    g_thread_unref(thread);
    clear_composer();
    message(NULL,0,1,1,0,app.username,english_ui?"Sending…":"发送中…",job->prompt);
    scroll_end();
    set_notice(english_ui?"Waiting for reply":"等待回答");
}
static int composer_key(void *widget,void *event,void *data){
    (void)data;
    unsigned key=0,state=0;
    if(!gdk_event_get_keyval(event,&key) || (key!=0xff0d && key!=0xff8d))return 0;
    if(gtk_text_view_im_context_filter_keypress(widget,event))return 1;
    gdk_event_get_state(event,&state);
    if(state&1u)gtk_text_buffer_insert_at_cursor(gtk_text_view_get_buffer(widget),"\n",1);
    else if(!review_needed)send_message(NULL,NULL);
    return 1;
}
static int finish_login(void *value){login_job *job=value;login_busy=0;gtk_widget_set_sensitive(login_button,1);
    if(!job->success){set_notice(job->error[0]?job->error:(english_ui?"Sign-in failed. Check the site and account.":"登录失败，请检查站点和账号"));memset(job,0,sizeof *job);free(job);return 0;}
    gtk_entry_set_text(pass_entry,"");gtk_entry_set_text(mfa_entry,"");gtk_widget_hide(login_panel);gtk_widget_show_all(app_panel);
    if(app.mfa_setup){cx_native_response enroll={0};if(cx_native_post(&app,native_http,"/portal/api/auth/mfa/enroll","{\"reason\":\"Native Desktop first sign-in MFA setup\"}",&enroll)&&enroll.status==200){cx_json_token t[128];cx_json j;if(cx_json_parse(&j,enroll.body,strlen(enroll.body),t,128)){cx_json_text(&j,cx_json_get(&j,0,"factor_id"),mfa_factor,sizeof mfa_factor);char secret[128]={0};cx_json_text(&j,cx_json_get(&j,0,"secret"),secret,sizeof secret);char notice[320];snprintf(notice,sizeof notice,(english_ui?"MFA key %s · Add this key to your authenticator":"MFA 密钥 %s · 在验证器中添加后输入验证码"),secret);set_notice(notice);memset(secret,0,sizeof secret);gtk_widget_show_all(mfa_confirm_entry);gtk_widget_show_all(confirm_mfa_button);}}else set_notice((english_ui?"Cannot begin MFA setup":"无法开始 MFA 设置"));memset(job,0,sizeof *job);free(job);return 0;}
    load_portal();memset(job,0,sizeof *job);free(job);return 0;
}
static void *login_worker(void *value){login_job *job=value;job->success=cx_native_login(&app,native_http,job->username,job->password,job->mfa,job->error,sizeof job->error);memset(job->password,0,sizeof job->password);g_idle_add(finish_login,job);return NULL;}
static void login_clicked(void *w,void *d){(void)w;(void)d;if(login_busy)return;login_job *job=calloc(1,sizeof *job);if(!job){set_notice((english_ui?"Not enough memory to start sign-in":"内存不足，无法开始登录"));return;}
    const char *u=gtk_entry_get_text(user_entry),*p=gtk_entry_get_text(pass_entry),*m=gtk_entry_get_text(mfa_entry);
    if(!u||!*u||!p||!*p){set_notice((english_ui?"Enter username and password. First sign-in may require MFA setup.":"请填写用户名和密码。首次登录可能需要配置 MFA"));free(job);return;}
    snprintf(job->username,sizeof job->username,"%s",u);snprintf(job->password,sizeof job->password,"%s",p);snprintf(job->mfa,sizeof job->mfa,"%s",m?m:"");
    login_busy=1;gtk_widget_set_sensitive(login_button,0);set_notice((english_ui?"Checking the HTTPS site and signing in…":"正在验证 HTTPS 站点并登录，请稍候…"));
    void *thread=g_thread_new("desktop-login",login_worker,job);if(!thread){login_busy=0;gtk_widget_set_sensitive(login_button,1);set_notice((english_ui?"Could not start the sign-in request":"无法启动登录请求"));memset(job,0,sizeof *job);free(job);return;}g_thread_unref(thread);
}
static void confirm_mfa(void *w,void *d){(void)w;(void)d;if(!app.mfa_setup||!mfa_factor[0])return;char code[128],quoted[300],body[600];
    if(!cx_native_quote(gtk_entry_get_text(mfa_confirm_entry),quoted,sizeof quoted)){set_notice((english_ui?"Invalid MFA code":"MFA 验证码无效"));return;}
    snprintf(body,sizeof body,"{\"factor_id\":\"%s\",\"code\":%s,\"reason\":\"Native Desktop MFA setup confirmation\"}",mfa_factor,quoted);
    cx_native_response r={0};if(!cx_native_post(&app,native_http,"/portal/api/auth/mfa/confirm",body,&r)||r.status!=200){set_notice((english_ui?"MFA confirmation failed":"MFA 确认失败"));return;}
    app.mfa_setup=0;memset(mfa_factor,0,sizeof mfa_factor);gtk_entry_set_text(mfa_confirm_entry,"");gtk_widget_hide(mfa_confirm_entry);gtk_widget_hide(confirm_mfa_button);load_portal();
    memset(code,0,sizeof code);
}
static void site_toggle(void *w,void *d){(void)w;(void)d;if(login_busy){set_notice((english_ui?"Sign-in is in progress":"登录进行中，请稍候"));return;}if(gtk_widget_get_visible(site_panel)&&app.origin[0]){
        gtk_widget_hide(site_panel);
        if(app.authenticated){gtk_widget_show(app_panel);if(!app.mfa_setup){gtk_widget_hide(mfa_confirm_entry);gtk_widget_hide(confirm_mfa_button);}}else gtk_widget_show_all(login_panel);
    }else{gtk_widget_hide(login_panel);gtk_widget_hide(app_panel);gtk_widget_show_all(site_panel);}}
static void site_save(void *w,void *d){(void)w;(void)d;char value[360];
    if(!connection_value(value,gtk_entry_get_text(site_entry),gtk_entry_get_text(pin_entry))){set_notice((english_ui?"Check HTTPS site and fingerprint":"请检查 HTTPS 地址和指纹"));return;}
    int remote_logout=1;
    if(app.authenticated){
        remote_logout=cx_native_logout(&app,native_http);
        clear_chat();require_history(0);
    }
    if(!settings_path[0]||!g_file_set_contents(settings_path,value,-1,NULL)){set_notice((english_ui?"Cannot save site settings":"无法保存连接设置"));return;}
    chmod(settings_path,0600);
    if(!configure_site(value)){set_notice((english_ui?"Invalid site":"连接地址无效"));return;}
    snprintf(app.origin,sizeof app.origin,"%s",origin);snprintf(app.host,sizeof app.host,"%s",site_host);app.port=site_port;snprintf(app.pin,sizeof app.pin,"%s",site_pin);
    gtk_widget_hide(app_panel);gtk_widget_show_all(login_panel);gtk_widget_set_sensitive(login_panel,1);gtk_widget_set_sensitive(login_button,1);gtk_widget_hide(site_panel);
    set_notice(remote_logout?(english_ui?"Site saved. Sign in with your organization account":"站点已保存。请使用组织账号登录"):(english_ui?"Site saved. Previous-site logout was not confirmed":"站点已保存，旧站点注销未确认"));
}
static void close_window(void *w,void *d){(void)w;(void)d;gtk_main_quit();}
int main(int argc,char **argv){
    if(argc==3&&!strcmp(argv[1],"--check-site"))return configure_site(argv[2])?0:2;
    if(argc>2&&!(argc==3&&!strcmp(argv[1],"--probe")))return 2;
    umask(0077);
    void *gtk=dlopen("libgtk-3.so.0",RTLD_NOW|RTLD_LOCAL),*gio=dlopen("libgio-2.0.so.0",RTLD_NOW|RTLD_LOCAL),*gobj=dlopen("libgobject-2.0.so.0",RTLD_NOW|RTLD_LOCAL),*glib=dlopen("libglib-2.0.so.0",RTLD_NOW|RTLD_LOCAL);
    if(!gtk||!gio||!gobj||!glib){fputs("GTK 3 and GIO are required\n",stderr);return 3;}
#define LOAD_GTK(ret,name,args) if(!(name=dlsym(gtk,#name))){fprintf(stderr,"Missing %s\n",#name);return 3;}
#define LOAD_GIO(ret,name,args) if(!(name=dlsym(gio,#name))){fprintf(stderr,"Missing %s\n",#name);return 3;}
#define LOAD_GOBJECT(ret,name,args) if(!(name=dlsym(gobj,#name))){fprintf(stderr,"Missing %s\n",#name);return 3;}
#define LOAD_GLIB(ret,name,args) if(!(name=dlsym(glib,#name))){fprintf(stderr,"Missing %s\n",#name);return 3;}
    GTK(LOAD_GTK) GIO(LOAD_GIO) GOBJECT(LOAD_GOBJECT) GLIB(LOAD_GLIB)
#undef LOAD_GTK
#undef LOAD_GIO
#undef LOAD_GOBJECT
#undef LOAD_GLIB
    if(argc==3&&!strcmp(argv[1],"--probe")) {
        if(!configure_site(argv[2]))return 2;
        snprintf(app.origin,sizeof app.origin,"%s",origin);snprintf(app.host,sizeof app.host,"%s",site_host);app.port=site_port;snprintf(app.pin,sizeof app.pin,"%s",site_pin);
        cx_native_response probe={0};if(!native_http(&app,"GET","/api/health",NULL,&probe)){fputs("HTTPS transport failed\n",stderr);return 5;}
        printf("HTTP %d %s\n",probe.status,probe.body);return probe.status==200?0:6;
    }
    if(!gtk_init_check(NULL,NULL))return 4;
    char *session=g_uuid_string_random();
    if(!session)return 4;
    snprintf(instance,sizeof instance,"%s",session);g_free(session);
    char saved[360]={0},profile[128]={0},marker[4096],binary[4096];
    ssize_t executable=readlink("/proc/self/exe",binary,sizeof binary-1);
    if(executable>0&&(size_t)executable<sizeof binary-1){
        binary[executable]=0;char *slash=strrchr(binary,'/');
        if(slash&&(size_t)(slash-binary)+1+sizeof "Desktop.profile"<sizeof marker){
            strcpy(marker,binary);strcpy(strrchr(marker,'/')+1,"Desktop.profile");
            int fd=open(marker,O_RDWR|O_CREAT|O_NOFOLLOW|O_CLOEXEC,0600);struct stat st;
            if(fd>=0&&fstat(fd,&st)==0&&S_ISREG(st.st_mode)&&st.st_nlink==1&&st.st_size<128){
                ssize_t count=pread(fd,profile,sizeof profile-1,0);
                if(count==4&&!memcmp(profile,"new\n",4)){
                    char *uuid=g_uuid_string_random();
                    if(uuid&&ftruncate(fd,0)==0&&pwrite(fd,uuid,strlen(uuid),0)==(ssize_t)strlen(uuid)&&fsync(fd)==0)
                        snprintf(profile,sizeof profile,"%s",uuid);
                    if(uuid)g_free(uuid);
                }else if(count>0){profile[count]=0;for(ssize_t i=0;i<count;i++)if(!((profile[i]>='a'&&profile[i]<='f')||(profile[i]>='0'&&profile[i]<='9')||profile[i]=='-'))profile[0]=0;}
            }else profile[0]=0;
            if(fd>=0)close(fd);
        }
    }
    const char *dir=g_get_user_config_dir();if(profile[0]&&dir&&*dir=='/'&&!g_mkdir_with_parents(dir,0700)){int n=snprintf(settings_path,sizeof settings_path,"%s/%s-%s.site",dir,
#ifdef CX_COMMUNITY_APP
        CX_COMMUNITY_APP,
#else
        "Chuanxu-Native-Desktop",
#endif
        profile
        );if(n<0||n>=(int)sizeof settings_path)settings_path[0]=0;}
    FILE *file=settings_path[0]?fopen(settings_path,"rb"):NULL;if(file){size_t n=fread(saved,1,sizeof saved,file);if(ferror(file)||n==sizeof saved||memchr(saved,0,n))saved[0]=0;fclose(file);}
    const char *initial=argc==2?(!strcmp(argv[1],"--saved")?saved:argv[1]):(*saved?saved:getenv("CHUANXU_SITE"));
    int connected=configure_site(initial);snprintf(app.origin,sizeof app.origin,"%s",origin);snprintf(app.host,sizeof app.host,"%s",site_host);app.port=site_port;snprintf(app.pin,sizeof app.pin,"%s",site_pin);
    void *style=gtk_css_provider_new();
    gtk_css_provider_load_from_data(style,
        "window {background:#f7f8fa;color:#0f2033;font-size:15px;}"
        "#header {background:#0f2033;color:#eefaff;padding:12px 18px;border-radius:10px;font-weight:bold;}"
        "#heading {font-size:22px;font-weight:bold;color:#0f2033;}"
        "entry {border:1px solid #c9d2dd;border-radius:8px;padding:4px 10px;}"
        "#composer {border:1px solid #c9d2dd;border-radius:8px;padding:6px 10px;} #composer:focus {border-color:#1769d2;}"
        "textview text {font-size:16px;} button:focus {outline:2px solid #1769d2;outline-offset:2px;} entry:focus {border-color:#1769d2;}"
        "button {background:#1769d2;color:white;border:0;border-radius:8px;padding:8px 14px;text-shadow:none;}"
        "button:hover {background:#1459b3;} button:disabled {background:#698397;}",-1,NULL);
    gtk_style_context_add_provider_for_screen(gdk_screen_get_default(),style,600);
    window_ref=gtk_window_new(0);
#ifdef CX_COMMUNITY_PRODUCT
    gtk_window_set_title(window_ref,CX_COMMUNITY_PRODUCT);
#else
    gtk_window_set_title(window_ref,"川序 Desktop · Enterprise");
#endif
    gtk_window_set_default_size(window_ref,1120,700);
    void *root=gtk_box_new(1,8);gtk_container_set_border_width(root,16);gtk_container_add(window_ref,root);
    void *header=gtk_box_new(0,12);gtk_box_pack_start(root,header,0,0,2);
    gtk_widget_set_name(header,"header");void *brand_mark=gtk_image_new_from_pixbuf(gdk_pixbuf_new_from_file_at_scale(brand_asset(),48,48,1,NULL));gtk_widget_set_size_request(brand_mark,42,42);gtk_box_pack_start(header,brand_mark,0,0,2);
    void *brand=gtk_label_new(
#ifdef CX_COMMUNITY_PRODUCT
        CX_COMMUNITY_PRODUCT
#else
        (english_ui?"CHUANXU DESKTOP":"川序")
#endif
    );gtk_label_set_xalign(brand,0);gtk_widget_set_size_request(brand,420,42);gtk_box_pack_start(header,brand,1,1,2);
    void *language=gtk_button_new_with_label("English");
    gtk_box_pack_start(header,language,0,0,2);SIGNAL(language,"clicked",toggle_language);
    settings_button=localize(gtk_button_new_with_label("连接设置"),gtk_button_set_label,"连接设置","Connection settings");gtk_box_pack_start(header,settings_button,0,0,2);SIGNAL(settings_button,"clicked",site_toggle);
    status_label=gtk_label_new(connected?(english_ui?"Site ready. Sign in with your organization account.":"站点已就绪。使用组织账号登录。"):(english_ui?"Enter your organization's HTTPS site before signing in.":"先填写组织提供的 HTTPS 地址，再登录。"));gtk_label_set_line_wrap(status_label,1);gtk_label_set_xalign(status_label,0);gtk_box_pack_start(root,status_label,0,0,2);
    site_panel=gtk_box_new(1,8);gtk_widget_set_size_request(site_panel,900,-1);gtk_container_set_border_width(site_panel,32);gtk_box_pack_start(root,site_panel,0,0,2);
    void *site_title=localize(gtk_label_new("连接到组织 Portal"),gtk_label_set_text,"连接到组织 Portal","Connect to your organization's Portal");gtk_widget_set_name(site_title,"heading");gtk_label_set_xalign(site_title,0);gtk_box_pack_start(site_panel,site_title,0,0,2);
    void *site_help=localize(gtk_label_new("仅使用管理员提供的 HTTPS 来源。自签 IPv4 站点需要独立核验 SHA-256 指纹。"),gtk_label_set_text,"仅使用管理员提供的 HTTPS 来源。自签 IPv4 站点需要独立核验 SHA-256 指纹。","Use the HTTPS origin supplied by your administrator. Verify a self-signed IPv4 fingerprint independently.");gtk_label_set_line_wrap(site_help,1);gtk_label_set_xalign(site_help,0);gtk_box_pack_start(site_panel,site_help,0,0,2);
    void *site_label=localize(gtk_label_new("HTTPS 地址和端口"),gtk_label_set_text,"HTTPS 地址和端口","HTTPS site and port");gtk_label_set_xalign(site_label,0);gtk_box_pack_start(site_panel,site_label,0,0,2);
    site_entry=gtk_entry_new();gtk_entry_set_placeholder_text(site_entry,"https://portal.example.org:8443");gtk_entry_set_text(site_entry,origin);gtk_widget_set_size_request(site_entry,880,40);gtk_box_pack_start(site_panel,site_entry,0,0,2);
    void *pin_label=localize(gtk_label_new("SHA-256 证书指纹"),gtk_label_set_text,"SHA-256 证书指纹","Certificate fingerprint");gtk_label_set_xalign(pin_label,0);gtk_box_pack_start(site_panel,pin_label,0,0,2);
    void *pin_row=gtk_box_new(0,12);gtk_box_pack_start(site_panel,pin_row,0,0,2);
    pin_entry=gtk_entry_new();gtk_entry_set_visibility(pin_entry,0);localize(pin_entry,gtk_entry_set_placeholder_text,"可选。自签 IPv4 证书需独立核验","Optional, verify self-signed IPv4 certificate");gtk_entry_set_text(pin_entry,site_pin);gtk_entry_set_width_chars(pin_entry,64);gtk_widget_set_size_request(pin_entry,680,40);gtk_box_pack_start(site_panel,pin_entry,0,0,2);
    void *save_site_button=localize(gtk_button_new_with_label("保存并连接"),gtk_button_set_label,"保存并连接","Save and connect");gtk_widget_set_size_request(save_site_button,190,40);gtk_box_pack_start(site_panel,save_site_button,0,0,2);SIGNAL(save_site_button,"clicked",site_save);
    login_panel=gtk_box_new(1,10);gtk_box_pack_start(root,login_panel,1,1,2);
    void *login_title=localize(gtk_label_new("登录"),gtk_label_set_text,"登录","Sign in");gtk_widget_set_name(login_title,"heading");gtk_label_set_xalign(login_title,0);gtk_widget_set_size_request(login_title,680,38);gtk_box_pack_start(login_panel,login_title,0,0,2);
    void *login_help=localize(gtk_label_new("使用已开通 Portal 权限的员工账号。首次登录可能需要绑定 MFA 验证器。"),gtk_label_set_text,"使用已开通 Portal 权限的员工账号。首次登录可能需要绑定 MFA 验证器。","Use an employee account with Portal access. First sign-in may require MFA setup.");gtk_label_set_line_wrap(login_help,1);gtk_label_set_xalign(login_help,0);gtk_box_pack_start(login_panel,login_help,0,0,2);
    void *user_label=localize(gtk_label_new("用户名"),gtk_label_set_text,"用户名","Username");gtk_label_set_xalign(user_label,0);gtk_box_pack_start(login_panel,user_label,0,0,2);user_entry=gtk_entry_new();localize(user_entry,gtk_entry_set_placeholder_text,"输入员工用户名","Employee username");gtk_widget_set_size_request(user_entry,680,38);gtk_box_pack_start(login_panel,user_entry,0,0,2);
    void *pass_label=localize(gtk_label_new("密码"),gtk_label_set_text,"密码","Password");gtk_label_set_xalign(pass_label,0);gtk_box_pack_start(login_panel,pass_label,0,0,2);pass_entry=gtk_entry_new();gtk_entry_set_visibility(pass_entry,0);localize(pass_entry,gtk_entry_set_placeholder_text,"输入密码","Password");gtk_widget_set_size_request(pass_entry,680,38);gtk_box_pack_start(login_panel,pass_entry,0,0,2);
    void *mfa_label=localize(gtk_label_new("MFA 验证码（如账号已启用）"),gtk_label_set_text,"MFA 验证码（如账号已启用）","MFA code (if enrolled)");gtk_label_set_xalign(mfa_label,0);gtk_box_pack_start(login_panel,mfa_label,0,0,2);mfa_entry=gtk_entry_new();localize(mfa_entry,gtk_entry_set_placeholder_text,"首次登录设置 MFA 时按提示操作","Follow the setup prompt on first sign-in");gtk_widget_set_size_request(mfa_entry,680,38);gtk_box_pack_start(login_panel,mfa_entry,0,0,2);
    login_button=localize(gtk_button_new_with_label("登录"),gtk_button_set_label,"登录","Sign in");gtk_widget_set_size_request(login_button,250,44);gtk_box_pack_start(login_panel,login_button,0,0,2);SIGNAL(login_button,"clicked",login_clicked);
    app_panel=gtk_box_new(0,10);gtk_box_pack_start(root,app_panel,1,1,4);
    side_scroll=gtk_scrolled_window_new(NULL,NULL);gtk_widget_set_size_request(side_scroll,350,-1);
    sidebar=gtk_box_new(1,4);gtk_container_add(side_scroll,sidebar);gtk_box_pack_start(app_panel,side_scroll,0,0,2);
    void *mainbox=gtk_box_new(1,6);gtk_box_pack_start(app_panel,mainbox,1,1,2);
    toolbar=gtk_box_new(0,4);gtk_box_pack_start(mainbox,toolbar,0,0,2);
#ifndef COMMUNITY_PORTAL
    void *dash=localize(gtk_button_new_with_label("控制台（系统浏览器）"),gtk_button_set_label,"控制台（系统浏览器）","Dashboard (browser)");gtk_box_pack_start(toolbar,dash,0,0,2);SIGNAL(dash,"clicked",open_dashboard);
#endif
    void *signout=localize(gtk_button_new_with_label("退出登录"),gtk_button_set_label,"退出登录","Sign out");gtk_box_pack_start(toolbar,signout,0,0,2);SIGNAL(signout,"clicked",logout);
    mfa_confirm_entry=gtk_entry_new();localize(mfa_confirm_entry,gtk_entry_set_placeholder_text,"MFA 验证码","MFA code");gtk_widget_set_size_request(mfa_confirm_entry,180,-1);gtk_box_pack_start(toolbar,mfa_confirm_entry,0,0,2);
    confirm_mfa_button=localize(gtk_button_new_with_label("确认 MFA"),gtk_button_set_label,"确认 MFA","Confirm MFA");gtk_box_pack_start(toolbar,confirm_mfa_button,0,0,2);SIGNAL(confirm_mfa_button,"clicked",confirm_mfa);
    void *scroll=gtk_scrolled_window_new(NULL,NULL);gtk_box_pack_start(mainbox,scroll,1,1,2);view=gtk_text_view_new();gtk_text_view_set_editable(view,0);gtk_text_view_set_wrap_mode(view,3);transcript_buffer=gtk_text_view_get_buffer(view);gtk_container_add(scroll,view);
    gtk_text_buffer_create_tag(transcript_buffer,"body",NULL);
    gtk_text_buffer_create_tag(transcript_buffer,"heading","weight",700,"scale",1.22,NULL);
    gtk_text_buffer_create_tag(transcript_buffer,"bold","weight",700,NULL);
    gtk_text_buffer_create_tag(transcript_buffer,"italic","style",2,NULL);
    gtk_text_buffer_create_tag(transcript_buffer,"quote","foreground","#51677a","left-margin",18,NULL);
    gtk_text_buffer_create_tag(transcript_buffer,"code","family","monospace","background","#edf4fa",NULL);
    gtk_text_buffer_create_tag(transcript_buffer,"mine","weight",700,"foreground","#1769d2",NULL);
    gtk_text_buffer_create_tag(transcript_buffer,"other","weight",700,"foreground","#574197",NULL);
    void *input_scroll=gtk_scrolled_window_new(NULL,NULL);
    gtk_widget_set_size_request(input_scroll,-1,60);
    composer=gtk_text_view_new();
    gtk_widget_set_name(composer,"composer");
    gtk_text_view_set_wrap_mode(composer,3);
    gtk_text_view_set_accepts_tab(composer,0);
    gtk_container_add(input_scroll,composer);gtk_box_pack_start(mainbox,input_scroll,0,0,2);
    SIGNAL(composer,"key-press-event",composer_key);
    SIGNAL(site_entry,"activate",site_save);SIGNAL(pin_entry,"activate",site_save);
    SIGNAL(user_entry,"activate",login_clicked);SIGNAL(pass_entry,"activate",login_clicked);
    SIGNAL(mfa_entry,"activate",login_clicked);SIGNAL(mfa_confirm_entry,"activate",confirm_mfa);
    send=gtk_button_new_with_label("发送");gtk_box_pack_start(mainbox,send,0,0,2);SIGNAL(send,"clicked",send_message);SIGNAL(window_ref,"destroy",close_window);
    gtk_widget_show_all(root);if(connected)gtk_widget_hide(site_panel);else{gtk_widget_hide(login_panel);gtk_widget_set_sensitive(login_panel,0);gtk_widget_set_sensitive(login_button,0);}gtk_widget_hide(app_panel);gtk_widget_show(window_ref);
    gtk_main();if(!login_busy&&!send_busy&&app.authenticated)cx_native_logout(&app,native_http);return 0;
}

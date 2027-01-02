#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <wtsapi32.h>
#include <richedit.h>
#include <shlobj.h>
#include <shellapi.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "site.h"
#include "windows_stream.h"
char cx_desktop_instance[40];
#define WM_CHAT_TOKEN (WM_APP+44)
#define CHAT_PAINT 516

int cx_native_transport_windows(cx_native_client *,const char *,const char *,const char *,cx_native_response *);
#define CID_SITE 101
#define CID_PIN 102
#define CID_SAVE 103
#define CID_USER 104
#define CID_PASS 105
#define CID_MFA 106
#define CID_LOGIN 107
#define CID_LIST 108
#define CID_TRANSCRIPT 109
#define CID_COMPOSER 110
#define CID_SEND 111
#define CID_DASH 112
#define CID_LOGOUT 113
#define CID_MFA_CONFIRM 114
#define CID_NEW_CHAT 115
#define CID_SETTINGS 116
#define CID_LANG 117
#define CID_SOURCES 118
#define WM_CITATION (WM_APP+43)
#define WM_LOGIN_FINISHED (WM_APP+41)
#define WM_CHAT_FINISHED (WM_APP+42)
typedef struct { char type[16],id[256],name[256]; } list_target;
typedef struct { char username[256],password[1024],mfa[128],error[256]; int success; } login_job;
typedef struct {
    char path[512],body[60000],history_path[512],prompt[48000],before[CX_NATIVE_RESPONSE_MAX];
    cx_native_client client;
    cx_native_response response,page;
    int success,loaded,portal,reconciled;
} chat_job;
static HWND window_ref,site_panel,site_entry,pin_entry,status_label,login_panel,app_panel,user_entry,pass_entry,mfa_entry,login_button,mfa_button;
static HWND listbox,transcript,composer;static cx_native_client app;static wchar_t settings_path[MAX_PATH],diagnostic_path[MAX_PATH];
static HWND language_button,dashboard_button,logout_button,new_chat_button,conversation_title,send_button;
static HWND login_heading,login_hint,user_label,pass_label,mfa_label,site_heading,site_address_label,pin_label,site_hint,save_site_button,settings_button;
static HICON brand_icon;
static list_target targets[512];static unsigned target_count;static char current_type[16]="portal",current_id[256],current_name[256],conversation[65],mfa_factor[128];
static int english_ui;
static char history[CX_NATIVE_RESPONSE_MAX];
typedef struct { LONG first,last; char id[256],digest[129],title[512]; } citation_link;
static citation_link citation_links[256];
static unsigned citation_count;
static wchar_t *to_wide(const char *s);
static void notice(const char *text);
static HWND sources_button,reader;
static unsigned citation_generation;
static int pressed_source=-1;
static LONG caret(void){
    CHARRANGE selection={0};
    SendMessageW(transcript,EM_EXGETSEL,0,(LPARAM)&selection);
    return selection.cpMax;
}
static void clear_sources(void){
    citation_generation++;
    pressed_source=-1;
    citation_count=0;
    SecureZeroMemory(citation_links,sizeof citation_links);
    if(reader)DestroyWindow(reader);
    if(sources_button)ShowWindow(sources_button,SW_HIDE);
}
static int source_at(LPARAM point){
    POINTL p={(short)LOWORD(point),(short)HIWORD(point)};
    RECT box;
    GetClientRect(transcript,&box);
    if(p.x<0||p.y<0||p.x>=box.right||p.y>=box.bottom)return -1;
    LONG pos=(LONG)SendMessageW(transcript,EM_CHARFROMPOS,0,(LPARAM)&p);
    for(unsigned i=0;i<citation_count;i++){
        citation_link *c=&citation_links[i];
        if(pos<c->first||pos>c->last)continue;
        POINTL start={0},end={0};
        SendMessageW(transcript,EM_POSFROMCHAR,(WPARAM)&start,c->first);
        SendMessageW(transcript,EM_POSFROMCHAR,(WPARAM)&end,c->last);
        if(p.y>=start.y&&p.y<end.y+26&&
           (pos!=c->first||p.x>=start.x)&&(pos!=c->last||p.x<=end.x))return (int)i;
    }
    return -1;
}
static WNDPROC original_transcript;
static LRESULT CALLBACK transcript_proc(HWND h,UINT msg,WPARAM wp,LPARAM lp){
    if(msg==WM_LBUTTONDOWN)pressed_source=source_at(lp);
    if(msg==WM_LBUTTONUP){
        int index=pressed_source;
        pressed_source=-1;
        if(index>=0&&index==source_at(lp))
            PostMessageW(window_ref,WM_CITATION,index,citation_generation);
    }
    if(msg==WM_CANCELMODE||msg==WM_CAPTURECHANGED)pressed_source=-1;
    return CallWindowProcW(original_transcript,h,msg,wp,lp);
}
static LRESULT CALLBACK reader_proc(HWND h,UINT msg,WPARAM wp,LPARAM lp){
    HWND text=GetDlgItem(h,1);
    if(msg==WM_SIZE&&text){MoveWindow(text,0,0,LOWORD(lp),HIWORD(lp),TRUE);return 0;}
    if(msg==WM_SETFOCUS&&text){SetFocus(text);return 0;}
    if(msg==WM_DESTROY&&reader==h)reader=NULL;
    return DefWindowProcW(h,msg,wp,lp);
}
static void append_rich(const char *text,int bold,int italic,COLORREF color){
    wchar_t *wide=to_wide(text);if(!wide)return;
    CHARFORMAT2W f={0};f.cbSize=sizeof f;f.dwMask=CFM_BOLD|CFM_ITALIC|CFM_COLOR|CFM_LINK|CFM_UNDERLINE;f.dwEffects=(bold?CFE_BOLD:0)|(italic?CFE_ITALIC:0)|(bold==2?(CFE_LINK|CFE_UNDERLINE):0);f.crTextColor=color;
    SendMessageW(transcript,EM_SETCHARFORMAT,SCF_SELECTION,(LPARAM)&f);SendMessageW(transcript,EM_REPLACESEL,FALSE,(LPARAM)wide);free(wide);
}
static void append_markdown(const char *text){
    char *copy=malloc(strlen(text)+1);
    if(!copy)return;
    strcpy(copy,text);
    for(char *line=copy;line && *line;){
        char *end=strchr(line,'\n');
        if(end)*end++=0;
        size_t n=strlen(line);
        if(n && line[n-1]=='\r')line[n-1]=0;
        char *r=line;
        while(*r==' ')r++;
        size_t level=strspn(r,"#");
        int heading=level>=1 && level<=6 && r[level]==' ';
        if(heading)r+=level+1;
        else if(!strncmp(r,"- ",2)||!strncmp(r,"* ",2)){
            append_rich("•  ",1,0,RGB(23,105,210));r+=2;
        }else if(!strncmp(r,"> ",2)){
            append_rich("│  ",0,1,RGB(80,95,115));r+=2;
        }
        COLORREF ink=heading?RGB(0,83,135):RGB(15,32,51);
        while(*r){
            const char *mark=!strncmp(r,"**",2)?"**":*r=='*'?"*":*r=='\x60'?"\x60":NULL;
            char *close=mark?strstr(r+strlen(mark),mark):NULL;
            if(close){
                *close=0;
                append_rich(r+strlen(mark),heading || strlen(mark)==2,strlen(mark)==1,
                            *mark=='\x60'?RGB(130,54,45):ink);
                r=close+strlen(mark);
            }else{
                char *next=r+1+strcspn(r+1,"*\x60");
                char saved=*next;*next=0;
                append_rich(r,heading,0,ink);
                *next=saved;r=next;
            }
        }
        append_rich("\r",0,0,RGB(15,32,51));
        line=end;
    }
    free(copy);
}
static void choose_source(void){
    if(!citation_count)return;
    HMENU menu=CreatePopupMenu();
    if(!menu)return;
    unsigned generation=citation_generation;
    for(unsigned i=citation_count;i>0;i--){
        citation_link *c=&citation_links[i-1];
        wchar_t *title=to_wide(*c->title?c->title:c->id);
        if(title){
            wchar_t label[560];
            swprintf(label,560,L"[%u] %.100ls",i,title);
            AppendMenuW(menu,MF_STRING,i,label);
            free(title);
        }
    }
    RECT r;GetWindowRect(sources_button,&r);
    UINT selected=TrackPopupMenu(menu,TPM_RETURNCMD|TPM_NONOTIFY,r.left,r.bottom,0,window_ref,NULL);
    DestroyMenu(menu);
    if(selected)PostMessageW(window_ref,WM_CITATION,selected-1,generation);
}
static void show_citation(const citation_link *c){
    if(reader)DestroyWindow(reader);
    if(!app.authenticated||!c->id[0]||!strcmp(c->id,".")||!strcmp(c->id,"..")||
       (*c->digest&&(strlen(c->digest)!=64||strspn(c->digest,"0123456789abcdefABCDEF")!=64))){
        notice(english_ui?"Invalid citation":"引用标识无效");return;
    }
    char path[960],encoded[3*sizeof c->id],*out=encoded;
    for(const unsigned char *p=(const unsigned char*)c->id;*p;p++){
        if(strchr("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-~",*p))*out++=*p;
        else out+=sprintf(out,"%%%02X",(unsigned)*p);
    }
    *out=0;
    snprintf(path,sizeof path,"/portal/api/knowledge/%s%s%s",encoded,*c->digest?"?digest=":"",c->digest);
    cx_native_response r={0};cx_json_token *tokens=calloc(4096,sizeof *tokens);cx_json j;
    if(!tokens||!cx_native_get(&app,cx_native_transport_windows,path,&r)||r.status!=200||!cx_json_parse(&j,r.body,strlen(r.body),tokens,4096)){
        free(tokens);
        notice(r.status==409?(english_ui?"The cited revision has changed":"引用的知识版本已变更"):
               r.status==403?(english_ui?"Access denied or source withdrawn":"无权访问或引用已撤回"):
               (english_ui?"Cannot load citation. Check your session and connection.":"无法加载引用，请检查登录状态和网络连接。"));return;
    }
    size_t item=cx_json_get(&j,0,"item");char title[512],digest[129],id[256];
    cx_message_field(&j,item,"title",title,sizeof title);
    cx_message_field(&j,item,"entity_id",id,sizeof id);
    cx_message_field(&j,item,"digest",digest,sizeof digest);
    char *content=malloc(CX_NATIVE_RESPONSE_MAX);
    int ok=content&&!strcmp(id,c->id)&&(!*c->digest||!strcmp(digest,c->digest))&&
        cx_json_text(&j,cx_json_get(&j,item,"content"),content,CX_NATIVE_RESPONSE_MAX)&&*content;
    free(tokens);
    wchar_t *wt=to_wide(*title?title:c->title),*wc=ok?to_wide(content):NULL;
    free(content);
    if(wc){
        reader=CreateWindowExW(WS_EX_TOOLWINDOW,L"CxSourceReader",wt&&*wt?wt:(english_ui?L"Citation":L"知识库引用"),
            WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,720,510,window_ref,NULL,GetModuleHandleW(NULL),NULL);
        if(reader){
            RECT box;GetClientRect(reader,&box);
            HWND view=CreateWindowW(L"RICHEDIT50W",L"",WS_CHILD|WS_VISIBLE|WS_VSCROLL|ES_MULTILINE|ES_READONLY,
                0,0,box.right,box.bottom,reader,(HMENU)1,GetModuleHandleW(NULL),NULL);
            if(view){
                SendMessageW(view,EM_SETTEXTMODE,TM_PLAINTEXT,0);
                SendMessageW(view,EM_EXLIMITTEXT,0,CX_NATIVE_RESPONSE_MAX);
            }
            if(view&&SetWindowTextW(view,wc)){
                SendMessageW(view,WM_SETFONT,SendMessageW(transcript,WM_GETFONT,0,0),TRUE);
                ShowWindow(reader,SW_SHOW);SetFocus(view);notice("");
            }else DestroyWindow(reader);
        }
    }
    if(!reader)notice(english_ui?"Citation content is unavailable or has changed":"引用原文不可用或已变更");
    free(wt);free(wc);
}
static volatile LONG login_busy;
static volatile LONG chat_busy;
// Each full extraction replaces Desktop.profile with an unassigned marker.
// Only an opaque ID goes beside the executable. Site data stays per user.
static int profile_path(void){
    wchar_t marker[MAX_PATH],base[MAX_PATH],id[40];
    DWORD n=GetModuleFileNameW(NULL,marker,MAX_PATH);
    if(!n||n>=MAX_PATH)return 0;
    wchar_t *leaf=wcsrchr(marker,L'\\');
    if(!leaf||leaf-marker>MAX_PATH-20)return 0;
    wcscpy(leaf+1,L"Desktop.profile");
    if(FAILED(SHGetFolderPathW(NULL,CSIDL_LOCAL_APPDATA,NULL,SHGFP_TYPE_CURRENT,base))||wcslen(base)>MAX_PATH-90)return 0;
#ifdef CX_COMMUNITY_APP
    wcscat(base,CX_COMMUNITY_APP_W);
#else
    wcscat(base,L"\\ChuanxuNativeDesktop");
#endif
    CreateDirectoryW(base,NULL);
    HANDLE file=CreateFileW(marker,GENERIC_READ|GENERIC_WRITE,0,NULL,OPEN_ALWAYS,FILE_FLAG_OPEN_REPARSE_POINT,NULL);
    if(file==INVALID_HANDLE_VALUE)return 0;
    GUID guid; DWORD count=0;
    BY_HANDLE_FILE_INFORMATION info;
    int ok=GetFileInformationByHandle(file,&info)&&!(info.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT)&&info.nNumberOfLinks==1&&!info.nFileSizeHigh;
    if(ok&&info.nFileSizeLow==sizeof guid)
        ok=ReadFile(file,&guid,sizeof guid,&count,NULL)&&count==sizeof guid;
    else if(ok)
        ok=SUCCEEDED(CoCreateGuid(&guid))&&WriteFile(file,&guid,sizeof guid,&count,NULL)&&count==sizeof guid&&SetEndOfFile(file);
    CloseHandle(file);
    if(!ok||!StringFromGUID2(&guid,id,40))return 0;
    swprintf(settings_path,MAX_PATH,L"%ls\\%ls.site",base,id);
    swprintf(diagnostic_path,MAX_PATH,L"%ls\\%ls.log",base,id);
    return 1;
}
void cx_native_diagnostic(const char *stage){
    if(!diagnostic_path[0]||!stage)return;
    FILE *f=_wfopen(diagnostic_path,L"ab");if(!f)return;
    SYSTEMTIME now;GetLocalTime(&now);
    fprintf(f,"%04u-%02u-%02uT%02u:%02u:%02u.%03u pid=%lu %s\r\n",
            now.wYear,now.wMonth,now.wDay,now.wHour,now.wMinute,now.wSecond,now.wMilliseconds,
            GetCurrentProcessId(),stage);
    fflush(f);fclose(f);
}
void cx_native_diagnostic_code(const char *stage,unsigned long code){
    char line[160];snprintf(line,sizeof line,"%s status=0x%08lx",stage,code);cx_native_diagnostic(line);
}
static LONG WINAPI diagnostic_exception(EXCEPTION_POINTERS *exception){
    if(!diagnostic_path[0])return EXCEPTION_EXECUTE_HANDLER;
    FILE *f=_wfopen(diagnostic_path,L"ab");if(f){SYSTEMTIME now;GetLocalTime(&now);
        void *address=exception&&exception->ExceptionRecord?exception->ExceptionRecord->ExceptionAddress:NULL;HMODULE module=NULL;wchar_t wide[MAX_PATH]={0};char path[MAX_PATH*3]={0};
        if(address&&GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,(LPCWSTR)address,&module)){
            GetModuleFileNameW(module,wide,MAX_PATH);WideCharToMultiByte(CP_UTF8,0,wide,-1,path,sizeof path,NULL,NULL);
        }
        fprintf(f,"%04u-%02u-%02uT%02u:%02u:%02u.%03u pid=%lu unhandled_exception code=0x%08lx address=%p module=%s base=%p\r\n",
                now.wYear,now.wMonth,now.wDay,now.wHour,now.wMinute,now.wSecond,now.wMilliseconds,
                GetCurrentProcessId(),exception&&exception->ExceptionRecord?(unsigned long)exception->ExceptionRecord->ExceptionCode:0ul,
                address,path[0]?path:"unknown",module);
        fflush(f);fclose(f);}
    return EXCEPTION_EXECUTE_HANDLER;
}
static HFONT body_font,title_font;
static HBRUSH paper,canvas,accent;
static LRESULT CALLBACK panel_proc(HWND hwnd,UINT msg,WPARAM wp,LPARAM lp){
    if(msg==WM_COMMAND||msg==WM_CTLCOLORSTATIC||msg==WM_DRAWITEM||msg==WM_NOTIFY)
        return SendMessageW(GetParent(hwnd),msg,wp,lp);
    return DefWindowProcW(hwnd,msg,wp,lp);
}
static wchar_t *to_wide(const char *s){int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s,-1,NULL,0);if(n<=0)return NULL;wchar_t *w=calloc((size_t)n,sizeof *w);if(w)MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s,-1,w,n);return w;}
static int from_wide(HWND h,char *out,size_t cap){int n=GetWindowTextLengthW(h)+1;wchar_t *w=calloc((size_t)n,sizeof *w);if(!w)return 0;GetWindowTextW(h,w,n);int k=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,w,-1,out,(int)cap,NULL,NULL);free(w);return k>0;}
static void set_text(HWND h,const char *s){wchar_t *w=to_wide(s);if(w){SetWindowTextW(h,w);free(w);}}
static HWND add_control(HWND parent,const wchar_t *cls,const wchar_t *text,DWORD style,int id,int x,int y,int w,int h){if(id==CID_LOGIN||id==CID_SAVE||id==CID_SEND)style=(style&~BS_TYPEMASK)|BS_OWNERDRAW;HWND c=CreateWindowExW(!wcscmp(cls,L"EDIT")?WS_EX_CLIENTEDGE:0,cls,text,WS_CHILD|WS_VISIBLE|style,x,y,w,h,parent,(HMENU)(INT_PTR)id,GetModuleHandleW(NULL),NULL);SendMessageW(c,WM_SETFONT,(WPARAM)body_font,TRUE);return c;}
static void notice(const char *text){set_text(status_label,text);}
static int review_needed,history_valid,empty_history;
static void update_send_label(void){
    if(send_button)SetWindowTextW(send_button,review_needed?(english_ui?L"Review":L"核对记录"):(english_ui?L"Send":L"发送"));
}
static void require_history(int pending){
    review_needed=pending;
    EnableWindow(listbox,!pending);
    EnableWindow(new_chat_button,!pending);
    update_send_label();
}
static void apply_language(void){
    if(language_button)SetWindowTextW(language_button,english_ui?L"中文":L"English");
    if(settings_button)SetWindowTextW(settings_button,english_ui?L"Connection settings":L"连接设置");
    if(site_heading)SetWindowTextW(site_heading,english_ui?L"Connection settings":L"连接设置");
    if(site_address_label)SetWindowTextW(site_address_label,english_ui?L"HTTPS site and port     https://192.0.2.1:8443":L"HTTPS 地址和端口     https://192.0.2.1:8443");
    if(pin_label)SetWindowTextW(pin_label,english_ui?L"SHA-256 certificate fingerprint":L"SHA-256 证书指纹");
    if(site_hint)SetWindowTextW(site_hint,english_ui?L"For self-signed IPv4 sites, enter the independently verified 64-character fingerprint. Trusted certificates may leave this blank.":L"自签 IPv4 站点填写独立核验的 64 位指纹。系统信任的证书可留空。");
    if(save_site_button)SetWindowTextW(save_site_button,english_ui?L"Save and connect":L"保存并连接");
    if(login_heading)SetWindowTextW(login_heading,english_ui?L"Sign in":L"登录");
    if(login_hint)SetWindowTextW(login_hint,english_ui?L"Sign in with your organization account. First sign-in may ask you to set up MFA.":L"使用组织账号登录。首次登录可能需要绑定 MFA 验证器。");
    if(user_label)SetWindowTextW(user_label,english_ui?L"Username":L"用户名");
    if(pass_label)SetWindowTextW(pass_label,english_ui?L"Password":L"密码");
    if(mfa_label)SetWindowTextW(mfa_label,english_ui?L"MFA code, if enrolled":L"MFA 验证码（如已启用）");
    if(login_button)SetWindowTextW(login_button,english_ui?L"Sign in":L"登录");
    if(mfa_button)SetWindowTextW(mfa_button,english_ui?L"Confirm MFA":L"确认 MFA");
    if(dashboard_button)SetWindowTextW(dashboard_button,english_ui?L"Open Dashboard":L"打开 Dashboard");
    if(logout_button)SetWindowTextW(logout_button,english_ui?L"Sign out":L"退出登录");
    if(new_chat_button)SetWindowTextW(new_chat_button,english_ui?L"New conversation":L"新建会话");
    if(sources_button)SetWindowTextW(sources_button,english_ui?L"View sources":L"查看引用");
#ifdef COMMUNITY_PORTAL
    SetWindowTextW(conversation_title,english_ui?L"Conversations":L"对话列表");
#else
    SetWindowTextW(conversation_title,english_ui?L"Conversations     [P] Portal     [C] Channel     [A] Agent":L"对话列表     [P] Portal     [C] 频道     [A] Agent");
#endif
    update_send_label();
}
static void clear_session(void){history_valid=0;clear_sources();require_history(0);if(IsWindow(transcript)){SetWindowTextW(transcript,L"");SetWindowTextW(composer,L"");}SecureZeroMemory(history,sizeof history);app.principal_id[0]=0;memset(app.cookie,0,sizeof app.cookie);memset(app.csrf,0,sizeof app.csrf);app.authenticated=app.mfa_setup=0;memset(conversation,0,sizeof conversation);}
static void api_logout(void){clear_sources();if(app.authenticated){cx_native_response r={0};cx_native_post(&app,cx_native_transport_windows,app.mfa_setup?"/portal/api/auth/logout":"/portal/api/agent/release","{}",&r);}clear_session();}
/* Keep the current response in memory so language changes need no network round trip. */
static void message_block(cx_json *json,size_t row,int kind,int mine,int agent,const char *name,const char *time,const char *body){
    if(!body || !*body)return;
    const char *role=mine?(english_ui?"You":"我"):agent?"Agent":(english_ui?"User":"用户");
    char header[1024];
    snprintf(header,sizeof header,"%s  ·  %s%s%s\r",role,*name?name:"—",*time?"     ":"",time);
    PARAFORMAT2 para={0};
    para.cbSize=sizeof para;
    para.dwMask=PFM_ALIGNMENT|PFM_STARTINDENT|PFM_RIGHTINDENT|PFM_SPACEBEFORE;
    para.wAlignment=mine?PFA_RIGHT:PFA_LEFT;
    para.dxStartIndent=mine?1080:180;
    para.dxRightIndent=mine?180:1080;
    para.dySpaceBefore=150;
    SendMessageW(transcript,EM_SETPARAFORMAT,0,(LPARAM)&para);
    append_rich(header,1,0,mine?RGB(0,109,91):agent?RGB(28,85,166):RGB(112,67,140));
    para.dySpaceBefore=35;
    SendMessageW(transcript,EM_SETPARAFORMAT,0,(LPARAM)&para);
    append_markdown(body);
    if(json&&kind==0&&!mine){
        char source[96]={0};cx_message_field(json,row,"answer_source",source,sizeof source);
        if(*source){const char *label=(!strcmp(source,"KNOWLEDGE_GROUNDED")||!strcmp(source,"KNOWLEDGE_EXTRACTS"))?(english_ui?"Knowledge base match":"命中知识库"):
            !strcmp(source,"MODEL_SUPPLEMENT")?(english_ui?"No knowledge hit · general model answer":"未命中知识库 · 模型通用回答"):
            !strcmp(source,"MIXED_SOURCES")?(english_ui?"Knowledge hit · partly supplemented by model":"命中知识库 · 部分内容由模型补充"):
            !strcmp(source,"INSUFFICIENT_KNOWLEDGE")?(english_ui?"No knowledge match · answer unavailable":"未命中知识库 · 无法生成回答"):
            (english_ui?"Answer source":"回答来源");char line[256];snprintf(line,sizeof line,"  [%s]\r",label);append_rich(line,1,0,RGB(23,105,210));}
        size_t citations=cx_show_citations(source)?cx_json_get(json,row,"citations"):json->count;
        if(citations<json->count&&json->tokens[citations].type=='[')for(unsigned i=0;i<json->tokens[citations].children&&citation_count<256;i++){
            size_t item=cx_json_child(json,citations,i);citation_link *link=&citation_links[citation_count++];memset(link,0,sizeof *link);
            cx_message_field(json,item,"entity_id",link->id,sizeof link->id);
            size_t version=cx_json_get(json,item,"digest");
            if(version<json->count&&!cx_json_text(json,version,link->digest,sizeof link->digest))link->id[0]=0;
            cx_message_field(json,item,"title",link->title,sizeof link->title);
            char line[800];
            snprintf(line,sizeof line,"  [%u] %s · %s",i+1,english_ui?"Open source":"查看原文",*link->title?link->title:link->id);
            link->first=caret();
            append_rich(line,2,0,RGB(0,87,160));
            link->last=caret();
            append_rich("\r",0,0,RGB(15,32,51));
        }
    }
}
static void render_messages(int acknowledge){
    history_valid=0;empty_history=0;
    cx_json_token *tokens=calloc(20000,sizeof *tokens);
    char *body=malloc(CX_NATIVE_RESPONSE_MAX);
    cx_json j;
    clear_sources();
    SendMessageW(transcript,WM_SETREDRAW,FALSE,0);
    SendMessageW(transcript,EM_SETREADONLY,FALSE,0);
    SetWindowTextW(transcript,L"");
    if(!history[0])goto done;
    if(!tokens||!body||!cx_json_parse(&j,history,strlen(history),tokens,20000))goto invalid;
    if(!cx_messages(j,&app,current_type,current_name,conversation,body,message_block))goto invalid;
    history_valid=1;
    if(acknowledge)cx_ack_history(&app,cx_native_transport_windows,current_type,current_id,&j);
    empty_history=!GetWindowTextLengthW(transcript);
    if(empty_history)SetWindowTextW(transcript,english_ui?L"No messages":L"暂无消息");
    goto done;
invalid:
    clear_sources();
    SetWindowTextW(transcript,english_ui?L"Invalid server response":L"无法读取会话记录");
done:
    if(history_valid&&citation_count)ShowWindow(sources_button,SW_SHOW);
    free(tokens);free(body);
    SendMessageW(transcript,EM_SETREADONLY,TRUE,0);
    SendMessageW(transcript,WM_VSCROLL,SB_BOTTOM,0);
    SendMessageW(transcript,WM_SETREDRAW,TRUE,0);
    RedrawWindow(transcript,NULL,NULL,RDW_INVALIDATE|RDW_ERASE|RDW_FRAME|RDW_UPDATENOW);
}
static void refresh_messages(void){
    cx_native_response r={0};char path[512];
    if(!strcmp(current_type,"portal"))strcpy(path,"/portal/api/chat/history");
    else if(!strcmp(current_type,"channel"))snprintf(path,sizeof path,"/portal/api/desktop/channels/%s/messages",current_id);
    else snprintf(path,sizeof path,"/portal/api/desktop/agents/%s/turns",current_id);
    if(cx_native_get(&app,cx_native_transport_windows,path,&r)&&r.status==200)strcpy(history,r.body);
    else {history[0]=0;notice(english_ui?"Conversation unavailable. Check access and network.":"无法加载会话，请检查权限和网络。");}
    render_messages(1);
}
static void add_target(const char *type,const char *id,const char *name,const char *label){if(target_count>=512)return;list_target *t=&targets[target_count++];snprintf(t->type,sizeof t->type,"%s",type);snprintf(t->id,sizeof t->id,"%s",id);snprintf(t->name,sizeof t->name,"%s",name);wchar_t *w=to_wide(label);if(w){SendMessageW(listbox,LB_ADDSTRING,0,(LPARAM)w);free(w);}}
static void populate_targets(void){
#ifndef COMMUNITY_PORTAL
    if(!app.principal_id[0]){
        cx_native_response me={0};cx_json_token t[128];cx_json j;
        if(cx_native_get(&app,cx_native_transport_windows,"/portal/api/continuity/session",&me) &&
           me.status==200 && cx_json_parse(&j,me.body,strlen(me.body),t,128))
            cx_message_field(&j,0,"principal_id",app.principal_id,sizeof app.principal_id);
    }
#endif
    target_count=0;SendMessageW(listbox,LB_RESETCONTENT,0,0);add_target("portal","","Portal","[P] Portal");
    cx_native_response sessions={0};if(cx_native_get(&app,cx_native_transport_windows,"/portal/api/chat/sessions",&sessions)&&sessions.status==200){cx_json_token *a=calloc(10000,sizeof *a);cx_json j;if(a&&cx_json_parse(&j,sessions.body,strlen(sessions.body),a,10000)){size_t rows=cx_json_get(&j,0,"sessions");for(unsigned i=0;rows<j.count&&i<j.tokens[rows].children;i++){size_t row=cx_json_child(&j,rows,i);char id[256],name[256],label[512];if(!cx_json_text(&j,cx_json_get(&j,row,"workspace_id"),id,sizeof id))continue;if(!cx_json_text(&j,cx_json_get(&j,row,"name"),name,sizeof name))snprintf(name,sizeof name,"%s",id);snprintf(label,sizeof label,"[P] %.480s",name);add_target("portal",id,name,label);}}free(a);}
#ifndef COMMUNITY_PORTAL
    cx_native_response r={0};if(cx_native_get(&app,cx_native_transport_windows,"/portal/api/desktop/access",&r)&&r.status==200){cx_json_token t[128];cx_json j;if(cx_json_parse(&j,r.body,strlen(r.body),t,128)){
        size_t direct=cx_json_get(&j,0,"direct");int allow_direct=direct<j.count&&r.body[j.tokens[direct].start]=='t';
        size_t enabled=cx_json_get(&j,0,"channels");if(enabled<j.count&&r.body[j.tokens[enabled].start]=='t'){if(cx_native_get(&app,cx_native_transport_windows,"/portal/api/desktop/channels",&r)&&r.status==200){cx_json_token *a=calloc(8000,sizeof *a);cx_json q;if(a&&cx_json_parse(&q,r.body,strlen(r.body),a,8000)){size_t rows=cx_json_get(&q,0,"items");for(unsigned i=0;rows<q.count&&i<q.tokens[rows].children;i++){size_t row=cx_json_child(&q,rows,i);char id[256],name[256],label[520];if(cx_json_text(&q,cx_json_get(&q,row,"channel_id"),id,sizeof id)){if(!cx_json_text(&q,cx_json_get(&q,row,"channel_name"),name,sizeof name))snprintf(name,sizeof name,"%s",id);snprintf(label,sizeof label,"[C] %.480s",name);add_target("channel",id,name,label);}}}free(a);}}
        if(allow_direct){if(cx_native_get(&app,cx_native_transport_windows,"/portal/api/desktop/agents",&r)&&r.status==200){cx_json_token *a=calloc(8000,sizeof *a);cx_json q;if(a&&cx_json_parse(&q,r.body,strlen(r.body),a,8000)){size_t rows=cx_json_get(&q,0,"agents");for(unsigned i=0;rows<q.count&&i<q.tokens[rows].children;i++){size_t row=cx_json_child(&q,rows,i);char id[256],name[256],label[520];if(cx_json_text(&q,cx_json_get(&q,row,"agent_id"),id,sizeof id)){if(!cx_json_text(&q,cx_json_get(&q,row,"display_name"),name,sizeof name))snprintf(name,sizeof name,"%s",id);snprintf(label,sizeof label,"[A] %.480s",name);add_target("agent",id,name,label);}}}free(a);}}
    }}
#endif
    SendMessageW(listbox,LB_SETCURSEL,0,0);strcpy(current_type,"portal");current_id[0]=0;refresh_messages();}
static void select_target(void){
    int i=(int)SendMessageW(listbox,LB_GETCURSEL,0,0);
    if(i<0||(unsigned)i>=target_count)return;
    const list_target *next=&targets[i];
    if(!strcmp(next->type,"portal")&&next->id[0]){
        char q[600],body[800];
        if(!cx_native_quote(next->id,q,sizeof q))return;
        snprintf(body,sizeof body,"{\"workspace_id\":%s}",q);
        cx_native_response r={0};
        if(!cx_native_post(&app,cx_native_transport_windows,"/portal/api/chat/switch",body,&r)||r.status!=200){
            for(unsigned k=0;k<target_count;k++)
                if(!strcmp(targets[k].id,current_id)&&!strcmp(targets[k].type,current_type))
                    SendMessageW(listbox,LB_SETCURSEL,k,0);
            notice(english_ui?"Could not switch conversation":"切换会话失败");
            return;
        }
    }
    strcpy(current_type,next->type);
    strcpy(current_id,next->id);
    strcpy(current_name,next->name);
    conversation[0]=0;
    refresh_messages();
}
static void new_chat(void){
    cx_native_response r={0};
    if(!cx_native_post(&app,cx_native_transport_windows,"/portal/api/chat/new","{\"expert\":\"general\"}",&r)){
        notice(english_ui?"Could not reach the conversation service":"无法连接会话服务");return;
    }
    if(r.status<200||r.status>=300){
        char error[192]={0},code[96]={0};cx_json_token t[128];cx_json j;
        if(cx_json_parse(&j,r.body,strlen(r.body),t,128)){cx_json_text(&j,cx_json_get(&j,0,"error"),error,sizeof error);cx_json_text(&j,cx_json_get(&j,0,"code"),code,sizeof code);}
        if(*error)notice(error);else {char text[160];snprintf(text,sizeof text,english_ui?"Could not start conversation (HTTP %d)":"新建会话失败（HTTP %d）",r.status);notice(text);}
        if(*code)cx_native_diagnostic_code(code,(unsigned long)r.status);return;
    }
    cx_json_token t[128];cx_json j;char created[256]={0};
    if(!cx_json_parse(&j,r.body,strlen(r.body),t,128)||!cx_json_text(&j,cx_json_get(&j,0,"workspace_id"),created,sizeof created)||!created[0]){
        notice(english_ui?"Conversation response is incomplete":"新建会话响应不完整");return;
    }
    strcpy(current_type,"portal");snprintf(current_id,sizeof current_id,"%s",created);snprintf(current_name,sizeof current_name,"%s",english_ui?"New conversation":"新会话");
    populate_targets();
    for(unsigned i=0;i<target_count;i++)if(!strcmp(targets[i].id,created)){SendMessageW(listbox,LB_SETCURSEL,i,0);break;}
    strcpy(current_type,"portal");snprintf(current_id,sizeof current_id,"%s",created);snprintf(current_name,sizeof current_name,"%s",english_ui?"New conversation":"新会话");conversation[0]=0;refresh_messages();
}
static void set_site_panel(int visible){
    ShowWindow(site_panel,visible?SW_SHOW:SW_HIDE);
    int chat=app.authenticated&&!app.mfa_setup;
    ShowWindow(login_panel,!visible&&!chat?SW_SHOW:SW_HIDE);
    ShowWindow(app_panel,!visible&&chat?SW_SHOW:SW_HIDE);
    SetFocus(visible?site_entry:chat?composer:user_entry);
}
static void toggle_site(void){
    if(!login_busy && !chat_busy)set_site_panel(!IsWindowVisible(site_panel)||!app.origin[0]);
}
static void save_site(void){char url[280],pin[80],value[360];if(!from_wide(site_entry,url,sizeof url)||!from_wide(pin_entry,pin,sizeof pin)||!connection_value(value,url,pin)){notice("站点或指纹格式不正确 / Check the HTTPS site and fingerprint format.");return;}
    if(!settings_path[0]){MessageBoxW(window_ref,L"请将完整 ZIP 解压到可写目录。\nExtract the ZIP to a writable folder.",L"川序 Desktop",MB_OK|MB_ICONERROR);return;}
    wchar_t tmp[MAX_PATH];swprintf(tmp,MAX_PATH,L"%ls.%lu",settings_path,GetCurrentProcessId());HANDLE f=CreateFileW(tmp,GENERIC_WRITE,0,NULL,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);DWORD written=0;int ok=f!=INVALID_HANDLE_VALUE&&WriteFile(f,value,(DWORD)strlen(value),&written,NULL)&&written==strlen(value);if(f!=INVALID_HANDLE_VALUE)CloseHandle(f);if(!ok||!MoveFileExW(tmp,settings_path,MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)){DeleteFileW(tmp);MessageBoxW(window_ref,L"无法保存站点设置 / Cannot save site settings",L"川序 Desktop",MB_OK|MB_ICONERROR);return;}
    int remote=1;if(app.authenticated){
        cx_native_response r={0};
        remote=cx_native_post(&app,cx_native_transport_windows,app.mfa_setup?"/portal/api/auth/logout":"/portal/api/agent/release","{}",&r) && r.status==200;
        clear_session();
    }
    SetWindowTextW(pass_entry,L"");SetWindowTextW(mfa_entry,L"");ShowWindow(mfa_button,SW_HIDE);
    if(!configure_site(value)){notice("站点或指纹格式不正确 / Invalid HTTPS site or fingerprint.");MessageBoxW(window_ref,L"站点或指纹格式不正确。\nInvalid HTTPS site or fingerprint.",L"川序 Desktop",MB_OK|MB_ICONERROR);return;}snprintf(app.origin,sizeof app.origin,"%s",origin);snprintf(app.host,sizeof app.host,"%s",site_host);app.port=site_port;snprintf(app.pin,sizeof app.pin,"%s",site_pin);EnableWindow(login_button,TRUE);ShowWindow(app_panel,SW_HIDE);ShowWindow(login_panel,SW_SHOW);set_site_panel(0);const char *saved_notice=remote?"站点已保存，使用组织账号登录 / Site saved. Sign in with your organization account.":"站点已保存，但旧站点注销未确认 / Site saved. Sign-out from the previous site was not confirmed.";notice(saved_notice);MessageBoxW(window_ref,remote?L"站点连接信息已保存。现在可以登录。\nSite connection saved. You can sign in now.":L"站点已保存，但旧站点注销未确认。\nSite saved, but the previous-site logout was not confirmed.",L"川序 Desktop",MB_OK|MB_ICONINFORMATION);}
static DWORD WINAPI login_worker(LPVOID value){login_job *job=value;cx_native_diagnostic("login_request_started");job->success=cx_native_login(&app,cx_native_transport_windows,job->username,job->password,job->mfa,job->error,sizeof job->error);SecureZeroMemory(job->password,sizeof job->password);cx_native_diagnostic(job->success?"login_request_succeeded":"login_request_failed");if(!PostMessageW(window_ref,WM_LOGIN_FINISHED,0,(LPARAM)job)){cx_native_diagnostic("login_result_post_failed");SecureZeroMemory(job,sizeof *job);free(job);InterlockedExchange(&login_busy,0);}return 0;}
static void finish_login(login_job *job){InterlockedExchange(&login_busy,0);EnableWindow(login_button,TRUE);SetCursor(LoadCursorW(NULL,MAKEINTRESOURCEW(32512)));
    cx_native_diagnostic(job->success?"login_result_received_success":"login_result_received_failure");
    if(!job->success){notice(job->error[0]?job->error:"登录失败，请检查账号并查看站点状态 / Sign-in failed. Check the account and site status.");SecureZeroMemory(job,sizeof *job);free(job);return;}
    SetWindowTextW(pass_entry,L"");SetWindowTextW(mfa_entry,L"");ShowWindow(login_panel,SW_HIDE);ShowWindow(app_panel,SW_SHOW);
    if(app.mfa_setup){cx_native_diagnostic("mfa_setup_started");set_site_panel(0);ShowWindow(mfa_button,SW_SHOW);EnableWindow(login_button,FALSE);SetFocus(mfa_entry);cx_native_response r={0};if(cx_native_post(&app,cx_native_transport_windows,"/portal/api/auth/mfa/enroll","{\"reason\":\"Native Desktop first sign-in MFA setup\"}",&r)&&r.status==200){cx_json_token t[128];cx_json j;if(cx_json_parse(&j,r.body,strlen(r.body),t,128)){cx_json_text(&j,cx_json_get(&j,0,"factor_id"),mfa_factor,sizeof mfa_factor);char secret[128]={0},text[300];cx_json_text(&j,cx_json_get(&j,0,"secret"),secret,sizeof secret);snprintf(text,sizeof text,"MFA key %s. Add it to your authenticator, enter a code, then select Confirm MFA.",secret);notice(text);SecureZeroMemory(secret,sizeof secret);}}else notice("MFA setup unavailable");cx_native_diagnostic("mfa_setup_request_finished");SecureZeroMemory(job,sizeof *job);free(job);return;}
    SetFocus(composer);notice(english_ui?"Connected":"已连接");cx_native_diagnostic("post_login_target_population_started");populate_targets();cx_native_diagnostic("post_login_target_population_finished");SecureZeroMemory(job,sizeof *job);free(job);}
static void login(void){if(InterlockedCompareExchange(&login_busy,1,0)!=0)return;login_job *job=calloc(1,sizeof *job);if(!job){InterlockedExchange(&login_busy,0);notice("内存不足，无法开始登录 / Not enough memory to start sign-in.");return;}
    if(!from_wide(user_entry,job->username,sizeof job->username)||!from_wide(pass_entry,job->password,sizeof job->password)||!from_wide(mfa_entry,job->mfa,sizeof job->mfa)){InterlockedExchange(&login_busy,0);notice("输入内容无法读取，请重新填写 / Could not read the fields. Please enter them again.");free(job);return;}
    if(!job->username[0]||!job->password[0]){int missing_user=!job->username[0];InterlockedExchange(&login_busy,0);notice("请填写用户名和密码。首次登录如需 MFA，按提示设置 / Enter your username and password. First sign-in may ask you to set up MFA.");SecureZeroMemory(job,sizeof *job);free(job);SetFocus(missing_user?user_entry:pass_entry);return;}
    EnableWindow(login_button,FALSE);SetCursor(LoadCursorW(NULL,MAKEINTRESOURCEW(32514)));notice("正在验证站点并登录，请稍候… / Checking the HTTPS site and signing in…");UpdateWindow(window_ref);
    HANDLE thread=CreateThread(NULL,0,login_worker,job,0,NULL);if(!thread){EnableWindow(login_button,TRUE);SetCursor(LoadCursorW(NULL,MAKEINTRESOURCEW(32512)));InterlockedExchange(&login_busy,0);notice("无法启动登录请求 / Could not start the sign-in request.");SecureZeroMemory(job,sizeof *job);free(job);return;}CloseHandle(thread);}
static void confirm_mfa(void){if(!app.mfa_setup||!mfa_factor[0])return;char code[128],quoted[300],body[600];if(!from_wide(mfa_entry,code,sizeof code)||!cx_native_quote(code,quoted,sizeof quoted))return;SecureZeroMemory(code,sizeof code);snprintf(body,sizeof body,"{\"factor_id\":\"%s\",\"code\":%s,\"reason\":\"Native Desktop MFA setup confirmation\"}",mfa_factor,quoted);cx_native_response r={0};if(!cx_native_post(&app,cx_native_transport_windows,"/portal/api/auth/mfa/confirm",body,&r)||r.status!=200){notice("MFA confirmation failed");return;}app.mfa_setup=0;SecureZeroMemory(mfa_factor,sizeof mfa_factor);SetWindowTextW(mfa_entry,L"");ShowWindow(mfa_button,SW_HIDE);EnableWindow(login_button,TRUE);set_site_panel(0);notice("MFA setup complete");populate_targets();}
/* Only the window thread touches RichEdit. Keep incomplete Markdown lines
 * until the next SSE event, then replace the preview with persisted history. */
static char incoming[CX_NATIVE_RESPONSE_MAX];
static size_t received,shown;
static chat_job *completed;
static int preview_started;
static void transcript_end(void){
    SendMessageW(transcript,EM_SETREADONLY,FALSE,0);
    CHARRANGE range={-1,-1};
    SendMessageW(transcript,EM_EXSETSEL,0,(LPARAM)&range);
}
static void transcript_update(void){
    SendMessageW(transcript,EM_SETREADONLY,TRUE,0);
    SendMessageW(transcript,WM_VSCROLL,SB_BOTTOM,0);
    UpdateWindow(transcript);
}
static void show_pending(const char *message){
    transcript_end();
    if(history_valid && empty_history)SetWindowTextW(transcript,L"");
    message_block(NULL,0,1,1,0,app.username,english_ui?"Sending…":"发送中…",message);
    transcript_update();
}
void cx_desktop_token(const char *part){
    SendMessageW(window_ref,WM_CHAT_TOKEN,0,(LPARAM)part);
}
static void history_path(char *path,size_t size){
    if(!strcmp(current_type,"portal"))snprintf(path,size,"/portal/api/chat/history");
    else if(!strcmp(current_type,"channel"))snprintf(path,size,"/portal/api/desktop/channels/%s/messages",current_id);
    else snprintf(path,size,"/portal/api/desktop/agents/%s/turns",current_id);
}
static DWORD WINAPI send_worker(LPVOID value){
    chat_job *job=value;
    job->success=cx_native_post(&job->client,cx_native_transport_windows,job->path,job->body,&job->response);
    int uncertain=!job->success || job->response.status>=500;
    /* GET only. Never repeat a POST after a timeout or disconnect. */
    int accepted=job->success && job->response.status>=200 && job->response.status<300;
    int attempts=job->portal && (uncertain || accepted)?3:1;
    for(int i=0;i<attempts;i++){
        if(i)Sleep(1200*i);
        int fetched=cx_native_get(&job->client,cx_native_transport_windows,job->history_path,&job->page);
        job->loaded=fetched && job->page.status==200;
        if(!fetched || job->page.status>=500)continue;
        if(!job->loaded)break;
        if(!uncertain || !job->portal)break;
        if(cx_history_pair(job->before,job->page.body,job->prompt)){
            job->reconciled=1;break;
        }
    }
    if(!PostMessageW(window_ref,WM_CHAT_FINISHED,0,(LPARAM)job)){
        SecureZeroMemory(job,sizeof *job);free(job);InterlockedExchange(&chat_busy,0);
    }
    return 0;
}
static void set_sending(int busy){
    HWND controls[]={send_button,listbox,composer,new_chat_button,logout_button,settings_button,language_button};
    for(unsigned i=0;i<sizeof controls/sizeof *controls;i++)EnableWindow(controls[i],!busy);
}
static void finish_send(chat_job *job){
    int acknowledged=job->success && job->response.status>=200 && job->response.status<300;
    int uncertain=!job->success || job->response.status>=500;
    KillTimer(window_ref,CHAT_PAINT);
    completed=NULL;
    SecureZeroMemory(incoming,received);
    received=shown=0;preview_started=0;
    InterlockedExchange(&chat_busy,0);
    set_sending(0);
    if(job->loaded && job->page.body[0])strcpy(history,job->page.body);
    else history[0]=0;
    render_messages(1);
    if((acknowledged || job->reconciled) && history_valid){
        notice(job->reconciled?(english_ui?"Answer confirmed in history":"已从记录确认回答"):
                                (english_ui?"Answer received":"回答已返回"));
    }else if(!uncertain && !acknowledged){
        char error[256]={0};cx_json_token t[128];cx_json j;
        if(cx_json_parse(&j,job->response.body,strlen(job->response.body),t,128)){
            cx_message_field(&j,0,"error",error,sizeof error);
            if(!*error)cx_message_field(&j,0,"detail",error,sizeof error);
        }
        if(!*error)snprintf(error,sizeof error,english_ui?"Request rejected (HTTP %d)":"请求未通过（HTTP %d）",job->response.status);
        set_text(composer,job->prompt);
        notice(error);
    }else{
        require_history(1);
        notice(english_ui?"Cannot confirm the answer. Review before resending.":"暂时无法确认回答，请先核对记录，避免重复发送。");
    }
    SetFocus(review_needed?send_button:composer);
    SecureZeroMemory(job,sizeof *job);free(job);
}
static void paint_answer(void){
    /* Bound each repaint so a large approved event cannot monopolize the UI. */
    size_t start=shown;
    for(size_t i=0;i<3+(received-shown)/4096 && shown<received;i++){
        char *nl=memchr(incoming+shown,'\n',received-shown);
        if(!nl && !completed)break;
        shown=nl?(size_t)(nl-incoming)+1:received;
    }
    if(shown>start){
        char saved=incoming[shown];incoming[shown]=0;
        transcript_end();
        if(!preview_started){
            message_block(NULL,0,1,0,1,"Portal","",incoming+start);
            preview_started=1;
            notice(english_ui?"Receiving answer…":"正在接收回答…");
        }else append_markdown(incoming+start);
        transcript_update();
        incoming[shown]=saved;
    }
    if(completed && shown==received)finish_send(completed);
    else if(shown==received || shown==start)KillTimer(window_ref,CHAT_PAINT);
}
static void send_message(void){
    if(chat_busy || !app.authenticated || app.mfa_setup)return;
    if(review_needed){
        refresh_messages();
        if(history_valid){
            require_history(0);
            notice(english_ui?"Review history before resending.":"请核对历史，已提交的消息请勿重发。");
        }
        return;
    }
    if(InterlockedCompareExchange(&chat_busy,1,0)!=0)return;
    char message[48000],quoted[50000];
    if(!from_wide(composer,message,sizeof message)||!message[0]){InterlockedExchange(&chat_busy,0);notice(english_ui?"Enter a message":"请输入消息");return;}
    if(message[strspn(message," \r\n\t")]==0){InterlockedExchange(&chat_busy,0);return;}
    if(!cx_native_quote(message,quoted,sizeof quoted)){InterlockedExchange(&chat_busy,0);notice(english_ui?"Message is too long":"消息过长");return;}
    chat_job *job=calloc(1,sizeof *job);if(!job){InterlockedExchange(&chat_busy,0);notice(english_ui?"Not enough memory":"内存不足");return;}
    if(!strcmp(current_type,"portal")){strcpy(job->path,"/portal/api/chat/send");snprintf(job->body,sizeof job->body,"{\"message\":%s,\"stream\":true}",quoted);}
    else if(!strcmp(current_type,"channel")){snprintf(job->path,sizeof job->path,"/portal/api/desktop/channels/%s/messages",current_id);snprintf(job->body,sizeof job->body,"{\"body\":%s,\"thread_type\":\"CHANNEL\",\"response_language\":\"en\"}",quoted);}
    else {if(!conversation[0]){InterlockedExchange(&chat_busy,0);free(job);notice(english_ui?"Conversation unavailable. Refresh history first.":"会话不可用，请先刷新记录。");return;}char request[64];snprintf(request,sizeof request,"desktop_%lu_%lu",GetCurrentProcessId(),GetTickCount());snprintf(job->path,sizeof job->path,"/portal/api/desktop/agents/%s/turns",current_id);snprintf(job->body,sizeof job->body,"{\"conversation\":\"%s\",\"request_id\":\"%s\",\"body\":%s,\"language\":\"en\"}",conversation,request,quoted);}
    job->client=app;job->portal=!strcmp(current_type,"portal");
    strcpy(job->prompt,message);strcpy(job->before,history);
    history_path(job->history_path,sizeof job->history_path);
    SecureZeroMemory(message,sizeof message);
    set_sending(1);
    HANDLE thread=CreateThread(NULL,0,send_worker,job,0,NULL);
    if(!thread){
        InterlockedExchange(&chat_busy,0);set_sending(0);
        SecureZeroMemory(job,sizeof *job);free(job);notice(english_ui?"Could not start request":"无法启动发送请求");return;
    }
    CloseHandle(thread);
    SetWindowTextW(composer,L"");
    show_pending(job->prompt);
    notice(english_ui?"Waiting for the answer…":"已提交，正在等待回答…");
}
static struct {HWND handle;WNDPROC original;} edits[6];
static HWND composing;
static LRESULT CALLBACK input_proc(HWND h,UINT msg,WPARAM wp,LPARAM lp){
    if(msg==WM_IME_STARTCOMPOSITION)composing=h;
    if((msg==WM_IME_ENDCOMPOSITION || msg==WM_KILLFOCUS) && composing==h)composing=NULL;
    for(size_t i=0;i<sizeof edits/sizeof *edits;i++)
        if(edits[i].handle==h)return CallWindowProcW(edits[i].original,h,msg,wp,lp);
    return DefWindowProcW(h,msg,wp,lp);
}
static int handle_enter(MSG *m){
    if(m->message!=WM_KEYDOWN || m->wParam!=VK_RETURN)return 0;
    HWND focus=GetFocus();
    if(!focus || focus!=m->hwnd || !IsWindowEnabled(focus))return 0;
    if(focus!=composer && focus!=user_entry && focus!=pass_entry && focus!=mfa_entry &&
       focus!=site_entry && focus!=pin_entry)return 0;
    if(composing==focus){
        TranslateMessage(m);DispatchMessageW(m);return 1;
    }
    if(m->lParam&(1L<<30))return 1;
    if(focus==composer){
        if(GetKeyState(VK_SHIFT)&0x8000)SendMessageW(composer,EM_REPLACESEL,TRUE,(LPARAM)L"\r\n");
        else if(!chat_busy && !review_needed && app.authenticated)send_message();
    }else if(focus==site_entry || focus==pin_entry){
        if(IsWindowEnabled(save_site_button))save_site();
    }else if(!login_busy){
        if(app.mfa_setup && IsWindowVisible(mfa_button))confirm_mfa();
        else if(IsWindowEnabled(login_button))login();
    }
    return 1;
}
static LRESULT CALLBACK window_proc(HWND hwnd,UINT msg,WPARAM wp,LPARAM lp){
    if(msg==WM_CHAT_TOKEN){
        const char *part=(const char*)lp;
        size_t n=strlen(part);
        if(app.authenticated && chat_busy && n<sizeof incoming-received){
            memcpy(incoming+received,part,n+1);received+=n;
            SetTimer(hwnd,CHAT_PAINT,20,NULL);
        }
        return 0;
    }
    if(msg==WM_TIMER && wp==CHAT_PAINT){paint_answer();return 0;}
    if(msg==WM_CHAT_FINISHED){
        completed=(chat_job*)lp;
        if(!received || !completed->success || !SetTimer(hwnd,CHAT_PAINT,20,NULL))finish_send(completed);
        else paint_answer();
        return 0;
    }
    if(msg==WM_CITATION){
        if((unsigned)lp!=citation_generation||wp>=citation_count||!history_valid||
           !app.authenticated||strcmp(current_type,"portal"))return 0;
        if(InterlockedCompareExchange(&chat_busy,0,0)){
            notice(english_ui?"Wait for the answer before opening a source":"请等待回答完成后再查看引用");
            return 0;
        }
        notice(english_ui?"Loading source…":"正在加载引用原文…");
        UpdateWindow(status_label);
        show_citation(&citation_links[wp]);
        return 0;
    }
    if(msg==WM_CTLCOLORSTATIC&&(HWND)lp!=transcript){
        HDC dc=(HDC)wp;int header=GetParent((HWND)lp)==hwnd;
        SetTextColor(dc,header?RGB(235,248,255):RGB(15,32,51));SetBkMode(dc,OPAQUE);SetBkColor(dc,header?RGB(15,32,51):RGB(247,248,250));
        return (LRESULT)(header?canvas:paper);
    }
    if(msg==WM_DRAWITEM){
        DRAWITEMSTRUCT *d=(DRAWITEMSTRUCT*)lp;wchar_t text[100];
        GetWindowTextW(d->hwndItem,text,100);
        FillRect(d->hDC,&d->rcItem,(d->itemState&(ODS_SELECTED|ODS_DISABLED))?canvas:accent);
        SetBkMode(d->hDC,TRANSPARENT);SetTextColor(d->hDC,RGB(255,255,255));
        DrawTextW(d->hDC,text,-1,&d->rcItem,DT_CENTER|DT_VCENTER|DT_SINGLELINE);
        if(d->itemState&ODS_FOCUS)DrawFocusRect(d->hDC,&d->rcItem);
        return TRUE;
    }
    if(msg==WM_LOGIN_FINISHED){finish_login((login_job*)lp);return 0;}if(msg==WM_PAINT){PAINTSTRUCT ps;HDC dc=BeginPaint(hwnd,&ps);if(brand_icon)DrawIconEx(dc,28,18,brand_icon,48,48,0,NULL,DI_NORMAL);EndPaint(hwnd,&ps);return 0;}if(msg==WM_CLOSE){cx_native_diagnostic("window_close_message");if(InterlockedCompareExchange(&chat_busy,0,0)){notice(english_ui?"Wait for the current answer before closing":"请等待当前回答完成后再关闭");return 0;}}if((msg==WM_WTSSESSION_CHANGE&&(wp==WTS_SESSION_LOCK||wp==WTS_REMOTE_DISCONNECT||wp==WTS_CONSOLE_DISCONNECT))||(msg==WM_POWERBROADCAST&&(wp==PBT_APMSUSPEND||wp==PBT_APMRESUMEAUTOMATIC))){cx_native_diagnostic(msg==WM_WTSSESSION_CHANGE?"session_disconnect_or_lock":"power_suspend_or_resume");ShowWindow(hwnd,SW_HIDE);api_logout();DestroyWindow(hwnd);return TRUE;}
    if(msg==WM_COMMAND && chat_busy && LOWORD(wp)!=CID_DASH)return 0;
    if(msg==WM_COMMAND&&LOWORD(wp)==CID_SOURCES){choose_source();return 0;}
    if(msg==WM_COMMAND){switch(LOWORD(wp)){case CID_LANG:english_ui=!english_ui;apply_language();if(history[0])render_messages(0);return 0;case CID_SAVE:save_site();return 0;case CID_SETTINGS:toggle_site();return 0;case CID_LOGIN:login();return 0;case CID_MFA_CONFIRM:confirm_mfa();return 0;case CID_LIST:if(HIWORD(wp)==LBN_SELCHANGE)select_target();return 0;case CID_SEND:send_message();return 0;case CID_NEW_CHAT:new_chat();return 0;case CID_DASH:{wchar_t url[360];swprintf(url,360,L"%S/app",app.origin);ShellExecuteW(hwnd,L"open",url,NULL,NULL,SW_SHOWNORMAL);return 0;}case CID_LOGOUT:api_logout();ShowWindow(app_panel,SW_HIDE);ShowWindow(login_panel,SW_SHOW);notice(english_ui?"Signed out":"已退出登录");return 0;}}
    if(msg==WM_DESTROY){cx_native_diagnostic("window_destroyed");WTSUnRegisterSessionNotification(hwnd);PostQuitMessage(0);return 0;}return DefWindowProcW(hwnd,msg,wp,lp);}
static void create_ui(HINSTANCE instance,int show,int connected){WNDCLASSW wc={0};wc.lpfnWndProc=window_proc;wc.hInstance=instance;wc.lpszClassName=L"ChuanxuNativeDesktop";wc.hCursor=LoadCursorW(NULL,MAKEINTRESOURCEW(32512));
    body_font=CreateFontW(-16,0,0,0,400,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Microsoft YaHei UI");
    title_font=CreateFontW(-22,0,0,0,600,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Microsoft YaHei UI");
    canvas=CreateSolidBrush(RGB(15,32,51));paper=CreateSolidBrush(RGB(247,248,250));accent=CreateSolidBrush(RGB(23,105,210));
    wc.hbrBackground=canvas;if(!RegisterClassW(&wc))return;
    WNDCLASSW panel=wc;panel.lpszClassName=L"CxPanel";panel.lpfnWndProc=panel_proc;panel.hbrBackground=paper;
    if(!RegisterClassW(&panel))return;
    WNDCLASSW reading=panel;reading.lpszClassName=L"CxSourceReader";reading.lpfnWndProc=reader_proc;
    if(!RegisterClassW(&reading))return;
    brand_icon=(HICON)LoadImageW(instance,MAKEINTRESOURCEW(1),IMAGE_ICON,48,48,LR_DEFAULTCOLOR);
    window_ref=CreateWindowW(wc.lpszClassName,
#ifdef CX_COMMUNITY_PRODUCT
        CX_COMMUNITY_TITLE,
#else
        L"川序 Desktop",
#endif
        WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX,CW_USEDEFAULT,CW_USEDEFAULT,1040,710,NULL,NULL,instance,NULL);if(!window_ref)return;WTSRegisterSessionNotification(window_ref,NOTIFY_FOR_THIS_SESSION);
    if(brand_icon){SendMessageW(window_ref,WM_SETICON,ICON_BIG,(LPARAM)brand_icon);SendMessageW(window_ref,WM_SETICON,ICON_SMALL,(LPARAM)brand_icon);}
#ifdef CX_COMMUNITY_TITLE
    const wchar_t *heading=CX_COMMUNITY_TITLE L"   5.1.6";
#else
    const wchar_t *heading=L"川序   /   CHUANXU DESKTOP    5.1.6";
#endif
    HWND title=add_control(window_ref,L"STATIC",heading,SS_LEFT,0,88,12,580,34);
    SendMessageW(title,WM_SETFONT,(WPARAM)title_font,TRUE);
    status_label=add_control(window_ref,L"STATIC",connected?L"站点已连接 · 使用组织账号登录 / Site ready · Sign in with your organization account":L"先配置组织 HTTPS 站点，再登录 / Set your organization's HTTPS site before signing in",SS_LEFT,100,88,48,920,41);
    language_button=add_control(window_ref,L"BUTTON",L"",WS_TABSTOP,CID_LANG,676,12,108,34);
    settings_button=add_control(window_ref,L"BUTTON",L"",WS_TABSTOP,CID_SETTINGS,796,12,202,34);
    site_panel=CreateWindowExW(WS_EX_CONTROLPARENT,L"CxPanel",L"",WS_CHILD,0,90,1040,590,window_ref,NULL,instance,NULL);
    site_heading=add_control(site_panel,L"STATIC",L"",SS_LEFT,0,174,54,680,38);
    SendMessageW(site_heading,WM_SETFONT,(WPARAM)title_font,TRUE);
    site_address_label=add_control(site_panel,L"STATIC",L"",SS_LEFT,0,174,125,680,26);
    site_entry=add_control(site_panel,L"EDIT",L"",WS_TABSTOP|ES_AUTOHSCROLL,CID_SITE,174,157,680,42);
    pin_label=add_control(site_panel,L"STATIC",L"",SS_LEFT,0,174,229,680,26);
    pin_entry=add_control(site_panel,L"EDIT",L"",WS_TABSTOP|ES_AUTOHSCROLL|ES_PASSWORD,CID_PIN,174,261,680,42);
    site_hint=add_control(site_panel,L"STATIC",L"",SS_LEFT,0,174,319,680,54);
    save_site_button=add_control(site_panel,L"BUTTON",L"",WS_TABSTOP,CID_SAVE,174,398,680,48);
    set_text(site_entry,origin);set_text(pin_entry,site_pin);
    login_panel=CreateWindowExW(WS_EX_CONTROLPARENT,L"CxPanel",L"",WS_CHILD,0,112,1040,500,window_ref,NULL,instance,NULL);
    login_heading=add_control(login_panel,L"BUTTON",L"",BS_GROUPBOX,0,176,8,688,430);
    login_hint=add_control(login_panel,L"STATIC",L"",SS_LEFT,0,204,44,632,48);
    user_label=add_control(login_panel,L"STATIC",L"",SS_LEFT,0,204,112,632,22);user_entry=add_control(login_panel,L"EDIT",L"",WS_TABSTOP|ES_AUTOHSCROLL,CID_USER,204,138,632,36);
    pass_label=add_control(login_panel,L"STATIC",L"",SS_LEFT,0,204,190,632,22);pass_entry=add_control(login_panel,L"EDIT",L"",WS_TABSTOP|ES_PASSWORD|ES_AUTOHSCROLL,CID_PASS,204,216,632,36);
    mfa_label=add_control(login_panel,L"STATIC",L"",SS_LEFT,0,204,268,632,22);mfa_entry=add_control(login_panel,L"EDIT",L"",WS_TABSTOP|ES_AUTOHSCROLL,CID_MFA,204,294,632,36);
    login_button=add_control(login_panel,L"BUTTON",L"",WS_TABSTOP|BS_DEFPUSHBUTTON,CID_LOGIN,204,352,250,44);mfa_button=add_control(login_panel,L"BUTTON",L"",WS_TABSTOP,CID_MFA_CONFIRM,466,352,250,44);
    app_panel=CreateWindowExW(WS_EX_CONTROLPARENT,L"CxPanel",L"",WS_CHILD,0,90,1040,590,window_ref,NULL,instance,NULL);
#ifndef COMMUNITY_PORTAL
    dashboard_button=add_control(app_panel,L"BUTTON",L"",WS_TABSTOP,CID_DASH,16,6,250,36);
#endif
    logout_button=add_control(app_panel,L"BUTTON",L"",WS_TABSTOP,CID_LOGOUT,278,6,150,36);new_chat_button=add_control(app_panel,L"BUTTON",L"",WS_TABSTOP,CID_NEW_CHAT,438,6,210,36);
    sources_button=add_control(app_panel,L"BUTTON",L"",WS_TABSTOP,CID_SOURCES,660,6,180,36);
    ShowWindow(sources_button,SW_HIDE);
    conversation_title=add_control(app_panel,L"STATIC",L"",SS_LEFT,0,18,51,980,26);
    listbox=add_control(app_panel,L"LISTBOX",L"",WS_TABSTOP|LBS_NOTIFY|WS_VSCROLL|WS_BORDER,CID_LIST,18,82,260,468);
    if(!LoadLibraryW(L"Msftedit.dll")){MessageBoxW(window_ref,L"Windows Rich Edit unavailable",L"Desktop",MB_ICONERROR);DestroyWindow(window_ref);return;}
    transcript=add_control(app_panel,L"RICHEDIT50W",L"",ES_MULTILINE|ES_AUTOVSCROLL|ES_READONLY|WS_VSCROLL|WS_BORDER,CID_TRANSCRIPT,294,82,708,358);
    if(!transcript){DestroyWindow(window_ref);return;}
    SendMessageW(transcript,EM_EXLIMITTEXT,0,8*CX_NATIVE_RESPONSE_MAX);
    SendMessageW(transcript,EM_SETBKGNDCOLOR,0,RGB(255,255,255));
    original_transcript=(WNDPROC)SetWindowLongPtrW(transcript,GWLP_WNDPROC,(LONG_PTR)transcript_proc);
    composer=add_control(app_panel,L"EDIT",L"",WS_TABSTOP|ES_MULTILINE|ES_AUTOVSCROLL|WS_BORDER,CID_COMPOSER,294,454,574,72);send_button=add_control(app_panel,L"BUTTON",L"",WS_TABSTOP,CID_SEND,878,454,124,72);
    apply_language();EnableWindow(login_button,connected);ShowWindow(mfa_button,SW_HIDE);ShowWindow(window_ref,show);set_site_panel(!connected);}
int WINAPI WinMain(HINSTANCE instance,HINSTANCE previous,LPSTR args,int show){(void)previous;(void)args;if(FAILED(CoInitializeEx(NULL,COINIT_APARTMENTTHREADED)))return 3;profile_path();SetUnhandledExceptionFilter(diagnostic_exception);cx_native_diagnostic("application_started");
    char saved[360]={0};FILE *f=settings_path[0]?_wfopen(settings_path,L"rb"):NULL;if(f){size_t n=fread(saved,1,sizeof saved,f);if(ferror(f)||n==sizeof saved||memchr(saved,0,n))saved[0]=0;fclose(f);}const char *initial=*args?args:saved;int connected=configure_site(initial);snprintf(app.origin,sizeof app.origin,"%s",origin);snprintf(app.host,sizeof app.host,"%s",site_host);app.port=site_port;snprintf(app.pin,sizeof app.pin,"%s",site_pin);
    GUID guid;
    if(FAILED(CoCreateGuid(&guid)))return 4;
    for(size_t i=0;i<sizeof guid;i++)snprintf(cx_desktop_instance+2*i,3,"%02x",((unsigned char*)&guid)[i]);
    create_ui(instance,show,connected);
    HWND inputs[]={user_entry,pass_entry,mfa_entry,site_entry,pin_entry,composer};
    for(size_t i=0;i<sizeof inputs/sizeof *inputs;i++){
        edits[i].handle=inputs[i];
        edits[i].original=(WNDPROC)SetWindowLongPtrW(inputs[i],GWLP_WNDPROC,(LONG_PTR)input_proc);
    }
    MSG msg;while(GetMessageW(&msg,NULL,0,0)>0){if(handle_enter(&msg))continue;if(!IsDialogMessageW(window_ref,&msg)){TranslateMessage(&msg);DispatchMessageW(&msg);}}api_logout();if(brand_icon)DestroyIcon(brand_icon);DeleteObject(body_font);DeleteObject(title_font);DeleteObject(canvas);DeleteObject(paper);DeleteObject(accent);CoUninitialize();return 0;}

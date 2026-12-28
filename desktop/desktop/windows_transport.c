#define WIN32_LEAN_AND_MEAN
#define SECURITY_WIN32
#include <windows.h>
#include <winsock2.h>
#include <ws2tcpip.h>
#include <schannel.h>
#include <wincrypt.h>
#include <security.h>
#include <stdio.h>
#include <stdlib.h>
#include <limits.h>
#include <ctype.h>
#include <string.h>
#include "native_client.h"

void cx_native_diagnostic(const char *stage);
void cx_native_diagnostic_code(const char *stage,unsigned long code);

typedef struct { SOCKET socket; CtxtHandle context; SecPkgContext_StreamSizes sizes; } cx_tls;
static INIT_ONCE socket_once=INIT_ONCE_STATIC_INIT;
static BOOL CALLBACK init_socket(PINIT_ONCE p,PVOID a,PVOID *c){(void)p;(void)a;(void)c;WSADATA d;return WSAStartup(MAKEWORD(2,2),&d)==0;}
static int send_all(SOCKET s,const void *data,size_t n){const char *p=data;while(n){int k=send(s,p,(int)(n>INT_MAX?INT_MAX:n),0);if(k<=0)return 0;p+=k;n-=(size_t)k;}return 1;}
static int receive_more(SOCKET s,BYTE *data,size_t cap,size_t *used){if(*used>=cap)return 0;int n=recv(s,(char*)data+*used,(int)(cap-*used>INT_MAX?INT_MAX:cap-*used),0);if(n<=0)return 0;*used+=(size_t)n;return 1;}
static int tls_write(cx_tls *tls,const char *data,size_t length){
    while(length){ULONG n=(ULONG)(length>tls->sizes.cbMaximumMessage?tls->sizes.cbMaximumMessage:length);
        size_t cap=tls->sizes.cbHeader+n+tls->sizes.cbTrailer;BYTE *packet=malloc(cap);if(!packet)return 0;
        memcpy(packet+tls->sizes.cbHeader,data,n);SecBuffer b[4]={{tls->sizes.cbHeader,SECBUFFER_STREAM_HEADER,packet},{n,SECBUFFER_DATA,packet+tls->sizes.cbHeader},{tls->sizes.cbTrailer,SECBUFFER_STREAM_TRAILER,packet+tls->sizes.cbHeader+n},{0,SECBUFFER_EMPTY,NULL}};
        SecBufferDesc desc={SECBUFFER_VERSION,4,b};SECURITY_STATUS st=EncryptMessage(&tls->context,0,&desc,0);
        int ok=st==SEC_E_OK&&send_all(tls->socket,packet,b[0].cbBuffer+b[1].cbBuffer+b[2].cbBuffer);free(packet);if(!ok)return 0;data+=n;length-=n;
    }return 1;
}
static int tls_read(cx_tls *tls,char *out,size_t cap,size_t *out_len){
    BYTE encrypted[65536];size_t used=0;*out_len=0;
    for(;;){if(!receive_more(tls->socket,encrypted,sizeof encrypted,&used))return *out_len>0;
        for(;;){SecBuffer b[4]={{(ULONG)used,SECBUFFER_DATA,encrypted},{0,SECBUFFER_EMPTY,NULL},{0,SECBUFFER_EMPTY,NULL},{0,SECBUFFER_EMPTY,NULL}};SecBufferDesc desc={SECBUFFER_VERSION,4,b};
            SECURITY_STATUS st=DecryptMessage(&tls->context,&desc,0,NULL);if(st==SEC_E_INCOMPLETE_MESSAGE)break;if(st==SEC_I_CONTEXT_EXPIRED)return *out_len>0;if(st!=SEC_E_OK&&st!=SEC_I_RENEGOTIATE)return 0;
            size_t n=0;for(int i=0;i<4;i++)if(b[i].BufferType==SECBUFFER_DATA){n=b[i].cbBuffer;if(n>cap-*out_len)return 0;memcpy(out+*out_len,b[i].pvBuffer,n);*out_len+=n;}
            size_t extra=0;for(int i=0;i<4;i++)if(b[i].BufferType==SECBUFFER_EXTRA){extra=b[i].cbBuffer;memmove(encrypted,(BYTE*)b[i].pvBuffer,extra);}
        used=extra;if(!n&&extra==0)return *out_len>0;if(st==SEC_I_RENEGOTIATE)return 0;if(!extra)break;
        }
    }
}
static int cert_matches(PCCERT_CONTEXT cert,const cx_native_client *site){
    BYTE digest[32];DWORD size=sizeof digest;char hex[65];if(!cert||CertVerifyTimeValidity(NULL,cert->pCertInfo)!=0||!CertGetCertificateContextProperty(cert,CERT_SHA256_HASH_PROP_ID,digest,&size)||size!=32)return 0;
    for(int i=0;i<32;i++)sprintf(hex+i*2,"%02x",digest[i]);if(strcmp(hex,site->pin))return 0;
    PCERT_EXTENSION ext=CertFindExtension(szOID_SUBJECT_ALT_NAME2,cert->pCertInfo->cExtension,cert->pCertInfo->rgExtension);PCERT_ALT_NAME_INFO names=NULL;DWORD bytes=0;
    if(!ext||!CryptDecodeObjectEx(X509_ASN_ENCODING,X509_ALTERNATE_NAME,ext->Value.pbData,ext->Value.cbData,CRYPT_DECODE_ALLOC_FLAG,NULL,&names,&bytes))return 0;
    int matched=0;for(DWORD i=0;i<names->cAltEntry;i++){PCERT_ALT_NAME_ENTRY name=&names->rgAltEntry[i];if(name->dwAltNameChoice!=CERT_ALT_NAME_IP_ADDRESS||name->IPAddress.cbData!=4)continue;
        BYTE *ip=name->IPAddress.pbData;char text[16];sprintf(text,"%u.%u.%u.%u",ip[0],ip[1],ip[2],ip[3]);if(!strcmp(text,site->host))matched=1;}
    LocalFree(names);return matched;
}
static int trusted_chain(PCCERT_CONTEXT cert,const cx_native_client *site){
    CERT_CHAIN_PARA para={0};para.cbSize=sizeof para;PCCERT_CHAIN_CONTEXT chain=NULL;
    if(!CertGetCertificateChain(NULL,cert,NULL,cert->hCertStore,&para,0,NULL,&chain))return 0;
    SSL_EXTRA_CERT_CHAIN_POLICY_PARA ssl={0};ssl.cbSize=sizeof ssl;ssl.dwAuthType=AUTHTYPE_SERVER;
    wchar_t host[256];int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,site->host,-1,host,256);ssl.pwszServerName=n?host:NULL;
    CERT_CHAIN_POLICY_PARA policy={0};policy.cbSize=sizeof policy;policy.pvExtraPolicyPara=&ssl;CERT_CHAIN_POLICY_STATUS status={0};status.cbSize=sizeof status;
    int ok=n&&CertVerifyCertificateChainPolicy(CERT_CHAIN_POLICY_SSL,chain,&policy,&status)&&status.dwError==0;CertFreeCertificateChain(chain);return ok;
}
static int establish(cx_tls *tls,cx_native_client *site){
    cx_native_diagnostic("tls_socket_initialization_started");
    if(!InitOnceExecuteOnce(&socket_once,init_socket,NULL,NULL))return 0;
    struct addrinfo hints={0},*result=NULL;hints.ai_socktype=SOCK_STREAM;hints.ai_family=AF_UNSPEC;char port[8];snprintf(port,sizeof port,"%u",site->port);
    int gai=getaddrinfo(site->host,port,&hints,&result);cx_native_diagnostic_code("tls_dns_result",(unsigned long)gai);if(gai)return 0;SOCKET s=INVALID_SOCKET;
    for(struct addrinfo *ai=result;ai;ai=ai->ai_next){s=socket(ai->ai_family,ai->ai_socktype,ai->ai_protocol);if(s!=INVALID_SOCKET&&connect(s,ai->ai_addr,(int)ai->ai_addrlen)==0)break;if(s!=INVALID_SOCKET)closesocket(s);s=INVALID_SOCKET;}freeaddrinfo(result);if(s==INVALID_SOCKET){cx_native_diagnostic_code("tls_tcp_connect_failed",(unsigned long)WSAGetLastError());return 0;}cx_native_diagnostic("tls_tcp_connected");
    DWORD timeout=30000;setsockopt(s,SOL_SOCKET,SO_RCVTIMEO,(const char*)&timeout,sizeof timeout);setsockopt(s,SOL_SOCKET,SO_SNDTIMEO,(const char*)&timeout,sizeof timeout);
    SCHANNEL_CRED cred={0};cred.dwVersion=SCHANNEL_CRED_VERSION;cred.dwFlags=SCH_CRED_NO_DEFAULT_CREDS|SCH_CRED_MANUAL_CRED_VALIDATION|SCH_USE_STRONG_CRYPTO;
    // Keep the native client on TLS 1.2 until the supported Windows fleet has
    // been verified with Schannel TLS 1.3. The service supports TLS 1.2.
    cred.grbitEnabledProtocols=SP_PROT_TLS1_2_CLIENT;CredHandle credentials={0};TimeStamp expiry;
    SECURITY_STATUS acquire=AcquireCredentialsHandleA(NULL,(SEC_CHAR*)UNISP_NAME_A,SECPKG_CRED_OUTBOUND,NULL,&cred,NULL,NULL,&credentials,&expiry);cx_native_diagnostic_code("tls_credentials_result",(unsigned long)acquire);if(acquire!=SEC_E_OK){closesocket(s);return 0;}
    char target[256];if(strlen(site->host)>=sizeof target){FreeCredentialsHandle(&credentials);closesocket(s);return 0;}strcpy(target,site->host);
    CtxtHandle context={0};int have_context=0,ready=0;BYTE input[65536];size_t input_len=0;SecPkgContext_StreamSizes sizes;DWORD flags=ISC_REQ_SEQUENCE_DETECT|ISC_REQ_REPLAY_DETECT|ISC_REQ_CONFIDENTIALITY|ISC_REQ_EXTENDED_ERROR|ISC_REQ_ALLOCATE_MEMORY|ISC_REQ_STREAM;
    for(int attempt=0;attempt<16&&!ready;attempt++){
        SecBuffer inbuf[2]={{(ULONG)input_len,SECBUFFER_TOKEN,input},{0,SECBUFFER_EMPTY,NULL}};SecBufferDesc in={SECBUFFER_VERSION,2,inbuf};SecBuffer outbuf={0,SECBUFFER_TOKEN,NULL};SecBufferDesc out={SECBUFFER_VERSION,1,&outbuf};
        DWORD context_attributes=0;TimeStamp context_expiry;cx_native_diagnostic("tls_handshake_call_started");SECURITY_STATUS st=InitializeSecurityContextA(&credentials,have_context?&context:NULL,target,flags,0,SECURITY_NATIVE_DREP,input_len?&in:NULL,0,&context,&out,&context_attributes,&context_expiry);have_context=1;
        cx_native_diagnostic_code("tls_handshake_step",(unsigned long)st);
        if(outbuf.cbBuffer&&outbuf.pvBuffer){if(!send_all(s,outbuf.pvBuffer,outbuf.cbBuffer)){FreeContextBuffer(outbuf.pvBuffer);break;}FreeContextBuffer(outbuf.pvBuffer);}
        if(st==SEC_E_OK){ready=1;break;}
        if(st==SEC_E_INCOMPLETE_MESSAGE){
            // Keep the incomplete record bytes and append the rest of it.
            if(!receive_more(s,input,sizeof input,&input_len))break;
            continue;
        }
        if(st!=SEC_I_CONTINUE_NEEDED)break;
        if(inbuf[1].BufferType==SECBUFFER_EXTRA){
            // Schannel consumed only the first record. Feed the retained bytes
            // back immediately, without waiting for more socket data.
            size_t extra=(size_t)inbuf[1].cbBuffer;
            if(extra>input_len)break;
            if(extra)memmove(input,input+input_len-extra,extra);
            input_len=extra;
            continue;
        }
        // No SECBUFFER_EXTRA means Schannel consumed all supplied bytes.
        // Reset the input length before receiving the next TLS flight.
        input_len=0;
        if(!receive_more(s,input,sizeof input,&input_len))break;
    }
    if(!ready||QueryContextAttributesW(&context,SECPKG_ATTR_STREAM_SIZES,&sizes)!=SEC_E_OK){if(have_context)DeleteSecurityContext(&context);FreeCredentialsHandle(&credentials);closesocket(s);return 0;}
    PCCERT_CONTEXT cert=NULL;SECURITY_STATUS cert_status=QueryContextAttributesW(&context,SECPKG_ATTR_REMOTE_CERT_CONTEXT,&cert);cx_native_diagnostic_code("tls_peer_certificate_query",(unsigned long)cert_status);if(cert_status!=SEC_E_OK||!cert){DeleteSecurityContext(&context);FreeCredentialsHandle(&credentials);closesocket(s);return 0;}
    int valid=site->pin[0]?cert_matches(cert,site):trusted_chain(cert,site);CertFreeCertificateContext(cert);cx_native_diagnostic(valid?"tls_certificate_validation_passed":"tls_certificate_validation_failed");
    if(!valid){DeleteSecurityContext(&context);FreeCredentialsHandle(&credentials);closesocket(s);return 0;}
    tls->socket=s;tls->context=context;tls->sizes=sizes;FreeCredentialsHandle(&credentials);return 1;
}
int cx_native_transport_windows(cx_native_client *c,const char *method,const char *path,const char *body,cx_native_response *r){
    cx_native_diagnostic("https_transport_entered");cx_tls tls={0};cx_native_diagnostic("tls_establishment_started");if(!establish(&tls,c)){cx_native_diagnostic("tls_establishment_failed");return 0;}cx_native_diagnostic("tls_establishment_succeeded");char request[8192];size_t bl=body?strlen(body):0;
    int n=snprintf(request,sizeof request,"%s %s HTTP/1.1\r\nHost: %s:%u\r\nConnection: close\r\nAccept: application/json\r\nUser-Agent: Chuanxu-Native-Desktop/5.1.4\r\n",method,path,c->host,c->port);if(n<0||(size_t)n>=sizeof request)goto failed;size_t used=(size_t)n;
    if(body){static const char ct[]="Content-Type: application/json\r\n";if(used+sizeof ct>=sizeof request)goto failed;memcpy(request+used,ct,sizeof ct-1);used+=sizeof ct-1;}
    if(c->cookie[0]){n=snprintf(request+used,sizeof request-used,"Cookie: %s\r\n",c->cookie);if(n<0||(size_t)n>=sizeof request-used)goto failed;used+=(size_t)n;}
    if(c->csrf[0]){n=snprintf(request+used,sizeof request-used,"X-CSRF-Token: %s\r\n",c->csrf);if(n<0||(size_t)n>=sizeof request-used)goto failed;used+=(size_t)n;}
    n=snprintf(request+used,sizeof request-used,"Content-Length: %zu\r\n\r\n",bl);if(n<0||(size_t)n>=sizeof request-used)goto failed;used+=(size_t)n;
    cx_native_diagnostic("https_request_write_started");if(!tls_write(&tls,request,used)||(bl&&!tls_write(&tls,body,bl)))goto failed;cx_native_diagnostic("https_request_write_finished");
    char *wire=malloc(CX_NATIVE_RESPONSE_MAX+16384);if(!wire)goto failed;size_t got=0;cx_native_diagnostic("https_response_read_started");int ok=tls_read(&tls,wire,CX_NATIVE_RESPONSE_MAX+16383,&got);cx_native_diagnostic_code("https_response_read_finished",ok?(unsigned long)got:0xfffffffful);wire[got]=0;
    if(!ok){free(wire);goto failed;}char *end=strstr(wire,"\r\n"),*split=strstr(wire,"\r\n\r\n");if(!end||!split||strncmp(wire,"HTTP/1.",7)||end<wire+12){free(wire);goto failed;}
    char *code=wire+9;if(!isdigit((unsigned char)code[0])||!isdigit((unsigned char)code[1])||!isdigit((unsigned char)code[2])){free(wire);goto failed;}r->status=(code[0]-'0')*100+(code[1]-'0')*10+code[2]-'0';
    size_t expected=SIZE_MAX;int chunked=0;
    for(char *h=end+2;h<split;){char *line=strstr(h,"\r\n");if(!line||line>split)break;
        if((size_t)(line-h)>11&&!_strnicmp(h,"Set-Cookie:",11)){char *v=h+11;while(v<line&&(*v==' '||*v=='\t'))v++;size_t k=strcspn(v,";\r\n");if(k&&k<sizeof r->set_cookie){memcpy(r->set_cookie,v,k);r->set_cookie[k]=0;}}
        if((size_t)(line-h)>15&&!_strnicmp(h,"Content-Length:",15)){char *v=h+15;while(v<line&&(*v==' '||*v=='\t'))v++;char *e=NULL;unsigned long long x=_strtoui64(v,&e,10);if(e!=line||x>=sizeof r->body){free(wire);goto failed;}expected=(size_t)x;}
        if((size_t)(line-h)>18&&!_strnicmp(h,"Transfer-Encoding:",18)){for(char *v=h+18;v+7<=line;v++)if(!_strnicmp(v,"chunked",7)){chunked=1;break;}}
        h=line+2;
    }
    size_t content=(size_t)(split+4-wire),len=got-content;
    if(chunked|| (expected!=SIZE_MAX&&len<expected)){free(wire);goto failed;}
    if(expected!=SIZE_MAX)len=expected;
    if(len>=sizeof r->body){free(wire);goto failed;}memcpy(r->body,wire+content,len);r->body[len]=0;free(wire);cx_native_diagnostic_code("https_response_status",(unsigned long)r->status);DeleteSecurityContext(&tls.context);closesocket(tls.socket);return 1;
failed: DeleteSecurityContext(&tls.context);closesocket(tls.socket);return 0;
}

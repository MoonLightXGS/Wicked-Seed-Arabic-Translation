#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <time.h>
#include <signal.h>
#include <assert.h>
#define API __attribute__((ms_abi))
typedef uint16_t W;
typedef const W *CW;
typedef void *H;
typedef uint32_t U32;
typedef uint64_t U64;
typedef int64_t IP;
typedef uint64_t UP;
typedef struct {U32 size,usage,pid;UP heap;U32 module,threads,parent;int pri;U32 flags;W exe[260];} PROC;
#define INVALID ((H)-1)
static char p1[4096],p2[4096];static int move_calls,fail_move;
static const char *utf8(CW src,char *dst){
 size_t n=0;while(*src&&n<4090){uint32_t x=*src++;if(x=='\\')x='/';if(x<128)dst[n++]=x;else if(x<2048){dst[n++]=0xc0|(x>>6);dst[n++]=0x80|(x&63);}else{dst[n++]=0xe0|(x>>12);dst[n++]=0x80|((x>>6)&63);dst[n++]=0x80|(x&63);}}dst[n]=0;return dst;
}
static int fd(H h){return (int)(intptr_t)h-1;}
static U32 API attr(CW p){struct stat s;if(stat(utf8(p,p1),&s))return 0xffffffff;return S_ISDIR(s.st_mode)?16:128;}
static H API create(CW p,U32 desired,U32 share,void *sec,U32 disp,U32 flags,H tmp){(void)share;(void)sec;(void)flags;(void)tmp;int f=open(utf8(p,p1), desired==0x40000000u?O_WRONLY|O_CREAT|O_EXCL:O_RDONLY,0600);if(f<0)return INVALID;return (H)(intptr_t)(f+1);}
static int API readf(H h,void* b,U32 n,U32* r,void*o){(void)o;ssize_t got=read(fd(h),b,n);if(got<0)return 0;*r=got;return 1;}
static int API writef(H h,const void* b,U32 n,U32* r,void*o){(void)o;ssize_t got=write(fd(h),b,n);if(got<0)return 0;*r=got;return 1;}
static int API sizef(H h,int64_t *n){struct stat s;if(fstat(fd(h),&s))return 0;*n=s.st_size;return 1;}
static int API seekf(H h,int64_t n,int64_t *r,U32 mode){off_t off=lseek(fd(h),n,mode);if(off<0)return 0;if(r)*r=off;return 1;}
static int API flushf(H h){return !fsync(fd(h));}
static int API closef(H h){if(h==(H)0x8765)return 1;return !close(fd(h));}
static int API movef(CW from,CW to,U32 flags){(void)flags;move_calls++;if(move_calls==fail_move){fprintf(stderr,"Injected failure at move %d\n",move_calls);return 0;}return !syscall(SYS_renameat2,AT_FDCWD,utf8(from,p1),AT_FDCWD,utf8(to,p2),1);}
static int API delf(CW p){return !unlink(utf8(p,p1));}
static H API snapshot(U32 flags,U32 pid){(void)flags;(void)pid;return (H)0x8765;}
static int API first(H h,PROC *p){(void)h;memset(p->exe,0,sizeof p->exe);p->exe[0]='X';return 1;}
static int API next(H h,PROC *p){(void)h;(void)p;return 0;}
static int API compare(CW a,int al,CW b,int bl,int ic){(void)al;(void)bl;(void)ic;while(*a&&*a==*b){a++;b++;}return *a==*b?2:1;}
static U32 API pid(void){return getpid();}
static U32 API tick(void){return (U32)time(NULL);}
static int API post(H h,U32 msg,UP w,IP l){(void)h;(void)w;if(msg==0x8001)fprintf(stderr,"%s\n",utf8((CW)l,p1));return 1;}
static UP API unused(void){fprintf(stderr,"Unexpected API called!\n");abort();}
static void *resolve(const char *n){
#define MAP(a,b) if(!strcmp(n,#a))return (void*)b
 MAP(GetFileAttributesW,attr);MAP(CreateFileW,create);MAP(ReadFile,readf);MAP(WriteFile,writef);MAP(GetFileSizeEx,sizef);MAP(SetFilePointerEx,seekf);MAP(FlushFileBuffers,flushf);MAP(CloseHandle,closef);MAP(MoveFileExW,movef);MAP(DeleteFileW,delf);MAP(CreateToolhelp32Snapshot,snapshot);MAP(Process32FirstW,first);MAP(Process32NextW,next);MAP(CompareStringOrdinal,compare);MAP(GetCurrentProcessId,pid);MAP(GetTickCount,tick);MAP(PostMessageW,post);
 return (void*)unused;
}
static U32 r32(const unsigned char*p){U32 n;memcpy(&n,p,4);return n;}
static uint16_t r16(const unsigned char*p){uint16_t n;memcpy(&n,p,2);return n;}
static U64 r64(const unsigned char*p){U64 n;memcpy(&n,p,8);return n;}
#include "symbols.h"
int main(int argc,char **argv){
 if(argc<4)return 2;
 fail_move=argc>4?atoi(argv[4]):0;
 FILE *f=fopen(argv[1],"rb");assert(f);fseek(f,0,SEEK_END);long n=ftell(f);rewind(f);unsigned char *b=malloc(n);assert(fread(b,1,n,f)==(size_t)n);fclose(f);
 int pe=r32(b+0x3c);assert(!memcmp(b+pe,"PE\0\0",4));int sc=r16(b+pe+6);int opt=pe+24;int optlen=r16(b+pe+20);U32 imgsz=r32(b+opt+56);
 unsigned char* image=mmap(NULL,imgsz,PROT_READ|PROT_WRITE|PROT_EXEC,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);assert(image!=MAP_FAILED);
 for(int i=0;i<sc;i++){unsigned char*s=b+opt+optlen+40*i;U32 va=r32(s+12),sz=r32(s+16),raw=r32(s+20);if(sz)memcpy(image+va,b+raw,sz);}
 unsigned char*d=image+r32(b+opt+112+8);
 while(r32(d)){U64*v=(U64*)(image+r32(d));U64*t=(U64*)(image+r32(d+16));for(int j=0;v[j];j++)t[j]=(U64)resolve((char*)image+v[j]+2);d+=20;}
 W *path=(W*)(image+CHOSEN_RVA);
 // Test paths are ASCII; Windows actual picker returns Unicode UTF-16.
 for(size_t j=0;j<=strlen(argv[2]);j++)path[j]=(unsigned char)argv[2][j];
 *(int*)(image+MODE_RVA)=atoi(argv[3]);
 U32(API *run)(void*)=(void*)(image+EXECUTE_RVA);run(NULL);
 int succeeded=*(int*)(image+SUCCESS_RVA);CW res=*(CW*)(image+RESULT_RVA);fprintf(stdout,"%s: %s\n",succeeded?"SUCCESS":"FAILURE",utf8(res,p1));
 return succeeded?0:1;
}

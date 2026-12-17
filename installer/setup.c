#include "win.h"
#include "sha256.h"
#include "license.h"
#define NPATH 1024
#define BUF_SIZE 1048576
#define WM_COMMAND 0x111
#define WM_CLOSE 0x10
#define WM_DESTROY 2
#define WM_APP 0x8000
#define WM_FONT 0x30
#define WS_CHILD 0x40000000u
#define WS_VISIBLE 0x10000000u
#define WS_TABSTOP 0x10000
#define WS_BORDER 0x800000u
#define WINDOW_STYLE 0x00CA0000u
#define EX_RTLREADING 0x2000
#define MB_AR 0x180000
#define F_READ 0x80000000u
#define F_WRITE 0x40000000u
#define NEW_FILE 1
#define OPEN_EXISTING 3
#define ATTR_NORMAL 0x80
#define ATTR_DIR 0x10
#define MOVE_WRITE 8
#define WM_PROGRESS (WM_APP+1)
#define WM_FINISHED (WM_APP+2)
typedef struct {W name[32];U32 origSize,fullSize,testSize;U8 orig[32],full[32],test[32];U32 off,len,previousSize;U8 previousHash[32];U32 recentSize;U8 recentHash[32];} Entry;
#include "entries.h"
extern const U8 _binary_delta_bin_start[] __attribute__((visibility("hidden")));
extern const U8 _binary_delta_bin_end[] __attribute__((visibility("hidden")));
typedef struct {W base[NPATH], backup[NPATH], stage[NPATH], previous[NPATH];int state,hasBackup,staged,moved,placed,backupMove;} Job;
static Job jobs[2];
static U8 buffer[BUF_SIZE];
static W chosen[NPATH], dataDir[NPATH], tempPath[NPATH], tempPath2[NPATH], browseDisplay[260];
static W errorText[NPATH*2];
static H mutex,instance,mainwin,pathBox,statusBox,btnBrowse,btnInstall,btnRemove,btnExit,btnLicense,font,headerFont,licenseWin;
static int busy,mode;
static U32 nonce;
static const W title[]=L"Wicked Seed | Arabic Setup";
static const W *result;
static int success;
static int len(CW s){int n=0;while(s[n])n++;return n;}
static BOOL eq(CW a,CW b){return CompareStringOrdinal(a,-1,b,-1,1)==2;}
static int copyw(PW d,int cap,CW s){int n=len(s);if(n>=cap)return 0;for(int i=0;i<=n;i++)d[i]=s[i];return 1;}
static int append(PW d,int cap,CW s){int n=len(d);return copyw(d+n,cap-n,s);}
static int join(PW d,CW dir,CW name){if(!copyw(d,NPATH,dir))return 0;int n=len(d);if(n&&d[n-1]!=L'\\'&&d[n-1]!=L'/')if(!append(d,NPATH,L"\\"))return 0;return append(d,NPATH,name);}
static void hexw(PW b,U32 x){for(int i=0;i<8;i++)b[i]=L"0123456789ABCDEF"[(x>>(28-i*4))&15];b[8]=0;}
static int exists(CW path){return GetFileAttributesW(path)!=0xFFFFFFFFu;}
static int isdir(CW path){U32 a=GetFileAttributesW(path);return a!=0xFFFFFFFFu&&(a&ATTR_DIR);}
static int assetdir(CW dir){if(!join(tempPath2,dir,L"resources.assets"))return 0;return exists(tempPath2)&&!isdir(tempPath2);}
static int finddata(CW path){
 if(assetdir(path))return copyw(dataDir,NPATH,path);
 if(!join(tempPath,path,L"Wicked Seed_Data"))return 0;
 if(assetdir(tempPath))return copyw(dataDir,NPATH,tempPath);
 return 0;
}
static int equalhash(const U8 *a,const U8 *b){U8 v=0;for(int i=0;i<32;i++)v|=a[i]^b[i];return !v;}
static H openread(CW file){return CreateFileW(file,F_READ,1,NULL,OPEN_EXISTING,ATTR_NORMAL,NULL);}
static int hashfile(CW path,U8 out[32],U32 *size){
 H h=openread(path);if(h==INVALID)return 0;
 I64 sl;U32 n;Sha s;int ok=GetFileSizeEx(h,&sl)&&sl>=0&&sl<=0xffffffffll;
 if(ok){*size=(U32)sl;sha_init(&s);
   for(;;){if(!ReadFile(h,buffer,BUF_SIZE,&n,NULL)){ok=0;break;}if(!n)break;sha_update(&s,buffer,n);}
   if(ok&&s.bytes!=(U64)*size)ok=0;
   if(ok)sha_final(&s,out);
 }CloseHandle(h);return ok;
}
static int check(CW path,U32 size,const U8 *expected){U8 h[32];U32 n;return hashfile(path,h,&n)&&n==size&&equalhash(h,expected);}
static int writeall(H out,const U8 *data,U32 n){while(n){U32 written;if(!WriteFile(out,data,n,&written,NULL)||!written)return 0;data+=written;n-=written;}return 1;}
static int copyrange(H src,H dst,U32 offset,U32 n){
 if(!SetFilePointerEx(src,(I64)offset,NULL,0))return 0;
 while(n){U32 got=0,want=n>BUF_SIZE?BUF_SIZE:n;if(!ReadFile(src,buffer,want,&got,NULL)||got!=want||!writeall(dst,buffer,got))return 0;n-=got;}
 return 1;
}
static U32 r32(const U8 *p){return (U32)p[0]|((U32)p[1]<<8)|((U32)p[2]<<16)|((U32)p[3]<<24);}
static int buildfile(CW source,CW stage,const Entry *e,int restore){
 H in=openread(source);if(in==INVALID)return 0;
 H out=CreateFileW(stage,F_WRITE,0,NULL,NEW_FILE,ATTR_NORMAL,NULL);if(out==INVALID){CloseHandle(in);return 0;}
 int ok=1,terminated=0;U64 written=0;
 if(restore){ok=copyrange(in,out,0,e->origSize);written=e->origSize;terminated=1;}
 else {
  const U8 *p=_binary_delta_bin_start+e->off,*end=p+e->len;
  if(end>_binary_delta_bin_end)ok=0;
  while(ok&&p<end){
   U8 cmd=*p++;
   if(!cmd){terminated=(p==end);break;}
   if(cmd==1){if(end-p<8){ok=0;break;}U32 off=r32(p),count=r32(p+4);p+=8;
    if(off>e->origSize||count>e->origSize-off||written+count>e->fullSize){ok=0;break;}
    ok=copyrange(in,out,off,count);written+=count;
   }else if(cmd==2){if(end-p<4){ok=0;break;}U32 count=r32(p);p+=4;if((U64)(end-p)<count||written+count>e->fullSize){ok=0;break;}
    ok=writeall(out,p,count);p+=count;written+=count;
   }else ok=0;
  }
 }
 if(!terminated||written!=(restore?e->origSize:e->fullSize)||!FlushFileBuffers(out))ok=0;
 CloseHandle(out);CloseHandle(in);
 if(ok)ok=check(stage,restore?e->origSize:e->fullSize,restore?e->orig:e->full);
 if(!ok)DeleteFileW(stage);
 return ok;
}
static int gameclosed(void){
 H snap=CreateToolhelp32Snapshot(2,0);
 if(snap==INVALID)return 0;
 PROC p;p.size=sizeof(p);int ok=Process32FirstW(snap,&p);
 if(!ok){CloseHandle(snap);return 0;}
 do{if(eq(p.exe,L"Wicked Seed.exe")||eq(p.exe,L"WickedSeed.exe")){CloseHandle(snap);return 0;}}while(Process32NextW(snap,&p));
 CloseHandle(snap);return 1;
}
static void say(CW s){PostMessageW(mainwin,WM_PROGRESS,0,(IP)s);}
static void fail(CW message,CW file){copyw(errorText,NPATH*2,message);if(file){append(errorText,NPATH*2,L"\r\n");append(errorText,NPATH*2,file);}result=errorText;success=0;}
static int makepaths(int i){
 Job *j=&jobs[i];j->state=j->hasBackup=j->staged=j->moved=j->placed=j->backupMove=0;
 W suffix[50],hex[9];hexw(hex,nonce+i);
 if(!join(j->base,dataDir,entries[i].name)||!copyw(j->backup,NPATH,j->base)||!append(j->backup,NPATH,L".arabic-original.bak"))return 0;
 copyw(suffix,50,L".arabic-stage-");append(suffix,50,hex);append(suffix,50,L".tmp");
 if(!copyw(j->stage,NPATH,j->base)||!append(j->stage,NPATH,suffix))return 0;
 copyw(suffix,50,L".arabic-previous-");append(suffix,50,hex);append(suffix,50,L".tmp");
 if(!copyw(j->previous,NPATH,j->base)||!append(j->previous,NPATH,suffix))return 0;
 return !exists(j->stage)&&!exists(j->previous);
}
static int identify(int i){
 Job *j=&jobs[i];const Entry *e=&entries[i];U8 h[32];U32 n;
 if(!hashfile(j->base,h,&n))return 0;
 if(n==e->origSize&&equalhash(h,e->orig))j->state=1;
 else if(n==e->fullSize&&equalhash(h,e->full))j->state=2;
 else if(n==e->testSize&&equalhash(h,e->test))j->state=3;
 else if(n==e->previousSize&&equalhash(h,e->previousHash))j->state=4;
 else if(n==e->recentSize&&equalhash(h,e->recentHash))j->state=5;
 else return 0;
 j->hasBackup=exists(j->backup);
 if(j->hasBackup&&!check(j->backup,e->origSize,e->orig))return 0;
 if(j->state!=1&&!j->hasBackup)return 0;
 return 1;
}
static int statecheck(int i){
 Job *j=&jobs[i];const Entry *e=&entries[i];
 if(!check(j->base,j->state==1?e->origSize:j->state==2?e->fullSize:j->state==3?e->testSize:j->state==4?e->previousSize:e->recentSize,j->state==1?e->orig:j->state==2?e->full:j->state==3?e->test:j->state==4?e->previousHash:e->recentHash))return 0;
 if(exists(j->backup)!=j->hasBackup)return 0;
 return !j->hasBackup||check(j->backup,e->origSize,e->orig);
}
static void cleanupStages(void){for(int i=0;i<2;i++)if(jobs[i].staged){DeleteFileW(jobs[i].stage);jobs[i].staged=0;}}
static void rollback(void){
 int ok=1;
 for(int i=1;i>=0;i--){Job *j=&jobs[i];const Entry *e=&entries[i];
  if(j->placed){
   if(!check(j->base,mode?e->origSize:e->fullSize,mode?e->orig:e->full)||!DeleteFileW(j->base)){ok=0;continue;}j->placed=0;
  }
  if(j->moved){
   CW prev=j->backupMove?j->backup:j->previous;
   if(!MoveFileExW(prev,j->base,MOVE_WRITE))ok=0;else j->moved=0;
  }
 }
 cleanupStages();
 if(!ok)fail(L"تعذّر إكمال التراجع. لا تحذف النسخ الاحتياطية أو الملفات المؤقتة. أرسل هذه الرسالة للمساعدة.",dataDir);
}
static U32 API execute(void *unused){
 (void)unused;success=0;result=L"تعذّر بدء التثبيت.";
 nonce=GetCurrentProcessId()^GetTickCount();
 if(!gameclosed()){fail(L"أغلق اللعبة تمامًا ثم أعد المحاولة.",NULL);goto done;}
 if(!finddata(chosen)){fail(L"لم أجد ملفات Wicked Seed. اختر مجلد اللعبة الرئيسي أو Wicked Seed_Data.",chosen);goto done;}
 say(L"جارٍ التحقق من نسخة اللعبة والنسخ الاحتياطية...");
 for(int i=0;i<2;i++){if(!makepaths(i)||!identify(i)){fail(L"ملفات اللعبة لا تطابق الإصدار المدعوم أو أن النسخة الاحتياطية غير صالحة. لم تُعدّل الملفات.",jobs[i].base);goto done;}}
 if((jobs[0].state==1)!=(jobs[1].state==1)){fail(L"ملفات اللعبة مختلطة بين إصدارين. لم تُعدّل الملفات.",dataDir);goto done;}
 if(!mode&&jobs[0].state==2&&jobs[1].state==2){success=1;result=L"التعريب مثبت بالفعل. يمكنك تشغيل اللعبة.";goto done;}
 if(mode&&jobs[0].state==1&&jobs[1].state==1){success=1;result=L"ملفات اللعبة أصلية بالفعل.";goto done;}
 say(mode?L"جارٍ تجهيز استعادة الملفات الأصلية...":L"جارٍ إنشاء ملفات التعريب والتحقق منها (1/2)...");
 for(int i=0;i<2;i++){
   Job *j=&jobs[i];const Entry *e=&entries[i];
   if(i==1)say(mode?L"جارٍ تجهيز الملف الثاني...":L"جارٍ إنشاء ملفات التعريب والتحقق منها (2/2)...");
   if(!buildfile(j->hasBackup?j->backup:j->base,j->stage,e,mode)){fail(L"تعذّر تجهيز الملف. تحقق من صلاحيات الكتابة والمساحة المتاحة (يفضل 1.5 GB). لم تُعدّل ملفات اللعبة.",j->base);cleanupStages();goto done;}j->staged=1;
 }
 say(L"جارٍ التحقق النهائي قبل تطبيق التغييرات...");
 if(!gameclosed()){fail(L"أغلق اللعبة ثم أعد المحاولة.",NULL);cleanupStages();goto done;}
 for(int i=0;i<2;i++)if(!statecheck(i)){fail(L"تغيّرت الملفات أثناء العمل؛ تم إيقاف العملية.",jobs[i].base);cleanupStages();goto done;}
 say(mode?L"جارٍ استعادة الملفات...":L"جارٍ تطبيق التعريب وحفظ النسخ الأصلية...");
 for(int i=0;i<2;i++){
  Job *j=&jobs[i];j->backupMove=!j->hasBackup&&!mode;
  CW previous=j->backupMove?j->backup:j->previous;
  if(!MoveFileExW(j->base,previous,MOVE_WRITE)){fail(L"تعذّر نقل ملف اللعبة. ربما يكون مفتوحًا أو لا تملك صلاحية الكتابة.",j->base);rollback();goto done;}
  j->moved=1;
  if(!MoveFileExW(j->stage,j->base,MOVE_WRITE)){fail(L"تعذّر وضع الملف الجديد؛ تم بدء استعادة الملفات.",j->base);rollback();goto done;}
  j->placed=1;j->staged=0;
 }
 for(int i=0;i<2;i++){const Entry *e=&entries[i];if(!check(jobs[i].base,mode?e->origSize:e->fullSize,mode?e->orig:e->full)){fail(L"فشل التحقق بعد التثبيت؛ تم بدء استعادة الملفات.",jobs[i].base);rollback();goto done;}}
 int clean=1;
 for(int i=0;i<2;i++){
  Job *j=&jobs[i];
  if(!j->backupMove&&!DeleteFileW(j->previous))clean=0;
  if(mode&&!DeleteFileW(j->backup))clean=0;
 }
 success=1;
 if(mode)result=clean?L"تمت إزالة التعريب واستعادة ملفات اللعبة الأصلية بنجاح.":L"تمت استعادة الملفات الأصلية، لكن بقيت بعض النسخ الاحتياطية على القرص.";
 else result=clean?L"تم تثبيت التعريب بنجاح! افتح اللعبة واختر العربية من الإعدادات.":L"تم تثبيت التعريب، لكن بقيت بعض الملفات المؤقتة على القرص. لا تحذف النسخ الاحتياطية الأصلية.";
 done: PostMessageW(mainwin,WM_FINISHED,0,0);return 0;
}
static H control(U32 ex,CW cls,CW text,U32 style,int x,int y,int w,int h,int id,H parent,H f){
 H c=CreateWindowExW(ex,cls,text,WS_CHILD|WS_VISIBLE|style,x,y,w,h,parent,(H)(IP)id,instance,NULL);
 SendMessageW(c,WM_FONT,(UP)f,1);return c;
}
static void defaultpath(void){
 U32 n=GetModuleFileNameW(NULL,chosen,NPATH);
 if(n&&n<NPATH){while(n&&chosen[n-1]!=L'\\')n--;if(n){chosen[n-1]=0;if(finddata(chosen))return;}}
 n=GetEnvironmentVariableW(L"ProgramFiles(x86)",chosen,NPATH);
 if(n&&n<NPATH&&append(chosen,NPATH,L"\\Steam\\steamapps\\common\\Wicked Seed")&&finddata(chosen))return;
 chosen[0]=0;
}
static void browse(void){
 BROWSE b={0};b.owner=mainwin;b.display=browseDisplay;b.title=L"اختر مجلد Wicked Seed الرئيسي";b.flags=0x41;
 void *pidl=SHBrowseForFolderW(&b);if(pidl){if(SHGetPathFromIDListW(pidl,browseDisplay))SetWindowTextW(pathBox,browseDisplay);CoTaskMemFree(pidl);}
}
static void lockui(int lock){
 busy=lock; EnableWindow(pathBox,!lock);EnableWindow(btnBrowse,!lock);EnableWindow(btnInstall,!lock);EnableWindow(btnRemove,!lock);EnableWindow(btnExit,!lock);EnableWindow(btnLicense,!lock);
}
static IP API licenseProc(H hwnd,U32 msg,UP wp,IP lp){
 if(msg==WM_CLOSE){DestroyWindow(hwnd);return 0;}
 if(msg==WM_DESTROY){licenseWin=NULL;return 0;}
 return DefWindowProcW(hwnd,msg,wp,lp);
}
static void showlicense(void){
 if(licenseWin){SetFocus(licenseWin);return;}
 licenseWin=CreateWindowExW(0,L"WSArabicLicense",L"DejaVu Sans — Font license",0x10CA0000,150,150,700,500,mainwin,NULL,instance,NULL);
 if(licenseWin)control(0,L"EDIT",license_text,0x00200000|WS_BORDER|4|0x800|0x40,12,12,655,437,0,licenseWin,font);
}
static IP API wndproc(H hwnd,U32 msg,UP wp,IP lp){
 if(msg==WM_COMMAND&&!busy){
  int id=(int)(wp&0xffff);
  if(id==1){browse();return 0;}
  if(id==4){DestroyWindow(hwnd);return 0;}
  if(id==5){showlicense();return 0;}
  if(id==2||id==3){
   if(!GetWindowTextW(pathBox,chosen,NPATH)){MessageBoxW(hwnd,L"اختر مجلد اللعبة أولاً.",title,MB_AR|0x30);return 0;}
   mode=(id==3);
   if(mode&&MessageBoxW(hwnd,L"هل تريد إزالة التعريب واستعادة ملفات اللعبة الأصلية؟",title,MB_AR|0x24)!=6)return 0;
   lockui(1);SetWindowTextW(statusBox,L"جارٍ بدء العملية...");
   H t=CreateThread(NULL,0,execute,NULL,0,NULL);
   if(!t){lockui(0);MessageBoxW(hwnd,L"تعذّر بدء العملية.",title,MB_AR|0x10);}else CloseHandle(t);
   return 0;
  }
 }
 if(msg==WM_PROGRESS){SetWindowTextW(statusBox,(CW)lp);return 0;}
 if(msg==WM_FINISHED){lockui(0);SetWindowTextW(statusBox,success?L"انتهت العملية.":L"توقفت العملية؛ راجع الرسالة.");MessageBoxW(hwnd,result,title,MB_AR|(success?0x40:0x10));return 0;}
 if(msg==WM_CLOSE){if(busy){MessageBoxW(hwnd,L"يرجى الانتظار حتى تنتهي العملية.",title,MB_AR|0x40);return 0;}DestroyWindow(hwnd);return 0;}
 if(msg==WM_DESTROY){PostQuitMessage(0);return 0;}
 return DefWindowProcW(hwnd,msg,wp,lp);
}
void API entry(void){
 mutex=CreateMutexW(NULL,0,L"Local\\WickedSeedArabicSetup_1_1");
 if(!mutex||GetLastError()==183){MessageBoxW(NULL,L"يوجد مثبت آخر قيد التشغيل. أغلقه أولاً.",title,MB_AR|0x30);ExitProcess(1);return;}
 instance=GetModuleHandleW(NULL);OleInitialize(NULL);
 WC cls={0};cls.fn=wndproc;cls.inst=instance;cls.icon=LoadIconW(instance,(CW)(UP)101);if(!cls.icon)cls.icon=LoadIconW(NULL,(CW)(UP)32512);cls.cursor=LoadCursorW(NULL,(CW)(UP)32512);cls.brush=GetSysColorBrush(15);cls.name=L"WSArabicSetup";
 if(!RegisterClassW(&cls)){ExitProcess(1);return;}
 cls.fn=licenseProc;cls.name=L"WSArabicLicense";RegisterClassW(&cls);
 RECT r={0,0,620,312};AdjustWindowRectEx(&r,WINDOW_STYLE,0,0);
 int width=r.r-r.l,height=r.b-r.t;
 mainwin=CreateWindowExW(0,L"WSArabicSetup",title,WINDOW_STYLE,(GetSystemMetrics(0)-width)/2,(GetSystemMetrics(1)-height)/2,width,height,NULL,NULL,instance,NULL);
 if(!mainwin){ExitProcess(1);return;}
 font=CreateFontW(-17,0,0,0,400,0,0,0,1,0,0,5,0,L"Segoe UI");
 headerFont=CreateFontW(-27,0,0,0,700,0,0,0,1,0,0,5,0,L"Segoe UI");
 control(EX_RTLREADING,L"STATIC",L"تعريب Wicked Seed",2,20,18,580,37,0,mainwin,headerFont);
 control(EX_RTLREADING,L"STATIC",L"النسخة 1.4 • تعريب غير رسمي • Windows 64-bit",2,20,57,580,27,0,mainwin,font);
 control(EX_RTLREADING,L"STATIC",L"مجلد اللعبة (يفضّل اختيار المجلد الرئيسي):",2,20,99,580,26,0,mainwin,font);
 pathBox=control(0,L"EDIT",L"",WS_TABSTOP|WS_BORDER|0x80,20,129,460,30,0,mainwin,font);
 btnBrowse=control(EX_RTLREADING,L"BUTTON",L"استعراض...",WS_TABSTOP,490,129,110,30,1,mainwin,font);
 control(EX_RTLREADING,L"STATIC",L"يحفظ المثبّت الملفات الأصلية ولا يغيّر ملفات الحفظ.",2,20,171,580,26,0,mainwin,font);
 statusBox=control(EX_RTLREADING,L"STATIC",L"اختر مجلد اللعبة لبدء التثبيت.",2,20,200,580,28,0,mainwin,font);
 btnInstall=control(EX_RTLREADING,L"BUTTON",L"تثبيت التعريب",WS_TABSTOP|1,445,253,155,38,2,mainwin,font);
 btnRemove=control(EX_RTLREADING,L"BUTTON",L"إزالة التعريب",WS_TABSTOP,283,253,155,38,3,mainwin,font);
 btnLicense=control(EX_RTLREADING,L"BUTTON",L"ترخيص الخط",WS_TABSTOP,125,253,150,38,5,mainwin,font);
 btnExit=control(EX_RTLREADING,L"BUTTON",L"إغلاق",WS_TABSTOP,20,253,98,38,4,mainwin,font);
 defaultpath();SetWindowTextW(pathBox,chosen);
 ShowWindow(mainwin,5);UpdateWindow(mainwin);SetFocus(btnInstall);
 MSG msg;while(GetMessageW(&msg,NULL,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}
 if(font)DeleteObject(font);
 if(headerFont)DeleteObject(headerFont);
 OleUninitialize();CloseHandle(mutex);ExitProcess(0);
}

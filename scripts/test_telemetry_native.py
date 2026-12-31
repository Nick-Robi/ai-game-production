import re
import subprocess
import tempfile
import unittest
from pathlib import Path


RESOURCES = Path(__file__).resolve().parents[1] / ".agents/skills/telemetry-analyst/resources"
TOOLS = Path("C:/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools")
CSC = TOOLS / "MSBuild/Current/Bin/Roslyn/csc.exe"
VSDEV = TOOLS / "Common7/Tools/VsDevCmd.bat"


class NativeDeliveryTests(unittest.TestCase):
    @unittest.skipUnless(CSC.is_file(), "Requires Roslyn and .NET Framework")
    def test_unity_delivery(self):
        source = (RESOURCES / "unity_telemetry_client.cs").read_text(encoding="utf8")
        source = source.replace("async Awaitable", "async System.Threading.Tasks.Task")
        source = source.replace("line[..^1]", "line.Substring(0,line.Length-1)")
        source = source.replace("[..24]", ".Substring(0,24)")
        source = source.replace("Math.Clamp(priority, 0, 2)", "Math.Max(0,Math.Min(priority,2))")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "driver.cs").write_text(UNITY, encoding="utf8")
            (tmp / "source.cs").write_text(source, encoding="utf8")
            subprocess.run([str(CSC), "/nologo", "/r:System.Web.Extensions.dll", "/langversion:latest",
                            "/out:probe.exe", "source.cs", "driver.cs"], cwd=tmp, check=True)
            subprocess.run([str(tmp / "probe.exe")], cwd=tmp, check=True)

    @unittest.skipUnless(VSDEV.is_file(), "Requires MSVC and the Windows SDK")
    def test_unreal_delivery(self):
        source = (RESOURCES / "unreal_telemetry_subsystem.h").read_text(encoding="utf8")
        body = re.sub("^#(?:pragma|include).*", "", source, flags=re.M)
        driver = UNREAL + "\n" + body + "\n" + TEST
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "driver.cpp").write_text(driver, encoding="utf8")
            (tmp / "build.cmd").write_text(
                '@echo off\nset PATH=C:\\Program Files (x86)\\Microsoft Visual Studio\\Installer;%PATH%\n'
                f'call "{VSDEV}" -arch=x64 -host_arch=x64 >nul\n'
                'cl /nologo /EHsc /std:c++20 /utf-8 /Fe:probe.exe driver.cpp\n', encoding="utf8")
            subprocess.run(["cmd", "/d", "/c", r".\build.cmd"], cwd=tmp, check=True)
            subprocess.run([str(tmp / "probe.exe")], cwd=tmp, check=True)


UNITY = r'''
using System;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using UnityEngine;
using UnityEngine.Networking;
using Client=Studio.Telemetry.TelemetryClient;
using Mode=Studio.Telemetry.TelemetryClient.ConsentState;
namespace Unity.Collections {
 public enum Allocator {Persistent}
 public class NativeArray<T>:IDisposable{
  public T[] Data;
  public NativeArray(T[] data,Allocator a){Data=data;}
  public void Dispose(){}
 }
}
namespace Unity.Profiling {
 public enum ProfilerCategory{Internal,Memory}
 public struct ProfilerRecorder{
  public static ProfilerRecorder StartNew(params object[] args)=>new ProfilerRecorder();
  public void Dispose(){}
 }
}
namespace UnityEngine {
 public class MonoBehaviour { public object gameObject; public void DontDestroyOnLoad(object o){} }
 public class SerializeField:Attribute {}
 public class Time {public static float unscaledDeltaTime;public static double realtimeSinceStartupAsDouble;}
 public class Application {public static string persistentDataPath; public static RuntimePlatform platform;}
 public enum RuntimePlatform{WindowsPlayer,WindowsEditor,WindowsServer,LinuxPlayer,LinuxEditor,LinuxServer,OSXPlayer,OSXEditor,OSXServer,IPhonePlayer,Android,PS5,GameCoreXboxOne,GameCoreXboxSeries,Switch,WebGLPlayer}
 public static class Awaitable{
  public static Action Pause;
  public static Task BackgroundThreadAsync(){Pause?.Invoke();return Task.CompletedTask;}
  public static Task MainThreadAsync()=>Task.CompletedTask;
 }
 public static class JsonUtility{
  public static T FromJson<T>(string s)=>new JavaScriptSerializer().Deserialize<T>(s);
  public static string ToJson(object o)=>new JavaScriptSerializer().Serialize(o);
 }
}
namespace UnityEngine.Networking {
 public class UploadHandlerRaw{
  public byte[] Data;
  public UploadHandlerRaw(Unity.Collections.NativeArray<byte> data,bool b){Data=data.Data;}
 }
 public class DownloadHandlerBuffer{public string text;}
 public class UnityWebRequest:IDisposable {
  public static Action Delay;
  public static List<string> Bodies=new List<string>();
  public static int Code=202;
  public const string kHttpVerbPOST="POST";
  public enum Result{Success}
  public Result result;
  public long responseCode;
  public UploadHandlerRaw uploadHandler;
  public DownloadHandlerBuffer downloadHandler;
  public bool gzip;
  public UnityWebRequest(string url,string method){if(!url.EndsWith("/batch"))throw new Exception("no session expected");}
  public void Dispose(){}
  public void SetRequestHeader(string key,string value){if(key=="Content-Encoding")gzip=true;}
  public Task SendWebRequest(){
   byte[] wire=uploadHandler.Data;
   byte[] raw=wire;
   if(gzip){
    using var gz=new GZipStream(new MemoryStream(wire),CompressionMode.Decompress);
    using var ms=new MemoryStream();
    gz.CopyTo(ms);
    raw=ms.ToArray();
    if(wire.Length>131072||(raw.Length>65536 && raw.Length>wire.Length*20))throw new Exception("gzip cap");
   }
   if(raw.Length>524288)throw new Exception("raw cap");
   Bodies.Add(Encoding.UTF8.GetString(raw));
   Delay?.Invoke();
   responseCode=Code;return Task.CompletedTask;
  }
 }
}
class Probe{
 const BindingFlags flags=BindingFlags.Instance|BindingFlags.NonPublic;
 static List<string> Pending(Client c)=>(List<string>)typeof(Client).GetField("_pendingLines",flags).GetValue(c);
 static void Invoke(Client c,string method){
  object ret=typeof(Client).GetMethod(method,flags).Invoke(c,null);
  if(ret is Task task)task.GetAwaiter().GetResult();
 }
 static void Check(bool condition,string why){if(!condition)throw new Exception(why);}
 static void MainSuite(){
  var c=new Client();
  Application.persistentDataPath=Path.GetFullPath("state");
  string spool=Path.Combine(Application.persistentDataPath,"telemetry_spool");
  var bodies=UnityWebRequest.Bodies;
  Invoke(c,"Awake");
  c.SetSessionCredentials("fake");
  c.SetConsent(Mode.ConsentedAnalytics);
  string pretty="{\n \"msg\" : \"a b\\n\\\"c\", \"n\" : [true, false,null,-0.12e+3,{}]\r\n}";
  void Emit(bool required,string payload="{}")=>c.EmitJsonPayload("session.resume",payload,1,required);
  Emit(false,pretty);
  Emit(true,pretty);
  foreach(var input in new[]{"{\"a\":}","[]","{}{}","{\"bad\":01}","{\"bad\":1,}","{\"a\":\"\\u123q\"}","{\"a\":\"\r\"}","{\"x\":true false}"}) Emit(true,input);
  Check(Pending(c).Count==2&&!Pending(c)[0].Contains("\n")&&Pending(c)[0].Contains("a b\\n"),"framing");
  c.SetConsent(Mode.StrictlyNecessaryOnly);
  Check(Pending(c).Count==1,"queued consent");
  Invoke(c,"FlushBatchAsync");
  Check(bodies.Single().Contains("\"batch_sent_mono_ms\"")&&bodies.Single().Split('\n').Length==2,"batch metadata");
  bodies.Clear();
  c.SetConsent(Mode.ConsentedAnalytics);
  Emit(false,"{\"consent_tier\":\"strictly_necessary\"}");Emit(true);
  Awaitable.Pause=()=>{c.SetConsent(Mode.StrictlyNecessaryOnly);c.SetConsent(Mode.ConsentedAnalytics);};
  Invoke(c,"FlushBatchAsync");Awaitable.Pause=null;
  Check(bodies.Count==0&&Pending(c).Count==1,"compression consent");
  Emit(false);
  Directory.CreateDirectory(Application.persistentDataPath);
  File.WriteAllText(spool,"block directory");
  Invoke(c,"SpoolPendingSync");
  Check(Pending(c).Count==2,"failed spool removed queue");
  File.Delete(spool);
  Invoke(c,"SpoolPendingSync");
  Check(Pending(c).Count==0&&File.ReadAllText(Directory.GetFiles(spool).Single()).Contains("\"persisted_session_flag\":true"),"spool metadata");
  c.SetConsent(Mode.StrictlyNecessaryOnly);
  Invoke(c,"FlushBatchAsync");
  Check(bodies.Count==1&&!bodies[0].Contains("consented_analytics")&&bodies[0].Contains("strictly_necessary"),"replay consent");
  bodies.Clear();
  c.SetConsent(Mode.ConsentedAnalytics);
  Emit(false);Emit(true);
  UnityWebRequest.Delay=()=>{c.SetConsent(Mode.StrictlyNecessaryOnly);c.SetConsent(Mode.ConsentedAnalytics);};
  UnityWebRequest.Code=503;Invoke(c,"FlushBatchAsync");UnityWebRequest.Delay=null;
  Check(Pending(c).Count==1&&!Pending(c)[0].Contains("consented_analytics"),"delayed retry consent");
  UnityWebRequest.Code=413;Invoke(c,"FlushBatchAsync");
  Check(Directory.GetFiles(spool).Length==0&&Pending(c).Count==0,"poison retry");
  UnityWebRequest.Code=202;bodies.Clear();
  string large="{\"s\":\""+new string('\u00e9',1500)+"\"}";
  for(int i=0;i<200;i++)Emit(true,large);
  for(int j=0;j<4&&Pending(c).Count>0;j++)Invoke(c,"FlushBatchAsync");
  Check(bodies.Count==2&&bodies.Sum(b=>b.Count(x=>x=='\n'))==200,"split delivery");
  for(int i=0;i<400;i++)Emit(true,large);
  Invoke(c,"SpoolPendingSync");
  Check(Directory.GetFiles(spool).Length==3&&Directory.GetFiles(spool).All(p=>new FileInfo(p).Length<=524288),"split spool");
  var legacy=string.Concat(Directory.GetFiles(spool).Select(p=>File.ReadAllText(p)));
  foreach(var file in Directory.GetFiles(spool))File.Delete(file);
  File.WriteAllText(Path.Combine(spool,"seg_legacy.jsonl"),legacy);
  bodies.Clear();Invoke(c,"FlushBatchAsync");
  Check(bodies.Count==3&&bodies.Sum(b=>b.Count(x=>x=='\n'))==400&&Directory.GetFiles(spool).Length==0,"legacy replay");
  for(int i=0;i<8;i++)File.WriteAllText(Path.Combine(spool,"seg_0"+i+".jsonl"),"prior");
  Emit(true); Invoke(c,"SpoolPendingSync");
  Check(Directory.GetFiles(spool).Length==8&&Directory.GetFiles(spool).Count(p=>File.ReadAllText(p)=="prior")==7,"rotation");
  Console.WriteLine("framing, consent, retries, timing, partition, rotation and legacy replay passed");
 }
 static int Main(){try{MainSuite();return 0;}catch(Exception e){Console.WriteLine(e);return 1;}}
}
'''

UNREAL = r'''
#include <winrt/Windows.Data.Json.h>
#include <functional>
#include <map>
#include <vector>
#include <string>
#include <iostream>
#include <algorithm>
#include <memory>
#include <cstdarg>
#include <cstdio>
#pragma comment(lib,"windowsapp")
#define UCLASS()
#define GENERATED_BODY() using Super=UGameInstanceSubsystem;
#define TEXT(x) x
using int32=int; using uint8=unsigned char; using int64=long long;using uint32=unsigned;using uint64=unsigned long long;using TCHAR=char;
template<typename T> struct TArray:std::vector<T>{
 int Num()const{return int(this->size());}
 void Reserve(int i){this->reserve(i);} void Reset(){this->clear();}
 void Add(T t){this->push_back(t);} T& Last(){return this->back();} void Pop(){this->pop_back();}
 void Sort(){std::sort(this->begin(),this->end());}
 template<class F> void RemoveAll(F fn){this->erase(std::remove_if(this->begin(),this->end(),fn),this->end());}
 void RemoveAt(int i,int n){this->erase(this->begin()+i,this->begin()+i+n);}
 void Insert(T t,int i){this->insert(this->begin()+i,t);}
 void Append(const T* data,int n){this->insert(this->end(),data,data+n);}
 T* GetData(){return this->data();}
};
struct FString:std::string{
 using std::string::string;FString(std::string s):std::string(s){}
 const char* operator*()const{return c_str();}
 bool IsEmpty()const{return empty();}int Len()const{return int(size());}
 void Reset(){clear();}void AppendChar(char c){push_back(c);}void Reserve(int n){reserve(n);}
 void RemoveFromEnd(const char*){}
 FString Left(int n)const{return substr(0,n);}
 FString LeftChop(int n)const{return substr(0,size()-n);}
 void ParseIntoArrayLines(TArray<FString>& arr,bool)const{
  for(size_t i=0;i<size();){auto j=find('\n',i);if(j!=i)arr.Add(substr(i,j-i));if(j==npos)break;i=j+1;}
 }
 static FString Printf(const char* f,...){
  va_list args;va_start(args,f);int n=_vscprintf(f,args);std::vector<char> buf(n+1);vsnprintf(buf.data(),n+1,f,args);va_end(args);return buf.data();
 }
};
FString operator/(const FString& s,const FString& t){return s+"/"+t;}
struct FTCHARToUTF8{const char* s;FTCHARToUTF8(const char* v):s(v){}int Length()const{return int(strlen(s));}};
struct FMath{template<class T>static T Max(T a,T b){return std::max(a,b);}static int Clamp(int p,int lo,int hi){return std::clamp(p,lo,hi);}};
struct FPlatformTime{static double Seconds(){return 1.5;}};
struct FShaderPipelineCache{static unsigned NumPrecompilesRemaining(){return 0;}};
struct FDateTime{FDateTime(int,int,int){}static FDateTime UtcNow(){return {1,1,1};}int64 GetTicks(){return 0;}int64 ToUnixTimestamp(){return 100;}};
struct ETimespan{static constexpr int64 TicksPerMillisecond=1;};
enum class EGuidFormats{DigitsWithHyphensLower,DigitsLower};
struct FGuid{static FGuid NewGuid(){return {};}FString ToString(EGuidFormats){static int i=0;return FString::Printf("%032d",++i);}};
struct FPaths{static FString ProjectSavedDir(){return "fake";}};
std::map<FString,FString> disk;
bool unreadable=false,failwrite=false,shortwrite=false;
struct IFileManager{
 static IFileManager& Get(){static IFileManager a;return a;}
 void MakeDirectory(const char*,bool){}
 void FindFiles(TArray<FString>& a,const char*,bool,bool){for(auto& [k,v]:disk)if(k.ends_with(".jsonl"))a.Add(k.substr(k.rfind('/')+1));}
 void Delete(const char* path,bool,bool){disk.erase(path);}
 int64 FileSize(const char* path){return disk.at(path).size();}
 bool Move(const char* to,const char* from,bool replace){if(!replace && disk.count(to))return false;disk[to]=disk.at(from);disk.erase(from);return true;}
};
struct FFileHelper{
 enum class EEncodingOptions{ForceUTF8WithoutBOM};
 static bool LoadFileToString(FString& text,const char* p){if(unreadable)return false;text=disk.at(p);return true;}
 static bool SaveStringToFile(const FString& body,const char* path,EEncodingOptions){if(failwrite)return false;disk[path]=shortwrite?body.Left(5):body;return true;}
};
enum class ESPMode{ThreadSafe};
template<class T,ESPMode=ESPMode::ThreadSafe>using TSharedRef=std::shared_ptr<T>;
template<class T>struct TSharedPtr:std::shared_ptr<T>{
 using std::shared_ptr<T>::shared_ptr;bool IsValid()const{return this->get()!=nullptr;}
 std::shared_ptr<T> ToSharedRef()const{return *this;}
};
using Json=winrt::Windows::Data::Json::JsonObject;
struct FJsonObject{
 Json value;
 bool TryGetStringField(const char* k,FString& o){o=winrt::to_string(value.GetNamedString(winrt::to_hstring(k),L""));return !o.empty();}
};
template<class T=void>using TJsonReader=FString;
template<class T=void>struct TJsonReaderFactory{static auto Create(const FString& src){return std::make_shared<FString>(src);}};
template<class T>struct TCondensedJsonPrintPolicy{};
template<class T,class U>struct TJsonWriterFactory{static FString* Create(FString* p){return p;}};
struct FJsonSerializer{
 static bool Deserialize(std::shared_ptr<FString> text,TSharedPtr<FJsonObject>& o){
  o.reset(new FJsonObject());return Json::TryParse(winrt::to_hstring(*text),o->value);
 }
 static bool Serialize(std::shared_ptr<FJsonObject> obj,FString* out){*out=winrt::to_string(obj->value.Stringify());return true;}
};
struct FSubsystemCollectionBase{};struct FDelegateHandle{};
struct UGameInstanceSubsystem{virtual void Initialize(FSubsystemCollectionBase&){} virtual void Deinitialize(){}};
struct Delegate{template<class T>FDelegateHandle AddLambda(T){return {};}void Remove(FDelegateHandle){}};
struct FCoreDelegates{static inline Delegate ApplicationWillEnterBackgroundDelegate,ApplicationHasReactivatedDelegate;};
template<class T>struct TWeakObjectPtr{T* p;TWeakObjectPtr(T* v):p(v){}T* Get()const{return p;}T* operator->()const{return p;}bool IsValid()const{return true;}};
struct IHttpRequest;
int code=202;
struct Response{int GetResponseCode()const{return code;}FString GetContentAsString(){return "{}";}};
using FHttpResponsePtr=TSharedPtr<Response>;using FHttpRequestPtr=std::shared_ptr<IHttpRequest>;
std::function<void()> delay;
std::vector<FString> sent;
struct IHttpRequest{
 FString body;
 void SetURL(FString){}void SetVerb(FString){}void SetHeader(FString,FString){}void SetContentAsString(FString b){body=b;}
 IHttpRequest& OnProcessRequestComplete(){return *this;}
 std::function<void(FHttpRequestPtr,FHttpResponsePtr,bool)> fn;
 template<class T>void BindLambda(T f){fn=f;}
 bool ProcessRequest(){sent.push_back(body);if(delay)delay();fn({},FHttpResponsePtr(new Response),true);return true;}
};
struct FHttpModule{static FHttpModule Get(){return {};} auto CreateRequest(){return std::make_shared<IHttpRequest>();}};


'''

TEST = r'''
void check(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
template<class Client> void test(){
 Client c;
 using Mode=typename Client::EConsentMode;
 auto full=[&]{c.SetConsent(Mode::ConsentedAnalytics,"token");};
 auto strict=[&]{c.SetConsent(Mode::StrictlyNecessaryOnly,"token");};
 auto emit=[&](bool required,const FString& payload="{}"){c.EmitEvent("session.resume",payload,1,required);};
 auto flush=[&]{c.FlushAsync("invalid");};
 auto rows=[](auto& s){return std::count(s.begin(),s.end(),'\n');};
 full();
 emit(true,"{\n \"s\" : \"kept spaces\" \n}");
 emit(true,"[123]");emit(true,"{\"a\":}");emit(true,"{}{}");
 flush();
 check(sent.size()==1&&rows(sent[0])==1&&sent[0].find("kept spaces")!=FString::npos,"framing");
 sent.clear();
 emit(false,"{\"consent_tier\":\"strictly_necessary\"}");emit(true);strict();flush();
 check(sent.size()==1&&rows(sent[0])==1&&sent[0].find("consented_analytics")==FString::npos,"queue consent");
 sent.clear();full();emit(false);emit(true);c.FlushSpoolSync();
 check(disk.size()==1&&rows(disk.begin()->second)==2,"spool both");
 strict();unreadable=true;c.DrainNextSpoolAsync();
 check(disk.size()==1&&sent.empty(),"read failure removed segment");
 unreadable=false;c.DrainNextSpoolAsync();
 check(sent.size()==1&&disk.empty()&&rows(sent[0])==1&&sent[0].find("strictly_necessary")!=FString::npos,"replay consent");
 disk["fake/TelemetrySpool/seg_empty.jsonl"]="";c.DrainNextSpoolAsync();
 check(disk.empty()&&sent.size()==1,"empty segment");
 sent.clear();full();emit(false);emit(true);code=503;delay=[&]{strict();full();};flush();delay={};
 code=202;flush();check(sent.size()==2&&rows(sent.back())==1&&sent.back().find("strictly_necessary")!=FString::npos,"retry consent");
 sent.clear();
 for(int i=0;i<8;i++)disk[FString::Printf("fake/TelemetrySpool/seg_0%d.jsonl",i)]="prior";
 emit(true);failwrite=true;c.FlushSpoolSync();
 check(disk.size()==8,"early eviction");failwrite=false;shortwrite=true;c.FlushSpoolSync();
 check(disk.size()==8&&disk.rbegin()->second=="prior","short write");shortwrite=false;c.FlushSpoolSync();
 check(disk.size()==8&&disk.rbegin()->second.find("persisted_session_flag")!=FString::npos,"failed write removed queue");
 disk.clear();
 for(int i=0;i<2049;i++)c.EmitEvent("session.resume","{}",1,true);
 for(int j=0;j<4;j++)flush();
 size_t n=0;
 for(auto& s:sent){check(s.size()<=524288,"raw cap");n+=rows(s);}
 check(n==2048&&sent.size()>1,"queue size");
 sent.clear();
 for(int i=0;i<1638;i++)emit(true);
 c.EmitEvent("session.resume","{}",2,true);
 c.FlushSpoolSync();
 check(disk.size()>1,"spool cap");
 FString legacy;
 for(auto& [key,s]:disk){check(s.size()<=524288,"segment size");legacy+=s;}
 check(rows(legacy)==1638,"watermark");
 disk.clear();disk["fake/TelemetrySpool/seg_old.jsonl"]=legacy;
 for(int i=0;i<4;i++)c.DrainNextSpoolAsync();
 n=0;for(auto& s:sent){check(s.size()<=524288,"replay cap");n+=rows(s);}
 check(n==1638&&disk.empty(),"lost tail");
 code=413;emit(true);flush();check(disk.empty(),"poison retry");
 std::cout<<"framing, consent, failed read/write, rotation, caps, replay and watermarks passed\n";
}
int main(int argc,char**argv){
 winrt::init_apartment();
 try{test<UStudioTelemetrySubsystem>();}
 catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
 return 0;
}
'''

if __name__ == "__main__":
    unittest.main()

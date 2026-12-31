import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1] / ".agents/skills/character-artist/resources/runtime"
CSC = shutil.which("csc") or Path("C:/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/MSBuild/Current/Bin/Roslyn/csc.exe")


class PoseTests(unittest.TestCase):
    def test_godot_zone_transitions(self):
        s = (ROOT / "godot_modular_assembler.gd").read_text(encoding="utf8")
        zones, rules = (json.loads(re.sub(r",\s*}", "}", s.split(f"const {key}: Dictionary = ")[1].split("\n\n")[0]))
                        for key in ("INTERACTION_ZONES", "ZONE_MORPH_RULES"))
        body = s.split("func apply_interaction_states(")[1].split("\n", 1)[1].split("\tcurrent_zone_states")[0]
        body = re.sub(r"var (\w+)(?:: \w+)? :?=", r"\1 =", body)
        body = body.replace("allowed.has(state)", "state in allowed").replace("ZONE_MORPH_RULES.has(rule_key)", "rule_key in ZONE_MORPH_RULES")
        body = body.replace('"%s:%s" % [zone, resolved[zone]]', '"%s:%s" % (zone, resolved[zone])')
        body = body.replace('"%s:%s" % [zone, candidate]', '"%s:%s" % (zone, candidate)')
        weights = {}
        def apply(slot, row):
            weights.setdefault(slot, {"smile": 0.37}).update(row)
        env = dict(INTERACTION_ZONES=zones, ZONE_MORPH_RULES=rules, String=str, _apply_slot_blend_shapes=apply)
        for zone, allowed in zones.items():
            for state in allowed + list(reversed(allowed)) + ["invalid"]:
                env["requested_states"] = {zone: state}
                exec("if True:\n" + body, env)
                active = rules.get(f"{zone}:{state if state in allowed else allowed[0]}", {})
                for candidate in allowed:
                    for slot, morphs in rules.get(f"{zone}:{candidate}", {}).items():
                        for morph in morphs:
                            self.assertEqual(weights.get(slot, {}).get(morph, 0), active.get(slot, {}).get(morph, 0), (state, morph))
                        self.assertEqual(weights.get(slot, {}).get("smile", 0.37), 0.37)

    @unittest.skipUnless(Path(CSC).is_file(), "requires Roslyn and .NET Framework")
    def test_unity_pose(self):
        source = (ROOT / "UnityModularCharacterAssembler.cs").read_text(encoding="utf8")
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "Pose.cs"
            src.write_text(source + STUBS, encoding="utf8")
            result = subprocess.run([str(CSC), "/nologo", "/langversion:latest", src.name], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout)
            run = subprocess.run([str(src.with_suffix(".exe"))], cwd=tmp, text=True, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stdout)


STUBS = """
namespace UnityEngine.Rendering { enum CompareFunction { Equal,Always } enum StencilOp { Replace } }
namespace UnityEngine.Rendering.Universal { class Placeholder {} }
namespace UnityEngine {
 public class MonoBehaviour {}
 public class SerializeField:Attribute {}
 public class Transform {
  public string name; public Transform parent; public Vector3 localPosition;
  public Vector3 position {get=>(parent?.position??Vector3.zero)+localPosition; set=>localPosition=value-(parent?.position??Vector3.zero);}
  public T[] GetComponentsInChildren<T>(bool b)=>new[]{(T)(object)this};
 }
 public struct Vector3 {
  public float y;
  public float magnitude=>Math.Abs(y);
  public static float Distance(Vector3 a,Vector3 b)=>(a-b).magnitude;
  public static Vector3 ClampMagnitude(Vector3 v,float cap)=>new Vector3(Math.Max(-cap,Math.Min(cap,v.y)));
  public Vector3(float v){y=v;}
  public static Vector3 down=>new Vector3(-1);
  public static Vector3 zero=>new Vector3(0);
  public static Vector3 operator +(Vector3 a,Vector3 b)=>new Vector3(a.y+b.y);
  public static Vector3 operator -(Vector3 a,Vector3 b)=>new Vector3(a.y-b.y);
  public static Vector3 operator *(Vector3 a,float b)=>new Vector3(a.y*b);
  public static bool operator ==(Vector3 a, Vector3 b)=>a.y==b.y;
  public static bool operator !=(Vector3 a, Vector3 b)=>a.y!=b.y;
  public static Vector3 Lerp(Vector3 a,Vector3 b,float t)=>a+(b-a)*t;
 }
 public class Time { public static float deltaTime; }
 public class Mathf {
  public static int Min(int a,int b)=>Math.Min(a,b);
  public static float Min(float a,float b)=>Math.Min(a,b);
  public static float Max(float a,float b)=>Math.Max(a,b);
  public static int Clamp(int a,int b,int c)=>Math.Min(c,Math.Max(a,b));
  public static float Clamp01(float x)=>Math.Min(1,Math.Max(0,x));
 }
 public class Mesh {
  public string name; public void CombineMeshes(params object[] a){}
  public int GetBlendShapeIndex(string s)=>s=="waist_hem_tuck_shrink"?0:-1;
 }
 public class CombineInstance {public Mesh mesh; public Matrix4x4 transform;}
 public class Matrix4x4 {public static Matrix4x4 identity;}
 public class RectInt {public int x,y,width,height;public RectInt(params int[] a){}}
 public class Texture2D {public int width,height; public Texture2D(params object[] a){}}
 public class Texture2DArray {}
 public enum TextureFormat {RGBA32}
 public class Renderer {public void GetPropertyBlock(object o){} public void SetPropertyBlock(object o){}}
 public class SkinnedMeshRenderer:Renderer {
  public Mesh sharedMesh=new Mesh();public Transform[] bones;public Transform rootBone;public bool enabled;
  public float[] weights={0,37}; public void SetBlendShapeWeight(int idx,float value)=>weights[idx]=value;
 }
 public class Graphics {public static void CopyTexture(params object[] a){}}
 public class Shader {public static int PropertyToID(string name)=>0;public static Shader Find(string name)=>null;}
 public class MaterialPropertyBlock {
  public void SetInteger(params object[] a){} public void SetFloat(params object[] a){}
  public void SetInt(params object[] a){} public void SetVector(params object[] a){}
  public void SetTexture(params object[] a){} public void SetMatrix(params object[] a){}
 }
 public class Material:MaterialPropertyBlock {public Shader shader; public void EnableKeyword(string k){} public void DisableKeyword(string k){}}
}
namespace Studio.ModularCharacter.Runtime {
 class Test {
  static int Main(){
   var a=new UnityModularCharacterAssembler();
   var bone=new Transform{name="Hair",localPosition=new Vector3(7)};
   var renderer=new SkinnedMeshRenderer();
   var flags=System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic;
   a.GetType().GetField("frontBuffer",flags).SetValue(a,renderer);
   a.GetType().GetField("skeletonRoot",flags).SetValue(a,bone);
   a.GetType().GetMethod("Awake",flags).Invoke(a,null);
   a.ApplyInteractionStates(new Dictionary<string,string>{{"waist_hem","tucked"}},null,0);
   if(renderer.weights[0]!=100)return 1;
   a.ApplyInteractionStates(null,null,0);
   if(renderer.weights[0]!=0||renderer.weights[1]!=37)Console.WriteLine("stale morph");
   if(!a.RegisterSpringChain(new SpringChainSpec{RootBone="Hair",LeafBone="Hair_Tip",Bones=new[]{"Hair"},GravityPower=9,Drag=1,Stiffness=3}))return 2;
   float dt=UnityModularCharacterAssembler.FixedSpringSubstepSec;
   a.StepFastSpringBone(dt);
   if(Math.Abs(bone.position.y-(7-9*dt*dt*0.95f))>0.00001f){Console.WriteLine("missing displacement");return 3;}
   for(int i=0;i<600;i++)a.StepFastSpringBone(dt);
   if(bone.position.y<6.94f)return 4;
   bone.localPosition=new Vector3(12);
   a.StepFastSpringBone(dt);
   if(bone.position.y>=12||bone.position.y<11.94f)return 5;
   a.ResetDynamics();
   if(bone.position.y!=12)return 6;
   a.StepFastSpringBone(dt);
   a.SetMasterLod(2);
   a.StepFastSpringBone(dt);
   if(bone.position.y!=12)return 7;
   var free=new UnityModularCharacterAssembler();
   bone.parent=new Transform{localPosition=new Vector3(7)};
   bone.localPosition=new Vector3(-0.125f);
   free.GetType().GetField("skeletonRoot",flags).SetValue(free,bone);
   free.GetType().GetMethod("Awake",flags).Invoke(free,null);
   if(!free.RegisterSpringChain(new SpringChainSpec{RootBone="Hair",LeafBone="Hair_Tip",Bones=new[]{"Hair"},GravityPower=1,Drag=1,Stiffness=0}))return 9;
   for(int i=0;i<36000;i++)free.StepFastSpringBone(dt);
   if(!(bone.localPosition.y>=-0.25f && bone.localPosition.y< -0.125f)){Console.WriteLine("unbounded spring travel");return 10;}
   free.GetType().GetMethod("OnDisable",flags).Invoke(free,null);
   if(bone.localPosition.y!=-0.125f)return 11;
   free.StepFastSpringBone(dt);
   free.RebuildCanonicalBoneMap();
   if(bone.localPosition.y!=-0.125f)return 12;
   return renderer.weights[0]==0&&renderer.weights[1]==37?0:8;
  }
 }
}
"""
if __name__ == "__main__":
    unittest.main()

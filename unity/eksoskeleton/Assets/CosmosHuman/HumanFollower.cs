using System.Collections.Generic;
using UnityEngine;

namespace Cosmos.Human
{
    // The mechanical rig owns the pose. Each bone retains its fitted, inboard offset
    // in driver space, including during the kinematic/dynamic hand-off.
    [DefaultExecutionOrder(450),DisallowMultipleComponent]
    public sealed class HumanFollower : MonoBehaviour
    {
        public GameObject fittedPatient;
        public Vector3 leftGripOffset,rightGripOffset;
        public Vector3 leftShoeOffset,rightShoeOffset;
        [Range(0,.14f)] public float shoulderDrop=.094f;
        public SkinnedMeshRenderer Skin { get; private set; }
        public IReadOnlyList<Binding> Links => links;
        readonly List<Binding> links=new();
        public struct Binding
        {
            public Transform bone,driver;
            public Vector3 point;
            public Quaternion rotation;
            public Vector3 Target => driver.TransformPoint(point);
            public Quaternion Orientation => driver.rotation*rotation;
        }

        readonly List<ArmChain> arms=new();
        Mesh fitted;
        void OnDestroy(){if(fitted)Destroy(fitted);}

        // Use the fitted bind axes, not a humanoid convention for bone roll.
        sealed class ArmChain
        {
            readonly Binding upper,lower,hand;
            readonly Transform torso;
            readonly Vector3 shoulder,upperAxis,lowerAxis;
            readonly Quaternion upperRest,lowerRest;
            readonly float a,b,side;
            public ArmChain(Binding u,Binding l,Binding h,Transform chest,float sign)
            {
                upper=u;lower=l;hand=h;torso=chest;side=sign;
                shoulder=torso.InverseTransformPoint(u.Target);
                var inv=Quaternion.Inverse(torso.rotation);
                upperAxis=inv*(l.Target-u.Target);lowerAxis=inv*(h.Target-l.Target);
                a=upperAxis.magnitude;b=lowerAxis.magnitude;
                upperRest=inv*u.Orientation;lowerRest=inv*l.Orientation;
            }
            public void Solve(float minFlex,float maxFlex,float spread)
            {
                var s=torso.TransformPoint(shoulder);
                var wrist=hand.Target;
                var axis=(wrist-s).normalized;
                float Reach(float flex)=>Mathf.Sqrt(a*a+b*b+2*a*b*Mathf.Cos(flex*Mathf.Deg2Rad));
                float d=Mathf.Clamp(Vector3.Distance(wrist,s),Reach(maxFlex),Reach(minFlex));
                // Shoulder girdle follows the grip at the reach boundary.
                s=wrist-axis*d;
                float x=(a*a-b*b+d*d)/(2*d);
                var pole=lower.Target+torso.right*(side*spread);
                var bend=Vector3.ProjectOnPlane(pole-s,axis);
                if(bend.sqrMagnitude<.0001f) bend=Vector3.ProjectOnPlane(torso.up*-1+torso.right*side*.3f,axis);
                var elbow=s+axis*x+bend.normalized*Mathf.Sqrt(Mathf.Max(0,a*a-x*x));
                var q=torso.rotation;
                upper.bone.SetPositionAndRotation(s,Quaternion.FromToRotation(q*upperAxis,elbow-s)*q*upperRest);
                lower.bone.SetPositionAndRotation(elbow,Quaternion.FromToRotation(q*lowerAxis,wrist-elbow)*q*lowerRest);
                hand.bone.SetPositionAndRotation(wrist,hand.Orientation);
            }
        }
        [Range(3,25)] public float minimumFlexion=10;
        [Range(105,145)] public float maximumFlexion=135;
        [Range(0,.04f)] public float elbowSpread=.012f;

        // Relax only the fitted elbow patch. Weld coincident UV copies for
        // the smoothing pass so a texture seam cannot open under flexion.
        static void RoundElbows(Mesh mesh,Vector3[] v,float[] mask)
        {
            var ids=new Dictionary<Vector3Int,int>();
            var group=new int[v.Length];
            var neighbors=new Dictionary<int,HashSet<int>>();
            for(int i=0;i<v.Length;i++){
                var key=Vector3Int.RoundToInt(v[i]*100000);
                if(!ids.TryGetValue(key,out group[i]))ids[key]=group[i]=i;
                if(mask[i]>0)neighbors[group[i]]=new HashSet<int>();
            }
            var triangles=mesh.triangles;
            for(int i=0;i<triangles.Length;i+=3)
                for(int j=0;j<3;j++){
                    int a=group[triangles[i+j]];
                    if(!neighbors.TryGetValue(a,out var ring))continue;
                    ring.Add(group[triangles[i+(j+1)%3]]);
                    ring.Add(group[triangles[i+(j+2)%3]]);
                }
            var next=(Vector3[])v.Clone();
            for(int k=0;k<22;k++){
                foreach(var pair in neighbors){
                    var mean=Vector3.zero;
                    foreach(int n in pair.Value)mean+=v[n];
                    int a=pair.Key;
                    if(pair.Value.Count>0)next[a]=Vector3.Lerp(v[a],mean/pair.Value.Count,mask[a]*.56f);
                }
                for(int i=0;i<v.Length;i++)if(mask[i]>0)v[i]=next[group[i]];
            }
            mesh.vertices=v;
            mesh.RecalculateNormals();
            mesh.RecalculateTangents();
        }

        void Awake()
        {
            if(!enabled||!fittedPatient)return;
            var parts=new Dictionary<string,Transform>();
            foreach(var t in GetComponentsInChildren<Transform>(true))parts.TryAdd(t.name,t);
            foreach(string side in new[]{"_L","_R"})
                foreach(string name in new[]{"Hip","Knee","Ankle","Crutch_Ctrl","ArmPivot"})
                    if(!parts.ContainsKey(name+side)){Debug.LogError("Missing patient binding "+name+side,this);return;}
            if(!parts.ContainsKey("UpperBody_Pivot"))return;
            var patient=Instantiate(fittedPatient,transform.position,transform.rotation*Quaternion.Euler(90,0,0));
            patient.transform.SetParent(transform,true);
            Skin=patient.GetComponentInChildren<SkinnedMeshRenderer>();
            var bones=new Dictionary<string,Transform>();
            foreach(var bone in Skin.bones)bones.Add(bone.name,bone);

            void Bind(string key,Transform source,Vector3 offset=default)
            {
                Transform bone=bones[key];
                links.Add(new Binding{bone=bone,driver=source,
                    point=source.InverseTransformPoint(bone.position+patient.transform.rotation*offset),
                    rotation=Quaternion.Inverse(source.rotation)*bone.rotation});
            }
            Bind("Hips",transform);
            Bind("Spine02",parts["UpperBody_Pivot"]);
            foreach(string side in new[]{"_L","_R"})
            {
                bool left=side=="_L";
                // Reuse the strap mesh on a fitted child without moving the source reference.
                var strap=parts["Shoulder_Strap"+side];
                var cover=new GameObject("Fitted shoulder webbing");
                cover.transform.SetParent(strap,false);
                cover.transform.position-=patient.transform.up*shoulderDrop;
                cover.transform.localScale=new Vector3(.96f,.92f,1);
                cover.AddComponent<MeshFilter>().sharedMesh=strap.GetComponent<MeshFilter>().sharedMesh;
                var strapRenderer=strap.GetComponent<MeshRenderer>();
                cover.AddComponent<MeshRenderer>().sharedMaterials=strapRenderer.sharedMaterials;
                strapRenderer.enabled=false;
                string prefix=left?"Left":"Right";
                Bind(prefix+"UpLeg",parts["Hip"+side]);
                Bind(prefix+"Leg",parts["Knee"+side]);
                Bind(prefix+"Foot",parts["Ankle"+side],left?leftShoeOffset:rightShoeOffset);
                Bind(prefix+"Arm",parts["ArmPivot"+side]);
                Bind(prefix+"ForeArm",parts["Crutch_Ctrl"+side]);
                Bind(prefix+"Hand",parts["Crutch_Ctrl"+side],left?leftGripOffset:rightGripOffset);
            }
            if(GetComponent<Cosmos.Biomechanics.GaitLab>())
            {
                // Keep the imported asset intact. Feather the sleeve and skin
                // through a 12 cm band around the fitted elbow.
                fitted=Instantiate(Skin.sharedMesh);
                var v=fitted.vertices;
                var weights=fitted.boneWeights;
                var mask=new float[v.Length];
                var rig=Skin.bones;
                foreach(string prefix in new[]{"Left","Right"})
                {
                    int u=System.Array.IndexOf(rig,bones[prefix+"Arm"]);
                    int f=System.Array.IndexOf(rig,bones[prefix+"ForeArm"]);
                    Binding Find(int index)=>links.Find(link=>link.bone==rig[index]);
                    var upper=Find(u);var lower=Find(f);
                    var hand=links.Find(link=>link.bone==bones[prefix+"Hand"]);
                    arms.Add(new ArmChain(upper,lower,hand,parts["UpperBody_Pivot"],prefix=="Left"?-1:1));
                    links.Remove(upper);links.Remove(lower);links.Remove(hand);
                    int count=0;
                    var axis=(hand.Target-upper.Target).normalized;
                    for(int i=0;i<v.Length;i++)
                    {
                        var w=weights[i];
                        if(w.boneIndex0!=u && w.boneIndex0!=f)continue;
                        var offset=Skin.transform.TransformPoint(v[i])-lower.Target;
                        float t=Vector3.Dot(offset,axis);
                        mask[i]=Mathf.SmoothStep(0,1,Mathf.InverseLerp(.146f,.052f,offset.magnitude));
                        if(Mathf.Abs(t)>.065f||offset.magnitude>.12f)continue;
                        float blend=Mathf.SmoothStep(0,1,Mathf.InverseLerp(-.065f,.065f,t));
                        weights[i]=new BoneWeight{boneIndex0=u,weight0=1-blend,boneIndex1=f,weight1=blend};
                        count++;
                    }
                    #if UNITY_EDITOR
                    Debug.Log($"{prefix} elbow vertices={count} upper={Vector3.Distance(upper.Target,lower.Target):F3} lower={Vector3.Distance(lower.Target,hand.Target):F3}");
                    #endif
                }
                RoundElbows(fitted,v,mask);
                fitted.boneWeights=weights;Skin.sharedMesh=fitted;
            }
            foreach(var part in parts.Values)
                if((part.name.StartsWith("Man_")||part.name.StartsWith("Arm_"))&&part.TryGetComponent<MeshRenderer>(out var r))
                    r.enabled=false;
            LateUpdate();
        }
        void LateUpdate()
        {
            foreach(var link in links)link.bone.SetPositionAndRotation(link.Target,link.Orientation);
            foreach(var arm in arms)arm.Solve(minimumFlexion,maximumFlexion,elbowSpread);
        }
    }
}

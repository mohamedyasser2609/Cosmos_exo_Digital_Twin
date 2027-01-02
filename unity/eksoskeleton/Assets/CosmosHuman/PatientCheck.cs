#if UNITY_EDITOR
using System.Collections;
using System.IO;
using System.Linq;
using UnityEngine;
using UnityEditor;
using CosmosBionics.DigitalTwin;

// Opt-in Editor test only. Never scheduled in the production scene.
[DefaultExecutionOrder(500)]
public sealed class PatientCheck : MonoBehaviour
{
    SphereCollider[] tips;
    float lowestTip=float.MaxValue;
    Cosmos.Human.HumanFollower human;
    float positionError,angleError;
    int samples;
    void LateUpdate()
    {
        if(human && human.enabled)
        {
            foreach(var link in human.Links)
            {
                positionError=Mathf.Max(positionError,Vector3.Distance(link.Target,link.bone.position));
                angleError=Mathf.Max(angleError,Quaternion.Angle(link.Orientation,link.bone.rotation));
            }
            samples++;
        }
        if(tips==null)return;
        foreach(var tip in tips)
            lowestTip=Mathf.Min(lowestTip,tip.transform.position.y-tip.radius*tip.transform.lossyScale.x);
    }
    bool priorBackground;
    void Awake()
    {
        priorBackground=Application.runInBackground;
        Application.runInBackground=true;
    }
    void OnDestroy(){Application.runInBackground=priorBackground;}
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    static void Begin()
    {
        if (UnityEngine.SceneManagement.SceneManager.GetActiveScene().path != "Assets/CosmosHuman/Validation.unity"
            || !SessionState.GetBool("Cosmos.HumanCheck", false)) return;
        SessionState.SetBool("Cosmos.HumanCheck",false);
        GameObject.Find("Eksoskeleton0.1").AddComponent<PatientCheck>();
    }

    string prefix;
    Vector3[] neutral;
    void Record(string s) => File.AppendAllText(prefix+".txt",s+"\n");
    void InspectFit()
    {
        if(!human||!human.enabled)return;
        var skin=human.Skin;
        var mesh=new Mesh();
        skin.BakeMesh(mesh);
        var points=mesh.vertices;
        for(int i=0;i<points.Length;i++)points[i]=skin.transform.TransformPoint(points[i]);
        neutral=points;
        Record($"surface {points.Length} vertices y {points.Min(v=>v.y):F4}..{points.Max(v=>v.y):F4}");
        foreach(int s in new[]{-1,1})
        {
            var shoe=points.Where(v=>v.x*s>0 && v.y<.08f).ToArray();
            Record($"shoe {s} y {shoe.Min(v=>v.y):F5} x {shoe.Min(v=>v.x):F4}..{shoe.Max(v=>v.x):F4} z {shoe.Min(v=>v.z):F4}..{shoe.Max(v=>v.z):F4}");
            var grip=GetComponentsInChildren<Transform>().First(t=>t.name=="Crutch_Grip_"+(s<0?"L":"R"));
            var hand=points.Select(v=>grip.parent.InverseTransformDirection(v-grip.position)).Where(v=>Mathf.Abs(v.y)<.065f && Mathf.Abs(v.x)<.05f && Mathf.Abs(v.z)<.05f).ToArray();
            var distances=hand.Select(v=>new Vector2(v.x,v.z).magnitude).ToArray();
            Record($"hand {s} near grip {hand.Length} minimum radius {distances.Min():F5} inside 15mm cylinder {distances.Count(r=>r<.015f)}");
            foreach(var zone in new[]{new Vector3(.080f,.8f,.094f),new Vector3(.080f,.66f,.086f),new Vector3(.070f,.45f,.0775f),new Vector3(.070f,.3f,.068f)})
            {
                var radii=points.Where(v=>v.x*s>0 && Mathf.Abs(v.y-zone.y)<.014f && Mathf.Abs(v.x)<.194f)
                    .Select(v=>new Vector2(s*v.x-zone.x,v.z).magnitude).OrderBy(r=>r).ToArray();
                if(radii.Length>0)Record($"leg {s} y {zone.y} outer radius {zone.z} p95 {radii[(int)(radii.Length*.95f)]:F4} max {radii.Last():F4}");
            }
        }
        Destroy(mesh);
    }
    void CheckSoles(string pose,Transform[] legs)
    {
        if(!human||!human.enabled)return;
        var skin=human.Skin;
        var sample=new Mesh();
        skin.BakeMesh(sample);
        var vertices=sample.vertices;
        var low=new[]{float.MaxValue,float.MaxValue};
        for(int i=0;i<vertices.Length;i++)
        {
            if(neutral[i].y>.032f)continue;
            int side=neutral[i].x<0?0:1;
            var ankle=legs[4+side];
            var delta=skin.transform.TransformPoint(vertices[i])-ankle.position;
            low[side]=Mathf.Min(low[side],Vector3.Dot(delta,ankle.forward)+.08f);
        }
        Record($"{pose} minimum sole clearance {low[0]:F5} {low[1]:F5} m");
        Destroy(sample);
    }
    void Capture(RenderTexture rt,string label)
    {
        var old=RenderTexture.active;
        RenderTexture.active=rt;
        var tex=new Texture2D(rt.width,rt.height,TextureFormat.RGB24,false);
        tex.ReadPixels(new Rect(0,0,rt.width,rt.height),0,0);
        File.WriteAllBytes(prefix+"-"+label+".jpg",tex.EncodeToJPG(94));
        Destroy(tex);
        RenderTexture.active=old;
    }

    IEnumerator Start()
    {
        yield return null;
        var p=GetComponent<ExoTelemetryPlayer>();
        var rag=GetComponent<ExoRagdollController>();
        var camera=p.targetCamera;
        var rt=new RenderTexture(1920,1080,24);
        camera.targetTexture=rt;
        Directory.CreateDirectory("Phase2Evidence");
        var kit=GetComponent<Cosmos.Human.HumanFollower>();
        human=kit;
        prefix="Phase2Evidence/"+(kit && kit.enabled?"after":"before");
        var cables=GetComponentsInChildren<Cosmos.Mechanical.Loom>();
        var shortest=cables.Select(c=>float.MaxValue).ToArray();
        var longest=new float[cables.Length];
        float gap=0;
        File.WriteAllText(prefix+".txt","1920x1080 Editor camera target "+SystemInfo.graphicsDeviceName+"\n");
        var joints=GetComponentsInChildren<ConfigurableJoint>();
        var motors=GetComponentsInChildren<Renderer>().Where(r=>r.name.Contains("_Motor_")).ToArray();
        Record($"Bodies {GetComponentsInChildren<Rigidbody>().Length} colliders {GetComponentsInChildren<Collider>().Length} motors {motors.Length}");
        foreach(var j in joints) Record($"{j.name} {j.axis} {j.lowAngularXLimit.limit}..{j.highAngularXLimit.limit}");
        foreach(var c in GetComponentsInChildren<Collider>())Record(c.name+" "+c.bounds);
        for(int i=0;i<15;i++) yield return null;
        var visible=GetComponentsInChildren<MeshFilter>().Where(m=>m.GetComponent<Renderer>().enabled).ToArray();
        long triangles=0;
        foreach(var filter in visible)
            for(int sub=0;sub<filter.sharedMesh.subMeshCount;sub++)
                triangles+=filter.sharedMesh.GetIndexCount(sub)/3;
        if(kit && kit.Skin)triangles+=kit.Skin.sharedMesh.GetIndexCount(0)/3;
        Record($"meshes {visible.Length} triangles {triangles}");
        p.autoPlay=false;
        p.SelectScenario(0);
        var flags=System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic;
        var playing=typeof(ExoTelemetryPlayer).GetField("_isPlaying",flags);
        playing.SetValue(p,false);
        var legs=new[]{p.hipL,p.hipR,p.kneeL,p.kneeR,p.footL.parent,p.footR.parent};
        var rest=legs.Select(t=>t.localRotation).ToArray();
        var relative=legs.Select(t=>t.localPosition).ToArray();
        var fittings=GetComponentsInChildren<MeshFilter>().Where(m=>m.name=="Precision hardware").ToArray();
        var parents=fittings.Select(m=>m.transform.parent).ToArray();
        int detached=0;
        // Exercise only the isolated copy, with replay paused.
        p.enabled=false;
        transform.SetPositionAndRotation(Vector3.zero,Quaternion.Euler(-90,0,0));
        foreach(var t in legs)t.localRotation=Quaternion.identity;
        var bars=FindObjectsByType<MeshRenderer>()
            .Where(m=>m.enabled && m.name.StartsWith("Handrail_")).ToArray();
        foreach(var bar in bars)bar.enabled=false;
        yield return null;
        Physics.SyncTransforms();
        InspectFit();
        foreach(var c in GetComponentsInChildren<Collider>())
            if(c.name.Contains("Foot")||c.name.Contains("Tip")) Record($"neutral {c.name} low {c.bounds.min.y:F5}");
        foreach(var m in motors.Where(m=>m.name.Contains("Head")))
            Record($"{m.name} center error {(m.bounds.center-m.transform.parent.position).magnitude:F7} m");
        foreach(var angle in new[]{180,0,145,45,90})
        {
            camera.transform.rotation=Quaternion.Euler(9,angle,0);
            camera.transform.position=new Vector3(0,.90f,0)-camera.transform.forward*2.03f;
            camera.fieldOfView=53;
            for(int i=0;i<4;i++)yield return null;
            Capture(rt,"view"+angle);
        }
        camera.transform.rotation=Quaternion.Euler(8,112,0);
        camera.transform.position=new Vector3(-.14f,1.11f,0)-camera.transform.forward*.85f;
        for(int i=0;i<3;i++)yield return null;
        Capture(rt,"detail");
        camera.transform.rotation=Quaternion.Euler(8,90,0);
        camera.transform.position=new Vector3(0,.78f,0)-camera.transform.forward*2.35f;
        foreach(var t in legs)
        {
            var q=Quaternion.AngleAxis(t.name.StartsWith("Hip")?-32:t.name.StartsWith("Knee")?65:16, Vector3.right);
            t.localRotation=q;
            yield return null;
            CheckSoles(t.name,legs);
            Record(t.name+" angle error "+Quaternion.Angle(t.localRotation,q)+" axis "+t.right);
            Capture(rt,t.name);
            t.localRotation=Quaternion.identity;
        }
        foreach(var bar in bars)bar.enabled=true;
        for(int i=0;i<legs.Length;i++)legs[i].localRotation=rest[i];
        camera.fieldOfView=60;
        p.enabled=true;
        p.autoPlay=true;
        tips=GetComponentsInChildren<SphereCollider>();
        playing.SetValue(p,true);
        // Capture outside the timing windows, after the target has rendered the alert.
        for(int n=0;n<4;n++)
        {
            p.SelectScenario(n);
            if(n==0)
            {
                for(int i=1;i<=90;i++)
                {
                    yield return null;
                    if(i==36||i==90)Capture(rt,"walk"+i);
                }
                continue;
            }
            float deadline=Time.realtimeSinceStartup+9;
            while(Time.realtimeSinceStartup<deadline)
            {
                yield return null;
                var col=motors[0].sharedMaterial.GetColor("_BaseColor");
                if(col.r<=col.b)continue;
                yield return null;
                Capture(rt,"fault"+n);
                break;
            }
        }
        for(int n=0;n<4;n++)
        {
            p.SelectScenario(n);
            float start=Time.realtimeSinceStartup;
            int frames=0;
            float max=0;
            bool captured=false;
            float[] peak=new float[4];
            while(Time.realtimeSinceStartup-start<(n==3?6.3f:4.4f))
            {
                yield return null;
                frames++;
                for(int j=0;j<fittings.Length;j++)
                    if(fittings[j].transform.parent!=parents[j]||fittings[j].transform.localPosition!=Vector3.zero)detached++;
                for(int j=0;j<cables.Length;j++)
                {
                    shortest[j]=Mathf.Min(shortest[j],cables[j].Length);
                    longest[j]=Mathf.Max(longest[j],cables[j].Length);
                    gap=Mathf.Max(gap,cables[j].Error);
                }
                for(int k=0;k<4;k++)peak[k]=Mathf.Max(peak[k],Quaternion.Angle(legs[k].localRotation,rest[k]));
                var col=motors[0].sharedMaterial.GetColor("_BaseColor");
                if(n!=0 && col.r>col.b && !captured)
                {
                    captured=true;
                    Record($"scenario {n} color {col} uniform {motors.All(m=>m.sharedMaterial.GetColor("_BaseColor")==col)}");
                }
                for(int i=0;i<legs.Length;i++)max=Mathf.Max(max,(legs[i].localPosition-relative[i]).magnitude*100);
            }
            Record($"scenario {n} frames {frames} fps {frames/(Time.realtimeSinceStartup-start):F2} joint drift m {max} excursions {string.Join(",",peak)} root {transform.position}");
        }
        Record($"hardware groups {fittings.Length} detached samples {detached}");
        if(tips.Length>0)Record($"lowest tip during replay {lowestTip:F6} m");
        tips=null;
        for(int j=0;j<cables.Length;j++)Record($"{cables[j].name} nominal {cables[j].Nominal} {shortest[j]}..{longest[j]} m max gap {gap}");
        p.SelectScenario(0);
        foreach(bool trip in new[]{false,true})
        {
            yield return new WaitForSeconds(.6f);
            if(trip)p.TriggerManualTrip();else p.TriggerPushPerturbation();
            yield return new WaitForSeconds(1.9f);
            Capture(rt,trip?"trip":"push");
            Record($"trip={trip} ragdoll={rag.IsRagdoll} impact={rag.PeakImpactSpeed}");
            foreach(var c in cables) Record($"fall sample {c.name} length={c.Length} gap={c.Error}");
            p.RecoverFromTrip();
            yield return new WaitForSeconds(1.6f);
            Record($"recovered={!rag.IsRagdoll && !rag.IsRestoring} position={transform.position}");
        }
        camera.targetTexture=null;
        rt.Release();
        Destroy(rt);
        Record($"tracked frames {samples} maximum bone offset error {positionError} m angle error {angleError} degrees");
        Record("Complete");
        EditorApplication.isPlaying=false;
    }
}
#endif


#if UNITY_EDITOR
using System.Collections;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEditor;
using UnityEditor.Media;
using CosmosBionics.DigitalTwin;
using Cosmos.Human;
using Cosmos.Mechanical;
using static UnityEngine.Mathf;

namespace Cosmos.Biomechanics
{
    [DefaultExecutionOrder(800)]
    public sealed partial class MotionCheck : MonoBehaviour
    {
        const string Dir="Phase31/";
        const string Key="Cosmos.Motion";
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Launch()
        {
            if(UnityEngine.SceneManagement.SceneManager.GetActiveScene().path!="Assets/CosmosBiomechanics/Validation.unity")return;
            string mode=SessionState.GetString(Key,"");
            if(mode=="")return;
            SessionState.EraseString(Key);
            var root=GameObject.Find("Eksoskeleton0.1");
            var lab=root.GetComponent<GaitLab>();
            if(mode!="hud33")lab.Resume();

            root.AddComponent<MotionCheck>().mode=mode;
        }
        string mode;
        GaitLab lab;
        ExoTelemetryPlayer p;
        HumanFollower human;
        ExoRagdollController rag;
        Loom[] wires;
        Transform[] feet;
        SphereCollider[] balls;
        ExoFrame[] frames;
        Camera cam;
        RenderTexture rt;
        Texture2D rgb;
        bool cameraOverride,prior;
        int oldRate;
        float yaw;
        string file;
        void Awake(){prior=Application.runInBackground;Application.runInBackground=true;oldRate=Time.captureFramerate;}
        void OnDestroy()
        {
            Time.captureFramerate=oldRate;
            if(testKeys!=null&&testKeys.added)UnityEngine.InputSystem.InputSystem.RemoveDevice(testKeys);
            if(game&&gizmo!=null)gizmo.SetValue(game,priorGizmo);
            Application.runInBackground=prior;
            if(cam && cam.targetTexture==rt)cam.targetTexture=null;
            if(rt){rt.Release();Destroy(rt);}
            if(rgb)Destroy(rgb);
        }
        void Log(string line)=>File.AppendAllText(file,line+"\n");
        void LateUpdate()
        {
            if(reviewing){View34();return;}
            if(!cameraOverride)return;
            cam.transform.rotation=Quaternion.Euler(7,yaw,0);
            var focus=new Vector3(0,.891f,1.28f);
            cam.transform.position=focus-cam.transform.forward*(yaw==90?3.65f:4.8f);
        }

        void Target(int w,int h)
        {
            if(rt){cam.targetTexture=null;rt.Release();Destroy(rt);Destroy(rgb);}
            cam.targetTexture=rt=new RenderTexture(w,h,24);
            rgb=new Texture2D(w,h,TextureFormat.RGB24,false);
        }
        void Snap(string name)
        {
            var old=RenderTexture.active;
            RenderTexture.active=rt;
            rgb.ReadPixels(new Rect(0,0,rt.width,rt.height),0,0);
            RenderTexture.active=old;
            File.WriteAllBytes(Dir+name+".jpg",rgb.EncodeToJPG(90));
        }

        // Bounds test for rigid parts is conservative. Skin uses actual posed vertices.
        void ChairClearance(int frame)
        {
            var skin=human.Skin;
            var mesh=new Mesh();
            skin.BakeMesh(mesh);
            var vs=mesh.vertices;
            int inside=0;
            float depth=0;
            var pairs=new HashSet<string>();
            foreach(var box in lab.chair.GetComponentsInChildren<BoxCollider>())
            {
                var b=box.bounds;
                var lo=b.min;var hi=b.max;
                foreach(var r in GetComponentsInChildren<MeshRenderer>())
                    if(r.enabled&&b.Intersects(r.bounds))pairs.Add(r.name+"/"+box.name);
                for(int i=0;i<vs.Length;i++)
                {
                    var v=skin.transform.TransformPoint(vs[i]);
                    if(!b.Contains(v))continue;
                    inside++;
                    var a=v-lo;var c=hi-v;
                    depth=Max(depth,Min(Min(a.x,c.x),Min(Min(a.y,c.y),Min(a.z,c.z))));
                }
            }
            Destroy(mesh);
            float gap=0,stretch=0;
            foreach(var wire in wires)
            {
                gap=Max(gap,wire.Error);
                stretch=Max(stretch,wire.Length-wire.Nominal);
            }
            Log($"transfer frame {frame} skinInside {inside} maxDepth_mm {depth*1000:F2} cableGap_mm {gap*1000:F4} extraLength_mm {stretch*1000:F2} candidates {string.Join(",",pairs)}");
        }

        IEnumerator Start()
        {
            Directory.CreateDirectory(mode.EndsWith("33")?"Phase33":Dir);
            file=mode=="hud33"?"Phase33/controls.txt":mode=="verify33"?"Phase33/verification.txt":Dir+mode+".txt";
            if(mode.EndsWith("34"))file="Phase34/"+mode+".txt";
            File.WriteAllText(file,SystemInfo.graphicsDeviceName+" "+mode+"\n");
            lab=GetComponent<GaitLab>();p=GetComponent<ExoTelemetryPlayer>();
            human=GetComponent<HumanFollower>();rag=GetComponent<ExoRagdollController>();
            wires=GetComponentsInChildren<Loom>();cam=p.targetCamera;
            feet=new[]{p.footL,p.footR};balls=GetComponentsInChildren<SphereCollider>();
            frames=JsonUtility.FromJson<ExoReplayBundle>(File.ReadAllText(Path.Combine(Application.streamingAssetsPath,p.bundleFileName))).scenarios[0].frames;
            if(mode.EndsWith("34")){yield return Review34();EditorApplication.isPlaying=false;yield break;}
            if(mode=="verify33"){
                Time.captureFramerate=30;
                float gap=0,angle=0,cable=0,minLength=float.MaxValue,maxLength=0;
                var end=new WaitForEndOfFrame();
                for(int i=0;i<540;i++){
                    yield return end;
                    foreach(var link in human.Links){
                        gap=Max(gap,Vector3.Distance(link.bone.position,link.Target));
                        angle=Max(angle,Quaternion.Angle(link.bone.rotation,link.Orientation));
                    }
                    foreach(var wire in wires)cable=Max(cable,wire.Error);
                    minLength=Min(minLength,wires[0].Length);
                    maxLength=Max(maxLength,wires[0].Length);
                    if(i==450||i==539)Trace("longWalk");
                }
                Log($"links={human.Links.Count} maxGap_mm={gap*1000:F5} maxAngle_deg={angle:F4} maxCableGap_mm={cable*1000:F5} cableLengthRange_mm={(maxLength-minLength)*1000:F3}");
                p.SpawnObstacleAhead(true);
                for(int i=0;i<240 && lab.Obstacles==0;i++)yield return end;
                Log($"contacts={lab.Obstacles}");
                yield return new WaitForSeconds(1.5f);Trace("contact");
                p.RecoverFromTrip();yield return new WaitForSeconds(2);Trace("recovered");
                EditorApplication.isPlaying=false;
                yield break;
            }
            if(mode=="hud33"){
                File.WriteAllText(file,"Unity Game View "+Screen.width+"x"+Screen.height+"\n");
                Time.captureFramerate=20;
                using(var encoder=new MediaEncoder("Phase33/dashboard.mp4",new VideoTrackAttributes{
                    width=(uint)Screen.width,height=(uint)Screen.height,frameRate=new MediaRational(20),includeAlpha=false}))
                {
                    var capture=StartCoroutine(RecordGame(encoder));
                    yield return HudCheck();
                    StopCoroutine(capture);
                }
                Log("Complete");
                EditorApplication.isPlaying=false;
                yield break;
            }
            Target(1920,1080);
            for(int i=0;i<30;i++)yield return null;
            if(mode.Contains("video"))
            {
                var keyboard=UnityEngine.InputSystem.Keyboard.current;
                if(keyboard!=null){
                    UnityEngine.InputSystem.InputSystem.QueueStateEvent(keyboard,new UnityEngine.InputSystem.LowLevel.KeyboardState(UnityEngine.InputSystem.Key.H));
                    yield return null;
                    UnityEngine.InputSystem.InputSystem.QueueStateEvent(keyboard,new UnityEngine.InputSystem.LowLevel.KeyboardState());
                    yield return null;
                }
                Target(1280,720);
                Time.captureFramerate=30;
                var bars=new List<Renderer>();
                foreach(var renderer in FindObjectsByType<MeshRenderer>())
                    if(renderer.enabled&&(renderer.name.StartsWith("Handrail_")||renderer.transform.parent?.name=="Parallel_Bars"))
                    {bars.Add(renderer);renderer.enabled=false;}
                if(mode=="video-chair")
                {
                    lab.Stand();
                    // Let the study take ownership in Update before sampling the posed skin.
                    yield return null;
                    yield return Clip("transfer",264,true);
                }
                else if(mode=="video-ik")
                {
                    cameraOverride=true;
                    yaw=119;
                    lab.Walk();
                    yield return null;
                    yield return Clip("simulated",300,false);
                }
                else
                {
                    cameraOverride=true;
                    foreach(var angle in new[]{180,90,136})
                    {
                        yaw=angle;
                        p.SelectScenario(0);
                        if(mode=="walk-video"){lab.Stand();yield return null;lab.Walk();yield return null;}
                        yield return Clip(mode+"-"+angle,318,false);
                    }
                }
                foreach(var bar in bars)bar.enabled=true;
            }
            else
            {
                if(mode=="ik")
                {
                    lab.Walk();
                    yield return new WaitForSeconds(.10f);
                    yield return Measure(.5f);
                }
                else foreach(float speed in new[]{1f,.5f,1.5f})
                {
                    p.playbackSpeed=speed;p.SelectScenario(0);
                    yield return null;
                    yield return Measure(speed);
                }
                p.playbackSpeed=1;
                if(lab.enabled&&mode!="ik")yield return Scenarios();
            }
            Log("Complete");
            EditorApplication.isPlaying=false;
        }

        EditorWindow game;
        UnityEngine.InputSystem.Keyboard testKeys;
        System.Reflection.PropertyInfo gizmo;
        bool priorGizmo;
        void Trace(string label){
            var flags=System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic;
            object Read(string key)=>p.GetType().GetField(key,flags).GetValue(p);
            Log($"{label} {lab.study} hud={Read("_showHud")} visible={Read("_leftPanelScreenRect")} scenario={Read("_scenarioIndex")} frame={lab.Frame} playing={Read("_isPlaying")} speed={p.playbackSpeed} camera={p.cameraPreset} yaw={p.orbitYaw:F1} distance={p.orbitDistance:F3} walk={p.enableForwardWalking} z={transform.position.z:F3} obs={p.gaitLab.Obstacles.Count} high={p.clickPlacesSevereObstacle} response={p.fallResponse} trip={lab.Trip} phase={lab.Cycle:F3} knee={lab.LeftKnee.localEulerAngles.x:F2} severity={Read("_curSeverity")} wires={wires.Length}");
        }
        IEnumerator Check(string label,int x,int y,float delay=.15f){
            var flags=System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Public;
            var bounds=(Rect)game.GetType().GetProperty("targetInView",flags).GetValue(game);
            var pad=(Vector2)game.GetType().GetProperty("viewPadding",flags).GetValue(game);
            var point=pad+new Vector2(x*bounds.width/960,y*bounds.height/540);
            foreach(var t in new[]{EventType.MouseDown,EventType.MouseUp})
                game.SendEvent(new Event{type=t,button=0,clickCount=1,mousePosition=point});
            yield return new WaitForSeconds(delay);
            yield return new WaitForEndOfFrame();
            Trace(label);
        }
        void Full(string name,bool jpg=false){
            var t=ScreenCapture.CaptureScreenshotAsTexture();
            File.WriteAllBytes("Phase33/"+name+(jpg?".jpg":".png"),jpg?t.EncodeToJPG(90):t.EncodeToPNG());
            Destroy(t);
        }
        // Inject into a dynamic input update. In an unfocused Editor a queued
        // keyboard event may otherwise be consumed by an editor-only tick.
        IEnumerator InputFrame(System.Action inject)
        {
            bool done=false;
            void Apply(){
                if(done||UnityEngine.InputSystem.LowLevel.InputState.currentUpdateType!=UnityEngine.InputSystem.LowLevel.InputUpdateType.Dynamic)return;
                done=true;
                inject();
            }
            UnityEngine.InputSystem.InputSystem.onAfterUpdate+=Apply;
            try{
                for(int i=0;!done&&i<10;i++)yield return null;
                yield return new WaitForEndOfFrame();
            }finally{UnityEngine.InputSystem.InputSystem.onAfterUpdate-=Apply;}
        }
        IEnumerator RecordGame(MediaEncoder encoder){
            var end=new WaitForEndOfFrame();
            while(true){
                yield return end;
                var frame=ScreenCapture.CaptureScreenshotAsTexture();
                encoder.AddFrame(frame);
                Destroy(frame);
            }
        }
        IEnumerator HudCheck(){
            game=EditorWindow.GetWindow(typeof(EditorWindow).Assembly.GetType("UnityEditor.GameView"));
            game.Focus();
            gizmo=game.GetType().GetProperty("drawGizmos",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Public);
            priorGizmo=(bool)gizmo.GetValue(game);
            gizmo.SetValue(game,false);
            var end=new WaitForEndOfFrame();
            testKeys=UnityEngine.InputSystem.InputSystem.AddDevice<UnityEngine.InputSystem.Keyboard>("DashboardTest");
            yield return new WaitForSeconds(.5f);
            yield return end;
            Trace("initial");Full("initial");
            foreach(var label in new[]{"hiddenH","shownH"}){
                yield return InputFrame(()=>{testKeys.MakeCurrent();UnityEngine.InputSystem.LowLevel.InputState.Change(testKeys,new UnityEngine.InputSystem.LowLevel.KeyboardState(UnityEngine.InputSystem.Key.H));});
                yield return InputFrame(()=>UnityEngine.InputSystem.LowLevel.InputState.Change(testKeys,new UnityEngine.InputSystem.LowLevel.KeyboardState()));
                yield return new WaitForSeconds(.25f);
                yield return end;Trace(label);Full(label);
            }
            yield return Check("Pause",50,240);
            yield return new WaitForSeconds(.4f);yield return end;Trace("hold");
            yield return Check("play",50,240);
            yield return Check("quarter",105,240);
            yield return Check("half",145,240);
            yield return Check("normal",184,240);
            yield return Check("inPlace",112,410);
            yield return new WaitForSeconds(.4f);yield return end;Trace("inPlaceHold");
            yield return Check("forward",112,410);
            yield return Check("pauseSlider",50,240);
            yield return Check("timeline",240,277);
            Full("timeline");
            yield return Check("resume",50,240);
            yield return Check("normalReplay",160,146);
            yield return Check("thermal",160,168,3.9f);Full("thermal");
            yield return Check("current",160,191,3.9f);Full("currentFault");
            yield return Check("asymmetry",160,213,1.4f);Full("asymmetry");
            yield return Check("offline",102,99);
            yield return Check("normalAgain",160,146);
            for(int i=0;i<4;i++)yield return Check("camera",268,365);
            Trace("preOrbit");
            var mouse=UnityEngine.InputSystem.InputSystem.AddDevice<UnityEngine.InputSystem.Mouse>("HudPointer");
            try {
                yield return InputFrame(()=>{mouse.MakeCurrent();
                    UnityEngine.InputSystem.LowLevel.InputState.Change(mouse,new UnityEngine.InputSystem.LowLevel.MouseState{
                    position=new Vector2(960,540),delta=new Vector2(36,-10),buttons=2,scroll=new Vector2(0,-1)});});
                Trace("orbitZoom");
                yield return InputFrame(()=>{mouse.MakeCurrent();
                    UnityEngine.InputSystem.LowLevel.InputState.Change(mouse,new UnityEngine.InputSystem.LowLevel.MouseState{
                    position=cam.WorldToScreenPoint(new Vector3(0,0,transform.position.z+.25f)),buttons=1});});
                Trace("floorClick");
            } finally {UnityEngine.InputSystem.InputSystem.RemoveDevice(mouse);}
            yield return Check("clearFloor",280,387);
            yield return Check("resetCam",260,240);
            yield return Check("floor",112,387);
            yield return Check("floor",112,387);
            for(int i=0;i<3;i++)yield return Check("response",105,365);
            yield return Check("low",85,321);
            yield return Check("high",258,321);
            yield return Check("clear",280,387);
            yield return Check("push",188,343,1.3f);
            yield return Check("recover",284,343,2f);
            yield return Check("trip",78,343,1.3f);
            yield return Check("recover",284,343,2f);
            yield return Check("zero",279,410);
            yield return Check("hide",310,34);
            yield return Check("show",68,25);
            lab.Sit();yield return new WaitForSeconds(3);yield return end;Trace("seated");
            lab.Rise();yield return new WaitForSeconds(3);yield return end;Trace("risen");
            yield return Check("front1",268,365);
            yield return Check("front2",268,365,1.2f);
            yield return new WaitForSeconds(3);yield return end;Trace("continuous");Full("continuous");
        }
        IEnumerator Clip(string name,int count,bool transfer)
        {
            Directory.CreateDirectory(Dir+name);
            yield return null;
            for(int f=0;f<count;f++)
            {
                if(transfer&&f==18)lab.Sit();
                if(transfer&&f==144)lab.Rise();
                if(transfer&&f%12==0)ChairClearance(f);
                Snap(name+"/"+f.ToString("D4"));
                yield return null;
            }
            Log(name+" frames "+count);
        }

        sealed class Contact
        {
            public int phases,samples;
            public float penetration,drift,step,clearance,sumSq;
            bool down;
            Vector3 first,last;
            public void Add(Vector3 center,float gap)
            {
                penetration=Max(penetration,-gap);
                clearance=Max(clearance,gap);
                center.y=0;
                if(gap>.006f){down=false;return;}
                if(!down){phases++;first=last=center;}
                samples++;sumSq+=(first-center).sqrMagnitude;
                drift=Max(drift,Vector3.Distance(first,center));
                step=Max(step,Vector3.Distance(last,center));
                last=center;down=true;
            }
            public override string ToString()=>$"intervals={phases} samples={samples} penetration={penetration*1000:F3}mm maxDrift={drift*1000:F2}mm RMS={Sqrt(sumSq/Max(1,samples))*1000:F2}mm maxStep={step*1000:F2}mm clearance={clearance*1000:F1}mm";
        }
        static float Angle(Transform t)=>Mathf.DeltaAngle(0,t.localEulerAngles.x);
        IEnumerator Measure(float speed)
        {
            var f=new[]{new Contact(),new Contact()};
            var b=new[]{new Contact(),new Contact()};
            float error=0,axis=0,hand=0,wire=0,reach=0,maxHip=0;
            float cycleStart=-1,cycleEnd=-1;
            int startFrame=0,endFrame=0,priorFrame=-1;
            var times=new List<float>(2400);
            var hipPosition=lab.LeftHip.position;
            float start=Time.realtimeSinceStartup,last=start;
            float z0=hipPosition.z,zLast=z0,reverse=0,hover=0,landTime=-1;
            int lands=0,wraps=0;
            float lengths=0,seconds=0;
            var airborne=new bool[2];
            var end=new WaitForEndOfFrame();
            while(Time.realtimeSinceStartup-start<(mode=="ik"?16f:speed==1?11.2f:3.88f/speed))
            {
                yield return end;
                float now=Time.realtimeSinceStartup;
                if(now>last)times.Add((now-last)*1000);
                last=now;
                int sample=lab.Frame;
                if(sample!=priorFrame && priorFrame>=0 && sample>priorFrame)
                {
                    for(int k=priorFrame+1;k<=sample;k++)
                    {
                        if(frames[k-1].hip_l<5 && frames[k].hip_l>=5)
                        {
                            if(cycleStart<0){cycleStart=now;startFrame=k;}
                            else if(cycleEnd<0&&k>startFrame+40){cycleEnd=now;endFrame=k;}
                        }
                    }
                }
                if(sample<priorFrame){
                    wraps++;
                    Log($"wrap {priorFrame}->{sample} hipL {frames[priorFrame].hip_l}->{frames[sample].hip_l} hipR {frames[priorFrame].hip_r}->{frames[sample].hip_r}");
                }
                priorFrame=sample;
                float z=(lab.LeftHip.position.z+lab.RightHip.position.z)*.5f;
                reverse=Max(reverse,zLast-z); zLast=z;
                float lowest=float.PositiveInfinity;
                if(mode!="ik")
                {
                    var a=frames[sample];
                    error=Max(error,Max(Abs(Angle(lab.LeftHip)+a.hip_l),Abs(Angle(lab.RightHip)+a.hip_r)));
                    error=Max(error,Max(Abs(Angle(lab.LeftKnee)-a.knee_l),Abs(Angle(lab.RightKnee)-a.knee_r)));
                }
                maxHip=Max(maxHip,Vector3.Distance(hipPosition,lab.LeftHip.position));hipPosition=lab.LeftHip.position;
                for(int i=0;i<2;i++)
                {
                    var foot=feet[i];var c=foot.position-foot.forward*.01f;
                    float gap=c.y-.002f-.145f*Abs(foot.up.y)-.065f*Abs(foot.right.y);
                    f[i].Add(c,gap);
                    lowest=Min(lowest,gap);
                    if(gap>.012f)airborne[i]=true;
                    if(gap<=.002f&&airborne[i]){
                        airborne[i]=false;
                        float dz=c.z-feet[1-i].position.z;
                        Log($"landing {i} time {now-start:F3} step_m {dz:F3}");
                        if(landTime>=0){seconds+=now-landTime;lengths+=dz;lands++;}
                        landTime=now;
                    }
                    var ball=balls[i];var tip=ball.transform.TransformPoint(ball.center);
                    b[i].Add(tip,tip.y-.002f-ball.radius*ball.transform.lossyScale.x);
                    reach=Max(reach,lab.reachResidual[i]);
                }
                hover=Max(hover,lowest);
                foreach(var link in human.Links)
                {
                    if(link.bone.name.EndsWith("Hand"))hand=Max(hand,Vector3.Distance(link.Target,link.bone.position));
                    if(link.bone.name.EndsWith("Leg")||link.bone.name.EndsWith("Foot"))
                        axis=Max(axis,Vector3.Cross(link.bone.position-link.driver.position,link.driver.right).magnitude);
                }
                foreach(var w in wires)wire=Max(wire,w.Error);
            }
            float duration=Time.realtimeSinceStartup-start;
            Log($"travel_m {zLast-z0:F3} maxReverse_mm {1000*reverse:F3} maxLowestGap_mm {1000*hover:F3} meanStep_m {lengths/Max(1,lands):F3} meanPeriod_s {seconds/Max(1,lands):F3} wraps {wraps}");
            times.Sort();
            string label=mode=="ik"?"generated":speed.ToString();
            Log($"1920x1080 speed {label} frames {times.Count} fps {times.Count/duration:F2} p50_ms {times[times.Count/2]:F2} p95_ms {times[(int)(times.Count*.95f)]:F2} worst_ms {times[times.Count-1]:F2}");
            if(mode!="ik")Log($"cycle frames {startFrame}..{endFrame} time {cycleEnd-cycleStart:F4} angleDeg {error:F6}");
            Log($"axis_mm {axis*1000:F5} wrist_mm {hand*1000:F5} cable_mm {wire*1000:F5} armReach_mm {reach*1000:F2} maxHipStep_mm {maxHip*1000:F1}");
            for(int i=0;i<2;i++)Log($"foot {i} {f[i]}\ntip {i} {b[i]}");
        }
        IEnumerator Scenarios()
        {
            var motor=lab.LeftHip.Find("Hip_Motor_Head_L").GetComponent<MeshRenderer>();
            for(int n=1;n<4;n++)
            {
                p.SelectScenario(n);
                float until=Time.time+6;
                yield return null;
                while(Time.time<until&&motor.sharedMaterial.GetColor("_BaseColor").r<.5f)yield return null;
                yield return null;
                Log($"fault {n} {motor.sharedMaterial.GetColor("_BaseColor")}");
                Snap("fault"+n);
            }
            lab.Stand();
            yield return new WaitForSeconds(.3f);Snap("stand");
            lab.Sit();
            yield return new WaitForSeconds(1.35f);Snap("lowering");
            yield return new WaitForSeconds(1.55f);Snap("seated");
            Log($"seated {lab.Sitting} hip {lab.LeftHip.position} soles {lab.soles[0]} {lab.soles[1]}");
            lab.Rise();yield return new WaitForSeconds(3);Snap("rise");
            Log($"standing {lab.Sitting} hip {lab.LeftHip.position}");
            lab.Resume();yield return null;
            for(int n=0;n<4;n++)
            {
                p.gaitLab.ClearObstacles();p.SelectScenario(0);
                yield return new WaitForSeconds(.65f);
                if(n==0)p.BeginPerturbation(.20f,true,false,"Test");
                if(n==1)p.SpawnObstacleAhead(true);
                if(n==2)p.TriggerPushPerturbation();
                if(n==3)p.TriggerManualTrip();
                float stop=Time.time+(n==1?10:2);
                bool stumble=false,fall=false;
                float peak=0,maxGap=0,maxSpeed=0;
                var bodies=GetComponentsInChildren<Rigidbody>();
                while(Time.time<stop)
                {
                    stumble|=lab.Trip==ExoTelemetryPlayer.TripState.Stumbling;
                    if(rag.IsRagdoll&&!fall){fall=true;stop=Time.time+1.35f;}
                    peak=Max(peak,rag.PeakImpactSpeed);
                    foreach(var rb in bodies)maxSpeed=Max(maxSpeed,rb.linearVelocity.magnitude);
                    foreach(var wire in wires)maxGap=Max(maxGap,wire.Error);
                    yield return null;
                }
                Snap("event"+n);
                p.RecoverFromTrip();
                yield return new WaitForSeconds(1.7f);
                Log($"event {n} stumble {stumble} hits {lab.Obstacles} fall {fall} impact {peak:F2} peak_mps {maxSpeed:F2} wire_mm {maxGap*1000:F5} recovered {lab.Trip}");
            }
        }
    }
}
#endif

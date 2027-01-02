#if UNITY_EDITOR
using System.Collections;
using System.IO;
using UnityEngine;
using UnityEditor;
using UnityEditor.Media;
namespace Cosmos.Biomechanics
{
    public sealed partial class MotionCheck
    {
        bool reviewing;
        int view;
        Transform[] elbows;
        void View34()
        {
            var center=(lab.LeftHip.position+lab.RightHip.position)*.5f;
            var focus=new Vector3(center.x*.6f,.91f,center.z);
            float angle=view==0?180:view==1?90:view==2?0:view==3?112:view==4?-112:view==7?162:101;
            float distance=3.45f;
            if(view==3||view==4){focus=elbows[view-3].position;distance=1.13f;}
            if(view>=5)distance=4.15f;
            cam.fieldOfView=37;
            cam.nearClipPlane=.025f;
            cam.transform.rotation=Quaternion.Euler(view>=5?13:6,angle,0);
            cam.transform.position=focus-cam.transform.forward*distance;
        }
        IEnumerator Review34()
        {
            var end=new WaitForEndOfFrame();
            game=EditorWindow.GetWindow(typeof(EditorWindow).Assembly.GetType("UnityEditor.GameView"));
            game.Focus();
            Time.captureFramerate=20;
            yield return end;
            var bones=human.Skin.bones;
            Transform Find(string n)=>System.Array.Find(bones,b=>b.name==n);
            elbows=new[]{Find("LeftForeArm"),Find("RightForeArm")};
            if(mode=="hud34"){
                using(var output=new MediaEncoder("Phase34/dashboard.mp4",new VideoTrackAttributes{
                    width=(uint)Screen.width,height=(uint)Screen.height,frameRate=new MediaRational(20)})){
                    var recording=StartCoroutine(RecordGame(output));
                    for(int i=0;i<2;i++){
                        yield return Check("pause",50,240,.45f);
                        yield return Check("resume",50,240,.45f);
                        yield return Check("slow",145,240,.6f);
                        yield return Check("normal",184,240,.5f);
                        yield return Check("camera",268,365,.6f);
                        yield return Check("scenario",160,i==0?168:191,4);
                        yield return Check("reset",279,410,.6f);
                    }
                    yield return Check("normal",160,146,2);
                    StopCoroutine(recording);
                }
                yield break;
            }
            Target(1280,720);
            Destroy(rgb);
            rgb=new Texture2D(1280,720,TextureFormat.RGBA32,false);
            reviewing=true;
            var bars=GameObject.Find("Parallel_Bars");
            // Renderer-only cutaway on the camera side. Contacts remain active.
            if(bars)foreach(var r in bars.GetComponentsInChildren<Renderer>())
                if(r.transform.position.x<0)r.enabled=false;
            var small=new RenderTexture(416,234,0);
            var thumb=new Texture2D(416,234,TextureFormat.RGB24,false);
            bool slow=mode=="slow34";
            if(slow && bars)bars.SetActive(false); // Open-floor trials only
            int first=mode=="falls34"||slow?5:0;
            int last=mode=="arms34"?4:7;
            for(view=first;view<=last;view++)
            {
                string label=new[]{"front","side","rear","left","right","forward","backward","lateral"}[view];
                if(slow)label+="-slow";
                p.ResetWalkPosition();
                p.playbackSpeed=view==3||view==4?.5f:1;
                var track=new VideoTrackAttributes{width=1280,height=720,frameRate=new MediaRational(slow?10:20)};
                int frames=view>=5?290:view==1?206:view==0?112:90;
                bool impulse=false;
                using(var encoder=new MediaEncoder("Phase34/"+label+".mp4",track))
                for(int i=0;i<frames;i++)
                {
                    if(view==0&&i==35)p.playbackSpeed=.25f;
                    if(view==0&&i==70)p.playbackSpeed=1;
                    if(view==1&&i==22)lab.Sit();
                    if(view==1&&i==94)lab.Rise();
                    if(view>=5&&i==22)p.TriggerManualTrip();
                    if(view>=5&&i==94)p.RecoverFromTrip();
                    yield return null;yield return end;
                    if(view>=5&&rag.IsRagdoll&&!impulse){
                        impulse=true;
                        if(view!=5){
                            // Directional perturbations are test stimuli only.
                            var dir=view==6?Vector3.back:Vector3.left;
                            foreach(var body in GetComponentsInChildren<Rigidbody>())
                                if(!body.isKinematic)body.linearVelocity=dir*(slow&&view==7?2.1f:1.65f)+Vector3.down*.3f;
                            GetComponent<Rigidbody>().angularVelocity=Vector3.Cross(Vector3.up,dir)*(slow&&view==7?5f:3.8f);
                        }
                    }
                    var prior=RenderTexture.active;
                    RenderTexture.active=rt;
                    rgb.ReadPixels(new Rect(0,0,1280,720),0,0);
                    rgb.Apply(false);
                    if(!encoder.AddFrame(rgb))throw new IOException("Could not encode "+label);
                    if(i%20==10||i==frames-1){
                        Graphics.Blit(rt,small);
                        RenderTexture.active=small;
                        thumb.ReadPixels(new Rect(0,0,416,234),0,0);
                        File.WriteAllBytes("Phase34/"+label+i+".jpg",thumb.EncodeToJPG(92));
                        Log($"{label} {i} {lab.study} {lab.Trip} pelvis={lab.LeftHip.position} up={transform.forward} elbow={elbows[0].position} knee={lab.LeftKnee.localEulerAngles.x:F1}");
                    }
                    RenderTexture.active=prior;
                }
            }
            small.Release();Destroy(small);Destroy(thumb);
            Log("Complete");
        }
    }
}
#endif

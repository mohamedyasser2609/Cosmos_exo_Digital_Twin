using System;
using System.Reflection;
using UnityEngine;
using CosmosBionics.DigitalTwin;

namespace Cosmos.Biomechanics
{
    // Reserve the legacy player's in-place path only for the duration of its Update.
    // LateUpdate finishes before ragdoll velocity sampling, cables and the human skin.
    [DefaultExecutionOrder(-150),DisallowMultipleComponent]
    public sealed class GaitLab : MonoBehaviour
    {
        // Keep the enhanced scene's serialized value 5. Legacy value 0 also
        // enters walking through the default branch below.
        public enum Study { Standing=1, SitDown, Seated, Rise, [InspectorName("Realistic Simulated Walking")] SimulatedWalk }
        public Study study=Study.SimulatedWalk;
        public bool showSupport=true;
        [Range(0,.05f)] public float sway=.018f;
        [Range(0,6)] public float yaw=3;
        [Range(0,4)] public float roll=1.3f;
        [Range(0,12)] public float forwardLean=5;
        [Range(.018f,.11f)] public float poleLift=.065f;
        [Range(1.5f,5f)] public float transferSeconds=2.7f;
        [Range(86,92)] public float seatedFlexion=90;
        [Range(.52f,.92f)] public float stepSeconds=.64f;
        [Range(.13f,.21f)] public float stepLength=.18f;
        [Range(.04f,.11f)] public float clearance=.075f;
        float simStep,simSpeed;
        bool walking;
        public Transform chair;
        public Vector3 EstimatedCenter {get;private set;}
        public float Sitting {get;private set;}
        public float Cycle {get;private set;}
        public readonly float[] groundGap=new float[2];
        public readonly Vector3[] soles=new Vector3[2],tips=new Vector3[2];
        public readonly bool[] planted=new bool[2],support=new bool[2];
        public float[] reachResidual=new float[2];
        public int Obstacles {get;private set;}
        public ExoTelemetryPlayer.TripState Trip => (ExoTelemetryPlayer.TripState)trip.GetValue(player);
        const BindingFlags Private=BindingFlags.Instance|BindingFlags.NonPublic;
        static readonly FieldInfo trip=typeof(ExoTelemetryPlayer).GetField("_tripState",Private);
        static readonly FieldInfo playing=typeof(ExoTelemetryPlayer).GetField("_isPlaying",Private);
        static readonly FieldInfo index=typeof(ExoTelemetryPlayer).GetField("_frameIndex",Private);
        public int Frame=>(int)index.GetValue(player?player:GetComponent<ExoTelemetryPlayer>());
        ExoTelemetryPlayer player;
        ExoRagdollController rag;
        HumanGaitSecondaryMotion secondary;
        readonly Transform[] hip=new Transform[2],knee=new Transform[2],ankle=new Transform[2],plate=new Transform[2];
        readonly Pole[] pole=new Pole[2];
        readonly Vector3[] normal=new Vector3[2];
        readonly RaycastHit[] hits=new RaycastHit[32];
        readonly float[] floor=new float[2];
        readonly Quaternion basis=Quaternion.Euler(-90,0,0);
        Rigidbody[] bodies;
        SupportDisplay display;
        float seatClock,previousZ;
        bool advance,reserved;
        public Transform LeftHip => hip[0];
        public Transform RightHip => hip[1];
        public Transform LeftKnee => knee[0];
        public Transform RightKnee => knee[1];
        static readonly FieldInfo hud=typeof(ExoTelemetryPlayer).GetField("_showHud",Private);
        float simDistance,previousProgress;
        readonly Vector3[] lastSimSole=new Vector3[2];

        // A scene annotation only. The original IMGUI panels still own all controls.
        void OnGUI()
        {
            if(!player||player.IsLiveMqttMode||!(bool)hud.GetValue(player))return;
            GUI.Box(new Rect(Screen.width*.5f-136,14,272,46),
                "SIMULATED POSE\nActuator angles: offline telemetry");
        }

        void Start()
        {
            player=GetComponent<ExoTelemetryPlayer>();
            secondary=GetComponent<HumanGaitSecondaryMotion>();
            rag=GetComponent<ExoRagdollController>();
            bodies=GetComponentsInChildren<Rigidbody>();
            hip[0]=player.hipL;hip[1]=player.hipR;knee[0]=player.kneeL;knee[1]=player.kneeR;
            plate[0]=player.footL;plate[1]=player.footR;
            for(int i=0;i<2;i++)
            {
                ankle[i]=plate[i].parent;
                pole[i]=new Pole(i==0?secondary.ArmPivotL:secondary.ArmPivotR,i==0?"_L":"_R");
            }
            display=gameObject.AddComponent<SupportDisplay>();
            // Awake has already bound the ragdoll and fault materials. Disconnect
            // optional pose outputs before the first scenario (including GUI scrubs).
            player.hipL=player.hipR=player.kneeL=player.kneeR=null;
            secondary.enableSecondaryMotion=false;
            if(chair)chair.gameObject.SetActive(false);
        }

        [ContextMenu("Demo • neutral stand")]
        public void Stand(){study=Study.Standing;}
        [ContextMenu("Demo • generated IK walk (no telemetry)")]
        public void Walk(){study=Study.SimulatedWalk;}
        [ContextMenu("Demo • sit down")]
        public void Sit(){study=Study.SitDown;}
        [ContextMenu("Demo • rise")]
        public void Rise(){study=Study.Rise;}
        public void Resume()=>Walk();

        void Update()
        {
            if(!player || rag.IsRagdoll || rag.IsRestoring)return;
            // The player still tracks camera, faults and balance. Reserve odometry
            // for the IK feet while its Update runs.
            advance=player.enableForwardWalking;
            player.enableForwardWalking=false;
            reserved=true;
        }
        void Release()
        {
            if(!reserved)return;
            player.enableForwardWalking|=advance;
            reserved=false;
        }
        void OnDisable()
        {
            if(player)Release();
            if(display)display.Hide();
        }

        void LateUpdate()
        {
            if(!player)return;
            Release();
            if(rag.IsRagdoll||rag.IsRestoring)
            {
                walking=false;
                study=Study.SimulatedWalk;
                if(chair)chair.gameObject.SetActive(false);
                display.Hide();
                if(rag.IsRestoring)foreach(var p in pole)p.BlendHome(Time.deltaTime);
                return;
            }
            if(Trip!=ExoTelemetryPlayer.TripState.None)Walk();
            switch(study)
            {
                case Study.Standing:
                case Study.SitDown:
                case Study.Seated:
                case Study.Rise:
                    if(chair)chair.gameObject.SetActive(true);
                    walking=false;
                    ChairPose();
                    break;
                default:
                    Walk();
                    if(chair)chair.gameObject.SetActive(false);
                    SimulatedWalk();
                    break;
            }
            previousZ=transform.position.z;
        }

        float Ground(Vector3 origin,out Vector3 up)
        {
            int n=Physics.RaycastNonAlloc(origin+Vector3.up*.65f,Vector3.down,hits,2,~0,QueryTriggerInteraction.Ignore);
            float y=-10;up=Vector3.up;
            for(int j=0;j<n;j++)
            {
                var hit=hits[j];
                if(hit.collider.name!="Gait_Walkway_Mat"&&hit.collider.name!="Clinic_Floor")continue;
                if(hit.point.y>y){y=hit.point.y;up=hit.normal;}
            }
            return y< -1?0:y;
        }
        float FloorCorrection(int i)
        {
            var t=plate[i];
            var center=t.position-t.forward*.010f;
            var up=normal[i];
            float low=Vector3.Dot(center-new Vector3(ankle[i].position.x,floor[i],ankle[i].position.z),up)
                -.145f*Mathf.Abs(Vector3.Dot(t.up,up))-.065f*Mathf.Abs(Vector3.Dot(t.right,up));
            return (.0006f-low)/Mathf.Max(.5f,up.y);
        }

        // Sagittal two-link IK, with each plate anchored independently in world space.
        void SimulatedWalk()
        {
            bool first=!walking || Mathf.Abs(transform.position.z-previousZ)>.001f;
            if(first)
            {
                simDistance=walking || Sitting==0 ? transform.position.z : 0;
                previousProgress=simStep=simSpeed=Sitting=seatClock=0;
                walking=true;
            }
            float dt=player.IsLiveMqttMode || (bool)playing.GetValue(player) ? Time.deltaTime*player.playbackSpeed : 0;
            simSpeed=Mathf.MoveTowards(simSpeed,Trip==ExoTelemetryPlayer.TripState.None?1:.45f,dt*2);
            simStep+=dt*simSpeed/stepSeconds;
            // Rebase by whole strides without repeating the entry half-step.
            if(simStep>=4){simStep-=2;previousProgress-=2;}
            int step=Mathf.FloorToInt(simStep);
            float t=simStep-step;
            Cycle=.5f*simStep;
            float progress=step==0?.5f*t*t:simStep-.5f;
            if(player.enableForwardWalking)simDistance+=stepLength*(progress-previousProgress);
            previousProgress=progress;
            if(player.gaitLab && simDistance>player.gaitLab.walkwayStartZ+player.gaitLab.walkwayLength-2)
            {
                simDistance=0;
                first=true;
                player.gaitLab.ResetObstacleTriggers();
            }
            float travel=simDistance;
            float offset=travel-stepLength*progress;
            // Positive roll moves a free leg right. Counter it at the hip to keep
            // the planted ankle over its track. Even steps lift the left leg.
            float shift=-Mathf.Sin(simStep*Mathf.PI);
            float wave=Mathf.Sin(t*Mathf.PI);
            float weight=wave*wave;
            shift*=wave;
            float lean=Mathf.Min(roll,sway*71.2f)*shift;
            float h=.902f+.010f*weight;
            var pelvic=(Trip==ExoTelemetryPlayer.TripState.None?Quaternion.identity:transform.rotation*Quaternion.Inverse(basis))*Quaternion.AngleAxis(lean,Vector3.forward);
            var mid=new Vector3(-.805f*Mathf.Sin(lean*Mathf.Deg2Rad),h,travel);
            transform.SetPositionAndRotation(mid-pelvic*(Vector3.up*.92f),pelvic*basis);
            secondary.UpperBody.localRotation=Quaternion.Euler(forwardLean+1.6f*weight,
                -.55f*lean,yaw*.82f*Mathf.Cos(simStep*Mathf.PI)*simSpeed);
            for(int i=0;i<2;i++)
            {
                bool swing=i==step%2;
                float u=Mathf.InverseLerp(.14f,.91f,t);
                float eased=u*u*u*(10+u*(-15+6*u));
                float z=offset+stepLength*(swing?Mathf.Lerp(Mathf.Max(0,step-1),step+1,eased):step);
                float lift=swing?clearance*weight:0;
                var target=new Vector3(i==0?-.195f:.195f,0,z);
                floor[i]=Ground(target,out normal[i]);
                target.y=floor[i]+.1006f+lift;
                var reach=Quaternion.Inverse(pelvic)*(target-hip[i].position);
                float angle=Mathf.Acos(Mathf.Clamp((reach.y*reach.y+reach.z*reach.z-.42f*.42f-.4f*.4f)/(.84f*.4f),-1,1));
                float flex=Mathf.Atan2(reach.z,-reach.y)+Mathf.Atan2(.4f*Mathf.Sin(angle),.42f+.4f*Mathf.Cos(angle));
                hip[i].localRotation=Quaternion.AngleAxis(-flex*Mathf.Rad2Deg,Vector3.right);
                knee[i].localRotation=Quaternion.AngleAxis(angle*Mathf.Rad2Deg,Vector3.right);
                ankle[i].rotation=Quaternion.FromToRotation(Vector3.up,normal[i])*basis;
                soles[i]=plate[i].position-plate[i].forward*.01f;
                groundGap[i]=-FloorCorrection(i);planted[i]=groundGap[i]<.006f;
            }
            for(int i=0;i<2;i++)
            {
                if(!first && player.enableForwardWalking && player.gaitLab &&
                   Trip==ExoTelemetryPlayer.TripState.None &&
                   player.gaitLab.CheckSwingFootCollision(lastSimSole[i],soles[i],out var obstacle))
                {
                    Obstacles++;
                    player.BeginPerturbation(obstacle.IsSevere?1:.35f,i==0,true,"Walkway Obstacle");
                }
                lastSimSole[i]=soles[i];
            }
            // Four-point approximation. Advance the opposite pole ahead of
            // each foot, then support through the landing and load transfer.
            for(int i=0;i<2;i++)
            {
                bool move=i!=step%2;
                float lead=.188f;
                float a=Mathf.Max(0,step-(move?1:0));
                float u=Mathf.InverseLerp(0,.63f,t);
                float slide=Mathf.InverseLerp(.13f,.87f,u);
                float blend=slide*slide*slide*(10+slide*(-15+6*slide));
                float z=move?Mathf.Lerp(a,step+1,blend):a;
                float lift=move ? poleLift*Mathf.Pow(Mathf.Sin(Mathf.PI*u),2):0;
                var target=new Vector3(i==0?-.33f:.33f,0,offset+lead+stepLength*z);
                target.y=Ground(target,out _)+lift;
                tips[i]=target;
                support[i]=lift<.002f;
                reachResidual[i]=pole[i].Solve(target+Vector3.up*.019f);
            }
            Balance();

        }
        void ChairPose()
        {
            float delta=Time.deltaTime/transferSeconds;
            seatClock=Mathf.MoveTowards(seatClock,study==Study.SitDown||study==Study.Seated?1:0,delta);
            if(seatClock==1)study=Study.Seated;
            if(seatClock==0&&study==Study.Rise)Walk();
            Sitting=Mathf.SmoothStep(0,1,seatClock);
            transform.SetPositionAndRotation(Vector3.zero,basis);
            float flex=seatedFlexion*Sitting;
            float shin=9*Mathf.Sin(Sitting*Mathf.PI);
            for(int i=0;i<2;i++)
            {
                hip[i].localRotation=Quaternion.AngleAxis(-flex,Vector3.right);
                knee[i].localRotation=Quaternion.AngleAxis(flex-shin,Vector3.right);
                ankle[i].rotation=basis;
                planted[i]=true;
            }
            transform.position=new Vector3(0,.1026f-ankle[0].position.y,-ankle[0].position.z);
            secondary.UpperBody.localRotation=Quaternion.AngleAxis(4+18*Mathf.Sin(Sitting*Mathf.PI),Vector3.right);
            for(int i=0;i<2;i++)soles[i]=plate[i].position-plate[i].forward*.01f;
            ChairArms();Balance();

        }
        void ChairArms()
        {
            for(int i=0;i<2;i++)
            {
                support[i]=true;
                var point=new Vector3(i==0?-.33f:.33f,0,.51f);
                point.y+=Ground(point,out _)+.019f;
                reachResidual[i]=pole[i].Solve(point);
                tips[i]=point-Vector3.up*.019f;
            }
        }
        void Balance()
        {
            Vector3 sum=Vector3.zero;float mass=0;
            foreach(var body in bodies){sum+=body.mass*body.worldCenterOfMass;mass+=body.mass;}
            EstimatedCenter=sum/Mathf.Max(1,mass);
            if(showSupport)display.Draw(this);else display.Hide();
        }

        sealed class Pole
        {
            readonly Transform shoulder,ctrl;
            readonly Vector3 rest,tip,elbow;
            readonly Quaternion home;
            public Pole(Transform pivot,string suffix)
            {
                shoulder=pivot;
                ctrl=pivot.Find("Crutch_Ctrl"+suffix);
                rest=ctrl.localPosition;home=ctrl.localRotation;
                tip=new Vector3(0,.019f,-.00367f);
                elbow=new Vector3(suffix=="_L"?.036f:-.036f,1.183f,-.412f);
            }
            public void Reset(){ctrl.SetLocalPositionAndRotation(rest,home);}
            public void BlendHome(float dt)
            {
                ctrl.localPosition=Vector3.Lerp(ctrl.localPosition,rest,dt*8);
                ctrl.localRotation=Quaternion.Slerp(ctrl.localRotation,home,dt*8);
            }
            public float Solve(Vector3 goal)
            {
                // Closed chain in the sagittal plane. The rigid pole fixes the cuff and
                // wrist. Intersect the elbow arc around its tip with the upper arm arc.
                var v=elbow-tip;
                var d=shoulder.position-goal;
                float r=new Vector2(v.y,v.z).magnitude;
                float a=new Vector2(d.y,d.z).magnitude;
                float l2=.268f*.268f-(d.x-v.x)*(d.x-v.x);
                float cos=(r*r+a*a-l2)/Mathf.Max(.0001f,2*r*a);
                float theta=Mathf.Atan2(d.z,d.y)-Mathf.Acos(Mathf.Clamp(cos,-1,1))-Mathf.Atan2(v.z,v.y);
                var q=Quaternion.AngleAxis(theta*Mathf.Rad2Deg,Vector3.right);
                Vector3 e=goal+q*v;
                var upper=new Vector3(-elbow.x*2.35f,-.277f,-.072f);
                shoulder.rotation=Quaternion.FromToRotation(upper,e-shoulder.position)*Quaternion.Euler(-90,0,0);
                ctrl.SetPositionAndRotation(goal-q*tip,q*Quaternion.Euler(-90,0,0));
                return Mathf.Abs((e-shoulder.position).magnitude-.268f);
            }
        }
    }
}

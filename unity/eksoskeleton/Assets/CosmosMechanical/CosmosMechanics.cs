using System.Collections.Generic;
using UnityEngine;
using CosmosBionics.DigitalTwin;

namespace Cosmos.Mechanical
{
    // Fit to the original FBX in its rest frame after the player's Awake, before replay.
    [DisallowMultipleComponent,RequireComponent(typeof(ExoTelemetryPlayer)),DefaultExecutionOrder(100)]
    public sealed class CosmosMechanics : MonoBehaviour
    {
        readonly Dictionary<string,Transform> parts=new();
        readonly List<Object> resources=new();
        Matrix4x4 drawing;
        Material steel,alloy,paint,pad,polymer,rubber,cable;
        HardwareMesh batch;
        Transform owner;
        static readonly Vector3 X=Vector3.right,Y=Vector3.up,Z=Vector3.forward;

        Material Finish(string name,string hex,float metal,float gloss)
        {
            ColorUtility.TryParseHtmlString("#"+hex,out Color color);
            var m=new Material(Shader.Find("Universal Render Pipeline/Lit")){name=name};
            m.SetColor("_BaseColor",color);
            m.SetFloat("_Metallic",metal);
            m.SetFloat("_Smoothness",gloss);
            resources.Add(m);
            return m;
        }

        void Awake()
        {
            if(!enabled)return;
            foreach(var t in GetComponentsInChildren<Transform>(true))parts.TryAdd(t.name,t);
            drawing=Matrix4x4.TRS(transform.position,transform.rotation*Quaternion.Euler(90,0,0),Vector3.one*.001f);
            steel=Finish("Satin stainless","CCD6DC",.76f,.68f);
            alloy=Finish("Linear grain aluminium","9EAFBA",.62f,.49f);
            var grain=new Texture2D(4,128,TextureFormat.RGBA32,true);
            for(int y=0;y<128;y++)
            for(int x=0;x<4;x++)
            {
                float tone=.91f+.09f*Mathf.Sin(y*17.41f);
                grain.SetPixel(x,y,new Color(tone,tone,tone));
            }
            grain.Apply(true,true);
            resources.Add(grain);
            alloy.SetTexture("_BaseMap",grain);
            paint=Finish("Ceramic graphite","34495D",.46f,.55f);
            pad=Finish("Woven support","465566",.02f,.19f);
            polymer=Finish("Glass filled nylon","263442",.04f,.34f);
            rubber=Finish("Grip elastomer","1C2329",0,.22f);
            cable=Finish("TPU jacket","192633",.03f,.42f);
            foreach(var pair in parts)
            {
                var r=pair.Value.GetComponent<MeshRenderer>();
                if(!r)continue;
                string n=pair.Key;
                if(n.StartsWith("Cable_"))r.enabled=false;
                else if(n.Contains("_Motor_"))
                {
                    // Retain the exact instances registered by ExoTelemetryPlayer.
                    r.sharedMaterial.SetFloat("_Metallic",.42f);
                    r.sharedMaterial.SetFloat("_Smoothness",.58f);
                }
                else if(n.StartsWith("Crutch_Shaft")||n.StartsWith("Shank_Rod")||n.StartsWith("Thigh_Strut")||n.StartsWith("Footplate"))r.sharedMaterial=alloy;
                else if(n.Contains("Bracket")||n.Contains("Clip"))r.sharedMaterial=steel;
                else if(n.StartsWith("Crutch_Tip")||n.StartsWith("Crutch_Grip"))r.sharedMaterial=rubber;
                else if(n.Contains("Strap")||n.StartsWith("Knee_Brace")||n=="Pelvic_Belt"||n.StartsWith("Crutch_Cuff"))r.sharedMaterial=pad;
                else if(n.StartsWith("Ankle_")||n.StartsWith("Heel_Cup"))r.sharedMaterial=polymer;
            }
            Pack();
            Side(-1,"_L");Side(1,"_R");
            Flush();
        }

        void Flush(){if(batch!=null)resources.Add(batch.Attach(owner));}
        void OnDestroy(){foreach(var item in resources)if(item)Destroy(item);}
        void Group(string key)
        {
            Flush();
            owner=parts[key];
            batch=new HardwareMesh(owner.worldToLocalMatrix*drawing);
        }
        void Bolt(Vector3 p,Vector3 axis)
        {
            batch.Turn(paint,p,axis,5,1.6f,0,8,0);
            batch.Turn(steel,p+axis*1.4f,axis,3.7f,2,1.7f,6,.4f);
        }
        void Pack()
        {
            Group("Battery_Pack");
            for(int i=-1;i<=1;i+=2)
            {
                batch.Plate(paint,new(i*124,1260,-218),new(18,360,18),8);
                foreach(int y in new[]{1100,1420})Bolt(new(i*124,y,-227),-Z);
            }
            batch.Plate(polymer,new(0,1395,-225),new(161,62,6),10);
            for(int j=0;j<5;j++)batch.Plate(alloy,new(0,1375+j*10,-229),new(132,3,3),1);
            Group("Belt_Buckle");
            foreach(int s in new[]{-1,1})
            {
                batch.Plate(paint,new(s*48,1000,125),new(36,51,13),6);
                Bolt(new(s*48,1000,132),Z);
            }
        }

        void Motor(int s,int x,int y,int width,int radius,int length)
        {
            Vector3 axis=s*X;
            Vector3 hub=new(s*(x+width),y,0);
            batch.Turn(paint,hub+axis*2,axis,radius-3,8,0,36,2);
            batch.Turn(alloy,hub+axis*6,axis,radius-5,4,radius-10,36);
            batch.Turn(steel,hub+axis*8,axis,22,7,14,28);
            batch.Turn(polymer,hub+axis*9,axis,14,8,0,20);
            batch.Turn(steel,hub+axis*14,axis,9,4,0,6);
            for(int i=0;i<6;i++)
            {
                float a=i*Mathf.PI/3;
                Bolt(hub+axis*6+(Y*Mathf.Cos(a)+Z*Mathf.Sin(a))*(radius-17),axis);
            }
            // Retain illuminated margins and a diagnostic strip on the original motor.
            int w=y==920?34:33;
            Vector3 shell=new(s*(x+w),y-length*.5f-20,0);
            foreach(int edge in new[]{-1,1})
            {
                var rail=shell+Z*(edge*19);
                batch.Plate(paint,rail,new(9,length-65,24),4);
                foreach(int k in new[]{-1,1})Bolt(rail+axis*5+Y*(k*(length*.5f-46)),axis);
            }
            batch.Plate(alloy,new(s*x,y-length+27,y==920?52:42),new(38,16,5),4);
        }

        void Strap(int s,int x,int y,int z,int height)
        {
            batch.Plate(polymer,new(s*x,y,z),new(50,height,10),5);
            batch.Plate(alloy,new(s*x,y,z+6),new(40,height-6,5),4);
            batch.Plate(pad,new(s*x,y,z+9),new(28,height-12,4),3);
            batch.Plate(steel,new(s*(x+7),y,z+12),new(5,height-9,3),2);
            foreach(int i in new[]{-1,1})
                batch.Turn(pad,new(s*x,y+i*(height*.5f+4),0),Y,z-1,7,z-8,24,1.5f);
        }

        void Side(int s,string suffix)
        {
            Vector3 axis=X*s;
            Group("Hip_Bracket"+suffix);
            batch.Plate(paint,new(s*242,1000,0),new(9,70,86),4);
            foreach(int z in new[]{-28,28})Bolt(new(s*247,1000,z),axis);
            Group("Hip"+suffix);
            Motor(s,215,920,39,58,210);
            Strap(s,80,800,95,55);Strap(s,80,660,87,40);
            foreach(int y in new[]{571,686})
            {
                batch.Plate(paint,new(s*227,y,0),new(12,24,86),5);
                foreach(int z in new[]{-28,28})Bolt(new(s*233,y,z),axis);
            }
            Group("Knee"+suffix);
            Motor(s,205,500,37,50,300);
            Strap(s,70,300,69,45);
            batch.Plate(pad,new(s*70,450,77),new(68,63,17),15);
            batch.Plate(paint,new(s*70,450,87),new(44,36,6),8);
            batch.Plate(alloy,new(s*185,175,0),new(28,28,38),5);
            Bolt(new(s*199,175,0),axis);
            Group("Ankle"+suffix);
            batch.Turn(paint,new(s*200,100,0),axis,24,10,0,24);
            batch.Turn(steel,new(s*206,100,0),axis,16,5,8);
            Bolt(new(s*207,100,0),axis);
            batch.Plate(paint,new(s*65,11,189),new(124,17,7),5);
            foreach(int z in new[]{-73,34,142})Bolt(new(s*130,10,z),axis);
            Group("Crutch_Ctrl"+suffix);
            var shaft=(Y-.193f*Z).normalized;
            // The upper barrel stays fixed. A sliding insert overlaps it inside the sleeve.
            parts["Crutch_Shaft"+suffix].GetComponent<Renderer>().enabled=false;
            batch.Turn(alloy,new(s*330,715,202),shaft,12,866,0,24);
            foreach(int y in new[]{292,337,865,958})
                batch.Turn(alloy,new(s*330,y,340-.193f*y),shaft,15,12);
            foreach(int z in new[]{65,76,161,173})batch.Turn(rubber,new(s*330,900,z),Z,17,6);
            batch.Plate(paint,new(s*380,1054,12),new(7,32,53),3);
            foreach(int z in new[]{-5,29})Bolt(new(s*384,1054,z),axis);

            var port=Socket("Pack_Port"+suffix,new(s*168,1120,-170),axis);
            var hip=Socket("Hip_Motor_Head"+suffix,new(s*215,920,-64),-Z);
            var outHip=Socket("Hip_Motor_Body"+suffix,new(s*215,742,-59),-Z);
            var knee=Socket("Knee_Motor_Head"+suffix,new(s*205,500,-56),-Z);
            Wire("Supply"+suffix,port,hip,s,.108f);
            Wire("Drive"+suffix,outHip,knee,s,.049f);
            Contacts(s,suffix);
        }

        Transform Socket(string key,Vector3 point,Vector3 axis)
        {
            Group(key);
            batch.Turn(polymer,point-axis*4,axis,11,17,0,12);
            batch.Turn(steel,point,axis,9,5,4,12);
            var t=new GameObject("Gland").transform;
            t.SetParent(owner,false);
            t.position=drawing.MultiplyPoint3x4(point);
            return t;
        }
        void Wire(string label,Transform a,Transform b,float sign,float bow)
        {
            var go=new GameObject(label);
            go.transform.SetParent(transform,false);
            go.AddComponent<Loom>().Connect(a,b,sign,bow,cable);
        }

        void Contacts(int s,string suffix)
        {
            // Exclude the outboard ankle pivot from the sole's ground footprint.
            if(parts.TryGetValue("Col_Foot"+suffix,out var proxy))
            {
                var foot=proxy.GetComponent<BoxCollider>();
                proxy.position=drawing.MultiplyPoint3x4(new Vector3(s*65,58,30));
                foot.size=new Vector3(.13f,.116f,.32f)/proxy.lossyScale.x;
            }
            var tip=parts["Crutch_Tip"+suffix];
            tip.GetComponent<Renderer>().enabled=false;
            var insert=new GameObject("Tip insert"+suffix).transform;
            insert.SetParent(tip,false);
            insert.position=drawing.MultiplyPoint3x4(new Vector3(s*330,19,336.33f));
            insert.rotation=Quaternion.LookRotation(drawing.MultiplyVector(Y-.193f*Z),Vector3.forward);
            var tube=new HardwareMesh(insert.worldToLocalMatrix*drawing);
            var shaft=(Y-.193f*Z).normalized;
            tube.Turn(steel,new(s*330,181,305),shaft,10,277,0,16);
            tube.Turn(rubber,new(s*330,33,333.63f),shaft,18,58,0,20,4);
            tube.Turn(alloy,new(s*330,63,327.84f),shaft,14,9);
            foreach(int y in new[]{12,22,32})
                tube.Turn(rubber,new(s*330,y,340-.193f*y),shaft,20,6);
            resources.Add(tube.Attach(insert));
            var ball=insert.gameObject.AddComponent<SphereCollider>();
            ball.radius=.019f/insert.lossyScale.x;
            insert.gameObject.AddComponent<TipInsert>();
            foreach(var other in GetComponentsInChildren<Collider>())
                if(other!=ball)Physics.IgnoreCollision(ball,other,true);
        }
    }
}

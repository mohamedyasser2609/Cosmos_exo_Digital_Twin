using UnityEngine;

namespace Cosmos.Biomechanics
{
    // A geometric contact envelope only. It estimates neither forces nor stability.
    public sealed class SupportDisplay : MonoBehaviour
    {
        readonly Vector3[] points=new Vector3[10],hull=new Vector3[21];
        readonly LineRenderer[] feet=new LineRenderer[2];
        LineRenderer edge,marker;
        Material ink;
        int count;
        void Awake()
        {
            ink=new Material(Shader.Find("Sprites/Default"));
            edge=Line("Simulated support",.006f,true);
            marker=Line("Projected mass estimate",.008f,true);
            for(int i=0;i<2;i++)feet[i]=Line("Plate phase "+i,.007f,true);
        }
        LineRenderer Line(string label,float width,bool loop)
        {
            var go=new GameObject(label);
            go.transform.SetParent(transform,false);
            var l=go.AddComponent<LineRenderer>();
            l.sharedMaterial=ink;l.startWidth=l.endWidth=width;l.loop=loop;
            l.useWorldSpace=true;l.shadowCastingMode=UnityEngine.Rendering.ShadowCastingMode.Off;
            l.receiveShadows=false;return l;
        }
        void Add(Vector3 p)
        {
            p.y=.008f;
            int i=count++;
            while(i>0&&(points[i-1].x>p.x||(points[i-1].x==p.x&&points[i-1].z>p.z)))
            {points[i]=points[i-1];i--;}
            points[i]=p;
        }
        static float Cross(Vector3 a,Vector3 b,Vector3 c)=>(b.x-a.x)*(c.z-a.z)-(b.z-a.z)*(c.x-a.x);
        public void Draw(GaitLab lab)
        {
            count=0;
            for(int i=0;i<2;i++)
            {
                if(lab.support[i])Add(lab.tips[i]);
                var l=feet[i];
                l.positionCount=4;
                l.startColor=l.endColor=lab.planted[i]?new Color(.14f,.84f,.71f):new Color(.96f,.64f,.13f);
                for(int k=0;k<4;k++)
                {
                    var p=lab.soles[i]+new Vector3(k<2?-.065f:.065f,.005f,k==1||k==2?.145f:-.145f);
                    if(lab.planted[i])Add(p);
                    l.SetPosition(k,p);
                }
            }
            int n=0;
            for(int direction=0;direction<2;direction++)
            {
                int start=n;
                for(int j=0;j<count;j++)
                {
                    var p=points[direction==0?j:count-1-j];
                    while(n>=start+2&&Cross(hull[n-2],hull[n-1],p)<=0)n--;
                    hull[n++]=p;
                }
                if(n>0)n--;
            }
            edge.positionCount=n;
            edge.startColor=edge.endColor=new Color(.18f,.62f,.87f);
            for(int i=0;i<n;i++)edge.SetPosition(i,hull[i]);
            var center=lab.EstimatedCenter;center.y=.012f;
            marker.positionCount=20;
            marker.startColor=marker.endColor=Color.white;
            for(int i=0;i<20;i++)marker.SetPosition(i,center+Quaternion.Euler(0,i*18,0)*Vector3.forward*.027f);
        }
        public void Hide(){edge.positionCount=marker.positionCount=feet[0].positionCount=feet[1].positionCount=0;}
        void OnDestroy(){if(ink)Destroy(ink);}
    }
}

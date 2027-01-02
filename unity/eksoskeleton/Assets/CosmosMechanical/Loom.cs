using UnityEngine;

namespace Cosmos.Mechanical
{
    // Two local sockets and a side guide. The cable has no physics or pose authority.
    [DefaultExecutionOrder(400)]
    public sealed class Loom : MonoBehaviour
    {
        const int Steps=24, Sides=8;
        Transform a,b;
        float side, slack, nominal;
        Mesh mesh;
        readonly Vector3[] vertices=new Vector3[(Steps+1)*Sides];
        readonly Vector3[] normals=new Vector3[(Steps+1)*Sides];
        public float Length { get; private set; }
        public float Error { get; private set; }
        public float Nominal => nominal;

        public void Connect(Transform start,Transform end,float sign,float bow,Material insulation)
        {
            a=start; b=end; side=sign; slack=bow;
            mesh=new Mesh {name="Flex · 8 mm"};
            mesh.MarkDynamic();
            gameObject.AddComponent<MeshFilter>().sharedMesh=mesh;
            gameObject.AddComponent<MeshRenderer>().sharedMaterial=insulation;
            int[] indices=new int[Steps*Sides*6];
            int k=0;
            for(int i=0;i<Steps;i++)
            for(int j=0;j<Sides;j++)
            {
                int u=i*Sides+j,v=i*Sides+(j+1)%Sides;
                indices[k++]=u;indices[k++]=v;indices[k++]=u+Sides;
                indices[k++]=v;indices[k++]=v+Sides;indices[k++]=u+Sides;
            }
            nominal=Arc(b.position-a.position,transform.right*side*slack+transform.up*.045f);
            LateUpdate();
            mesh.triangles=indices;
        }

        // Simpson integration of the quadratic guide's speed; no per-frame allocations.
        static float Arc(Vector3 chord,Vector3 bend)
        {
            float sum=0;
            for(int i=0;i<=8;i++)
                sum+=(i==0||i==8?1:i%2==0?2:4)*(chord+bend*(4-i)).magnitude;
            return sum/24;
        }

        void LateUpdate()
        {
            if(!a || !b)return;
            Vector3 p=a.position,q=b.position;
            var lateral=transform.right*side;
            var rear=transform.up; // FBX local +Y points rearward.
            var guide=lateral*slack+rear*.045f;
            float low=.12f, high=1.95f;
            for(int iter=0;iter<11;iter++)
            {
                float mid=(low+high)*.5f;
                if(Arc(q-p,guide*mid)<nominal)low=mid;else high=mid;
            }
            guide*=(low+high)*.5f;
            Vector3 prev=p;
            Length=0;
            Error=0;
            for(int i=0;i<=Steps;i++)
            {
                float t=(float)i/Steps;
                var center=Vector3.Lerp(p,q,t)+guide*(4*t*(1-t));
                var tangent=(q-p+guide*(4-8*t)).normalized;
                var u=Vector3.Cross(tangent,rear).normalized;
                var v=Vector3.Cross(tangent,u);
                Length+=Vector3.Distance(prev,center);
                prev=center;
                Vector3 sum=Vector3.zero;
                for(int j=0;j<Sides;j++)
                {
                    float phi=j*2*Mathf.PI/Sides;
                    var n=u*Mathf.Cos(phi)+v*Mathf.Sin(phi);
                    normals[i*Sides+j]=transform.InverseTransformDirection(n);
                    var point=transform.InverseTransformPoint(center+.004f*n);
                    vertices[i*Sides+j]=point;
                    sum+=point;
                }
                if(i==0||i==Steps)Error=Mathf.Max(Error,Vector3.Distance(transform.TransformPoint(sum/Sides),i==0?p:q));
            }
            mesh.vertices=vertices;
            mesh.normals=normals;
            mesh.RecalculateBounds();
        }
        void OnDestroy(){if(mesh)Destroy(mesh);}
    }
}

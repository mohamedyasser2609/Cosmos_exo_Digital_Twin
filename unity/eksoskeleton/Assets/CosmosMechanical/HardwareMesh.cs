using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace Cosmos.Mechanical
{
    // Build one indexed mesh per moving assembly, grouped by finish.
    internal sealed class HardwareMesh
    {
        readonly List<Vector3> points=new(), normals=new();
        readonly List<Vector2> uv=new();
        readonly Dictionary<Material,List<int>> groups=new();
        readonly Matrix4x4 matrix;
        readonly Matrix4x4 normalMatrix;

        public HardwareMesh(Matrix4x4 fromMillimetres)
        {
            matrix=fromMillimetres;
            // Drawing mm to FBX local space can scale a unit direction to 1e-5,
            // which Vector3.normalized rounds to zero. Normals use inverse transpose.
            normalMatrix=fromMillimetres.inverse.transpose;
        }

        // Lathed bevels, optional annular bore. Dimensions in drawing millimetres.
        public void Turn(Material finish,Vector3 center,Vector3 axis,float radius,float depth,
                         float bore=0,int sides=20,float bevel=1)
        {
            if(!groups.TryGetValue(finish,out var tris))groups[finish]=tris=new List<int>();
            var basis=Quaternion.FromToRotation(Vector3.forward,axis.normalized);
            var h=depth*.5f;
            float e=Mathf.Min(bevel,Mathf.Min(h*.8f,(radius-bore)*.4f));
            void Band(float r0,float z0,float r1,float z1)
            {
                int first=points.Count;
                for(int i=0;i<=sides;i++)
                {
                    float angle=i*2*Mathf.PI/sides;
                    var radial=basis*new Vector3(Mathf.Cos(angle),Mathf.Sin(angle),0);
                    var dir=basis*Vector3.forward;
                    var n=normalMatrix.MultiplyVector(radial*(z1-z0)-dir*(r1-r0)).normalized;
                    for(int k=0;k<2;k++)
                    {
                        var pt=center+radial*(k==0?r0:r1)+dir*(k==0?z0:z1);
                        points.Add(matrix.MultiplyPoint3x4(pt));
                        normals.Add(n);
                        uv.Add(new Vector2((float)i/sides,k));
                    }
                    if(i==sides)continue;
                    int a=first+2*i;
                    if(r0>0){tris.Add(a);tris.Add(a+2);tris.Add(a+1);}
                    if(r1>0){tris.Add(a+1);tris.Add(a+2);tris.Add(a+3);}
                }
            }
            Band(bore,-h,radius-e,-h);
            if(e>0)Band(radius-e,-h,radius,-h+e);
            Band(radius,-h+e,radius,h-e);
            if(e>0)Band(radius,h-e,radius-e,h);
            Band(radius-e,h,bore,h);
            if(bore>0)Band(bore,h,bore,-h);
        }

        // Rounded rectangular machined stock, with a chamfer at either face.
        public void Plate(Material finish,Vector3 center,Vector3 size,float corner=3)
        {
            if(!groups.TryGetValue(finish,out var tris))groups[finish]=tris=new List<int>();
            var h=size*.5f;
            float r=Mathf.Min(corner,Mathf.Min(h.x,h.y)*.95f);
            float e=Mathf.Min(1,Mathf.Min(r*.65f,h.z*.65f));
            int start=points.Count;
            const int count=16;
            for(int layer=0;layer<4;layer++)
            for(int i=0;i<count;i++)
            {
                float angle=(i/4+(i%4)/3f)*Mathf.PI*.5f;
                var v=new Vector3(Mathf.Cos(angle),Mathf.Sin(angle),0);
                var offset=new Vector3((i<4||i>=12?1:-1)*(h.x-r),(i<8?1:-1)*(h.y-r),0);
                bool face=layer==0||layer==3;
                float sign=layer<2?-1:1;
                var pt=offset+v*(face?r-e:r)+Vector3.forward*(sign*(face?h.z:h.z-e));
                points.Add(matrix.MultiplyPoint3x4(center+pt));
                normals.Add(normalMatrix.MultiplyVector(face?Vector3.forward*sign:v).normalized);
                uv.Add(new Vector2(pt.x/size.x+.5f,pt.y/size.y+.5f));
                int a=start+layer*count+i,b=start+layer*count+(i+1)%count;
                if(layer<3)tris.AddRange(new[]{a,b,a+count,b,b+count,a+count});
                if(face&&i>0&&i<count-1)
                {
                    tris.Add(start+layer*count);
                    tris.Add(layer==0?b:a);tris.Add(layer==0?a:b);
                }
            }
        }

        public Mesh Attach(Transform parent)
        {
            var go=new GameObject("Precision hardware");
            go.transform.SetParent(parent,false);
            var mesh=new Mesh{name=parent.name+" hardware"};
            mesh.SetVertices(points);mesh.SetNormals(normals);mesh.SetUVs(0,uv);
            mesh.subMeshCount=groups.Count;
            int index=0;
            foreach(var g in groups)mesh.SetTriangles(g.Value,index++);
            go.AddComponent<MeshFilter>().sharedMesh=mesh;
            go.AddComponent<MeshRenderer>().sharedMaterials=groups.Keys.ToArray();
            return mesh;
        }
    }
}

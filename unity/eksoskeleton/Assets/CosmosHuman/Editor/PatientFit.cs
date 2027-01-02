using UnityEditor;
using UnityEngine;
using System.Linq;
using System.Collections.Generic;
using static UnityEngine.Mathf;

namespace Cosmos.Human
{
    // Offline tailoring of the licensed skin in metres. Keep the source UV atlas and rig hierarchy.
    public static class PatientFit
    {
        const string Dir="Assets/CosmosHuman/";
        static float Ease(float a,float b,float x)=>SmoothStep(0,1,InverseLerp(a,b,x));
        static Vector3 Fit(Vector3 v)
        {
            float s=Sign(v.x),x=Abs(v.x),y=v.y,z=v.z;
            float split=Lerp(.235f,.156f,Ease(1.11f,1.34f,y));
            float arm=Ease(split,split+.101f,x)*Ease(.81f,1.01f,y);
            if(x>.34f)arm=1;
            float leg=1-Ease(.71f,.93f,y);
            float shoe=1-Ease(.095f,.19f,y);
            float calf=1-Ease(.5f,.79f,y);
            float face=Ease(1.38f,1.53f,y);
            float trunk=Lerp(.82f,1,face);
            float center=Lerp(.107f,.161f,InverseLerp(.78f,.06f,y));
            float legX=Lerp(.083f,.071f,calf)+(x-center)*Lerp(.79f,.72f,calf);
            legX=Lerp(legX,.065f+(x-.166f)*.77f,shoe);
            float legZ=Lerp((z+.013f)*.77f,(z+.049f)*.81f,calf);
            legZ=Lerp(legZ,.033f+.87f*z,shoe);
            float h=y<.51f?.021f+y*.479f/.51f:y<.89f?.50f+(y-.51f)*.42f/.38f:y+.03f*(1-Ease(.89f,1.54f,y));
            var body=new Vector3(s*Lerp(x*Lerp(.89f,1,face),Max(.001f,legX),leg),h,
                Lerp((z+.024f)*trunk,legZ,leg));
            // Compress the cloth only around a strap, easing into the uncompressed silhouette.
            void Support(float level,float centerX,float radius,float band)
            {
                float blend=1-Ease(band,band+.043f,Abs(h-level));
                if(blend<=0)return;
                var radial=new Vector2(body.x-s*centerX,body.z);
                var delta=(Vector2.ClampMagnitude(radial,radius)-radial)*blend;
                body.x+=delta.x;
                body.z+=delta.y;
            }
            Support(.8f,.08f,.087f,.035f);
            Support(.66f,.08f,.079f,.027f);
            Support(.45f,.07f,.070f,.041f);
            Support(.30f,.07f,.061f,.031f);
            if(arm<=0)return body;
            // Map the A-pose upper arm and forearm to the cuff and hand axes.
            float corner=Max(0,.071f-Abs(1.15f-y));
            float soften=corner*corner/.284f;
            float t=InverseLerp(1.38f,1.15f,y+soften);
            float u=InverseLerp(1.15f,.951f,y-soften);
            float cx=.204f+.12f*t+.145f*u;
            float cz=-.055f+.021f*u;
            float px=.205f+.089f*t+.046f*u;
            float py=1.405f+Max(0,y-1.38f)-.222f*t-.238f*u;
            float pz=-.005f-.067f*t+.151f*u;
            float dx=(x-cx)*.81f,dz=(z-cz)*.87f;
            var sleeve=new Vector3(s*(px+dx),py+dz*u*.51f,pz+dz*(1-.25f*u));
            float cuff=1-Ease(.045f,.092f,Abs(py-1.054f));
            var forearm=new Vector2(sleeve.x-s*.314f,sleeve.z-.012f);
            var pad=cuff*(Vector2.ClampMagnitude(forearm,.050f)-forearm);
            sleeve+=new Vector3(pad.x,0,pad.y);
            float wrist=Ease(.997f,.92f,y);
            float palm=InverseLerp(.956f,.754f,y);
            float curl=.45f+4.23f*palm;
            float radius=.031f+Clamp(x-(.482f+.046f*palm),-.034f,.034f)*.47f;
            var hand=new Vector3(s*(.330f+radius*Sin(curl)),.90f+radius*Cos(curl),
                .117f+(z+.033f)*.91f-.028f*(1-palm));
            return Vector3.Lerp(body,Vector3.Lerp(sleeve,hand,wrist),arm);
        }

        static Vector3 Joint(string n,Vector3 original)
        {
            float s=n.StartsWith("Left")?-1:1;
            string label=n.Replace("Left","").Replace("Right","");
            return label switch
            {
                "UpLeg"=>new Vector3(s*.08f,.92f,0),
                "Leg"=>new Vector3(s*.07f,.50f,0),
                "Foot"=>new Vector3(s*.065f,.10f,0),
                "ToeBase"=>new Vector3(s*.065f,.05f,.13f),
                "Arm"=>new Vector3(s*.205f,1.405f,0),
                "ForeArm"=>new Vector3(s*.294f,1.183f,-.072f),
                "Hand"=>new Vector3(s*.321f,.95f,.085f),
                _=>Fit(original)
            };
        }
        static void Write(Object asset,string name)
        {
            var old=AssetDatabase.LoadMainAssetAtPath(Dir+name);
            if(old){EditorUtility.CopySerialized(asset,old);EditorUtility.SetDirty(old);AssetDatabase.SaveAssetIfDirty(old);}
            else AssetDatabase.CreateAsset(asset,Dir+name);
        }
        static Texture2D FabricResponse(string source)
        {
            const string target=Dir+"SurfaceResponse.png";
            var existing=AssetDatabase.LoadAssetAtPath<Texture2D>(target);
            if(!existing||existing.format==TextureFormat.DXT1)
            {
                var map=new Texture2D(2,2,TextureFormat.RGBA32,false,true);
                map.LoadImage(System.IO.File.ReadAllBytes(source));
                var colors=map.GetPixels32();
                for(int i=0;i<colors.Length;i++)
                    colors[i]=new Color32(0,0,0,(byte)(30+(255-colors[i].r)*.54f));
                var rgba=new Texture2D(map.width,map.height,TextureFormat.RGBA32,false,true);
                rgba.SetPixels32(colors);
                System.IO.File.WriteAllBytes(target,rgba.EncodeToPNG());
                Object.DestroyImmediate(rgba);
                Object.DestroyImmediate(map);
                AssetDatabase.ImportAsset(target);
                var imp=(TextureImporter)AssetImporter.GetAtPath(target);
                imp.sRGBTexture=false;
                imp.maxTextureSize=1024;
                imp.SaveAndReimport();
            }
            return AssetDatabase.LoadAssetAtPath<Texture2D>(target);
        }
        public static string Build()
        {
            var root=Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(Dir+"Patient.fbx"));
            try
            {
                root.name="FittedPatient";
                var sk=root.GetComponentInChildren<SkinnedMeshRenderer>();
                var bones=sk.bones;
                var mesh=Object.Instantiate(sk.sharedMesh);
                mesh.name="FittedSkin";
                var matrix=sk.transform.localToWorldMatrix;
                var bind=mesh.bindposes;
                var pos=new Dictionary<Transform,Vector3>();
                for(int i=0;i<bones.Length;i++)
                    pos[bones[i]]=Joint(bones[i].name,matrix.MultiplyPoint3x4(bind[i].inverse.MultiplyPoint3x4(Vector3.zero)));
                if(root.TryGetComponent<Animator>(out var animator))Object.DestroyImmediate(animator);
                foreach(var b in root.GetComponentsInChildren<Transform>())
                {
                    b.localScale=Vector3.one;
                    b.rotation=Quaternion.identity;
                    b.position=pos.TryGetValue(b,out var point)?point:Vector3.zero;
                }
                var vertices=mesh.vertices;
                for(int i=0;i<vertices.Length;i++)vertices[i]=Fit(matrix.MultiplyPoint3x4(vertices[i]));
                // The generic source lets shin weights reach the sole. Seat the shoe on
                // the plate, and blend from ankle to shin through the trouser hem.
                var weights=mesh.boneWeights;
                foreach(string side in new[]{"Left","Right"})
                {
                    int foot=System.Array.FindIndex(bones,b=>b.name==side+"Foot");
                    int shin=System.Array.FindIndex(bones,b=>b.name==side+"Leg");
                    int toe=System.Array.FindIndex(bones,b=>b.name==side+"ToeBase");
                    for(int i=0;i<vertices.Length;i++)
                    {
                        var p=vertices[i];
                        if((p.x<0)!=(side=="Left")||p.y>.205f)continue;
                        float w=Ease(.090f,.187f,p.y);
                        float tip=Ease(.06f,.145f,p.z)*(1-w);
                        weights[i]=new BoneWeight{boneIndex0=foot,weight0=Max(0,1-w-tip),
                            boneIndex1=shin,weight1=w,boneIndex2=toe,weight2=tip};
                    }
                }
                mesh.boneWeights=weights;
                mesh.vertices=vertices;
                mesh.bindposes=bones.Select(t=>t.worldToLocalMatrix).ToArray();
                mesh.RecalculateBounds();
                mesh.RecalculateNormals();
                mesh.RecalculateTangents();
                Write(mesh,"FittedSkin.asset");
                sk.sharedMesh=AssetDatabase.LoadAssetAtPath<Mesh>(Dir+"FittedSkin.asset");
                sk.localBounds=new Bounds(Vector3.zero,Vector3.one*3);
                sk.updateWhenOffscreen=true;
                var mat=new Material(Shader.Find("Universal Render Pipeline/Lit")){name="Patient"};
                string tex=Dir+"man-in-t-shirt-rigged_";
                var normal=(TextureImporter)AssetImporter.GetAtPath(tex+"normal.jpg");
                if(normal.textureType!=TextureImporterType.NormalMap)
                {
                    normal.textureType=TextureImporterType.NormalMap;
                    normal.SaveAndReimport();
                }
                mat.SetTexture("_BaseMap",AssetDatabase.LoadAssetAtPath<Texture2D>(tex+"basecolor.jpg"));
                mat.SetTexture("_BumpMap",AssetDatabase.LoadAssetAtPath<Texture2D>(tex+"normal.jpg"));
                mat.SetFloat("_BumpScale",.46f);
                mat.EnableKeyword("_NORMALMAP");
                mat.SetTexture("_MetallicGlossMap",FabricResponse(tex+"metallic-roughness_roughness.jpg"));
                mat.EnableKeyword("_METALLICSPECGLOSSMAP");
                mat.SetFloat("_Smoothness",.49f);
                mat.SetFloat("_Metallic",0);
                Write(mat,"Patient.mat");
                sk.sharedMaterial=AssetDatabase.LoadAssetAtPath<Material>(Dir+"Patient.mat");
                PrefabUtility.SaveAsPrefabAsset(root,Dir+"FittedPatient.prefab");
                return mesh.bounds+" "+bones.Length;
            }
            finally{Object.DestroyImmediate(root);}
        }
    }
}

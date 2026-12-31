using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.Rendering;

namespace Studio.ModularCharacter.Runtime
{
    public enum CharacterArchetype { StylizedAnimeVrm, RealisticMhr }

    [Serializable]
    public struct ModularPartDescriptor
    {
        public string SlotId;
        public Mesh[] LodMeshes;
        public Mesh FullHairMesh;
        public Mesh CrownCutHairMesh;
        public Mesh LowCapHairMesh;
        public string OutlineChannel;
        public bool UseTextureArray;
        public int TextureArraySlice;
        public Texture2D FaceSdfMap;
    }

    [Serializable]
    public struct SpringChainSpec
    {
        public string ChainId;
        public string RootBone;
        public string[] Bones;
        public string LeafBone;
        public float Stiffness;
        public float Drag;
        public float GravityPower;
        public float HitRadiusM;
    }

    [Serializable]
    public struct StencilPassConfig
    {
        public int PassIndex;
        public string Name;
        public int StencilRef;
        public int CompareRef;
        public float EyeRevealAlpha;
    }

    public sealed class UnityModularCharacterAssembler : MonoBehaviour
    {
        public const string SchemaVersion = "1.0.0";
        public const string SkeletonProfile = "canonical_56_plus_8";
        public const string NeckSeamContract = "neck_seam_v1";
        public const float MaxMainThreadSwapMs = 2.0f;
        public const float MaxGpuSubBlitMs = 0.3f;
        public const int AtlasResolutionPx = 4096;
        public const int MaxSpringChainsLod0 = 16;
        public const int MaxSpringChainsLod1 = 6;
        public const int MaxDynamicJointsLod0 = 64;
        public const float FixedSpringSubstepSec = 1.0f / 60.0f;
        public const string ForbiddenOutlineChannel = "COLOR_0";
        public static readonly float[] LodClearanceMm = { 0.0f, 0.5f, 1.2f, 2.5f };
        public static readonly int[] LodSpringBudget = { 16, 6, 0, 0 };
        public static readonly string[] CutVariants = { "full", "crown_cut", "low_cap" };
        public static readonly string[] ScalpZones = { "zone_crown_L", "zone_crown_R", "zone_top", "zone_occiput_back", "zone_temples" };
        public static readonly string[] Canonical56Bones =
        {
            "Root", "Hips", "Spine", "Chest", "UpperChest", "Neck", "Head", "Jaw", "LeftEye", "RightEye",
            "LeftShoulder", "LeftUpperArm", "LeftLowerArm", "LeftHand",
            "LeftThumbProximal", "LeftThumbIntermediate", "LeftThumbDistal",
            "LeftIndexProximal", "LeftIndexIntermediate", "LeftIndexDistal",
            "LeftMiddleProximal", "LeftMiddleIntermediate", "LeftMiddleDistal",
            "LeftRingProximal", "LeftRingIntermediate", "LeftRingDistal",
            "LeftLittleProximal", "LeftLittleIntermediate", "LeftLittleDistal",
            "RightShoulder", "RightUpperArm", "RightLowerArm", "RightHand",
            "RightThumbProximal", "RightThumbIntermediate", "RightThumbDistal",
            "RightIndexProximal", "RightIndexIntermediate", "RightIndexDistal",
            "RightMiddleProximal", "RightMiddleIntermediate", "RightMiddleDistal",
            "RightRingProximal", "RightRingIntermediate", "RightRingDistal",
            "RightLittleProximal", "RightLittleIntermediate", "RightLittleDistal",
            "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "LeftToes",
            "RightUpperLeg", "RightLowerLeg", "RightFoot", "RightToes"
        };
        public static readonly string[] SiblingTwist8Bones =
        {
            "LeftUpperArmTwist", "LeftLowerArmTwist", "RightUpperArmTwist", "RightLowerArmTwist",
            "LeftUpperLegTwist", "LeftLowerLegTwist", "RightUpperLegTwist", "RightLowerLegTwist"
        };
        public static readonly Dictionary<string, RectInt> UvQuadrants4K = new Dictionary<string, RectInt>
        {
            { "Q0_head_face", new RectInt(0, 2048, 2048, 2048) },
            { "Q1_torso_body", new RectInt(2048, 2048, 2048, 2048) },
            { "Q2_limbs_hands", new RectInt(0, 0, 2048, 2048) },
            { "Q3_garment_acc", new RectInt(2048, 0, 2048, 2048) }
        };
        public static readonly Dictionary<string, string[]> InteractionZoneStates = new Dictionary<string, string[]>
        {
            { "waist_hem", new[] { "untucked", "tucked", "half_tuck" } },
            { "ankle_cuff", new[] { "over_pants", "under_pants" } },
            { "wrist_cuff", new[] { "over_gloves", "under_gloves", "rolled" } },
            { "collar_neck", new[] { "open", "closed", "folded" } },
            { "front_placket", new[] { "open", "closed" } },
            { "thigh_pocket", new[] { "flush", "cargo_expanded", "under_skirt" } }
        };
        public static readonly StencilPassConfig[] BangStencilPasses4 =
        {
            new StencilPassConfig { PassIndex = 1, Name = "Face", StencilRef = 1, CompareRef = 0, EyeRevealAlpha = 1.0f },
            new StencilPassConfig { PassIndex = 2, Name = "BrowsLashesIris", StencilRef = 2, CompareRef = 0, EyeRevealAlpha = 1.0f },
            new StencilPassConfig { PassIndex = 3, Name = "FrontBangs", StencilRef = 3, CompareRef = 2, EyeRevealAlpha = 0.35f },
            new StencilPassConfig { PassIndex = 4, Name = "HairVolumeAndOutline", StencilRef = 0, CompareRef = 0, EyeRevealAlpha = 1.0f }
        };

        private static readonly int PropHatCavityInv = Shader.PropertyToID("u_hat_cavity_inv");
        private static readonly int PropHatCavityRadii = Shader.PropertyToID("u_hat_cavity_radii");
        private static readonly int PropHatFalloffMm = Shader.PropertyToID("u_hat_falloff_mm");
        private static readonly int PropHatInsetMm = Shader.PropertyToID("u_hat_inset_mm");
        private static readonly int PropHatActive = Shader.PropertyToID("u_hat_cavity_active");
        private static readonly int PropBodyCullMask = Shader.PropertyToID("u_body_cull_mask");
        private static readonly int PropBodyCullBitmask = Shader.PropertyToID("u_body_cull_bitmask_32");
        private static readonly int PropBodyCullErodePx = Shader.PropertyToID("u_body_cull_erode_px");
        private static readonly int PropTexArraySlice = Shader.PropertyToID("u_tex_array_slice");
        private static readonly int PropLodClearanceMm = Shader.PropertyToID("u_lod_clearance_mm");
        private static readonly int PropFaceSdfMap = Shader.PropertyToID("u_face_sdf_map");
        private static readonly int PropAlphaToCoverage = Shader.PropertyToID("_AlphaToCoverage");

        [SerializeField] private CharacterArchetype archetype = CharacterArchetype.StylizedAnimeVrm;
        [SerializeField] private Transform skeletonRoot;
        [SerializeField] private SkinnedMeshRenderer frontBuffer;
        [SerializeField] private SkinnedMeshRenderer backBuffer;
        [SerializeField] private Texture2D atlas4K;
        [SerializeField] private Texture2DArray texture2DArray;

        private readonly Dictionary<string, Transform> _canonicalBoneMap = new Dictionary<string, Transform>(64);
        private readonly Dictionary<string, ModularPartDescriptor> _equippedParts = new Dictionary<string, ModularPartDescriptor>();
        private readonly List<SpringChainSpec> _springPool = new List<SpringChainSpec>(MaxSpringChainsLod0);
        private readonly Dictionary<Transform, (Vector3 prev, Vector3 curr, Vector3 anchor, Vector3 applied)> _springs = new();
        private MaterialPropertyBlock _mpb;
        private Mesh _stagedMesh;
        private Transform[] _stagedBones;
        private int _activeLod;
        private string _activeCutVariant = "full";
        private float _springAccumSec;
        public double LastSwapMs { get; private set; }
        public double LastSubBlitMs { get; private set; }

        private void Awake()
        {
            _mpb = new MaterialPropertyBlock();
            if (atlas4K == null) atlas4K = new Texture2D(AtlasResolutionPx, AtlasResolutionPx, TextureFormat.RGBA32, true, false);
            RebuildCanonicalBoneMap();
        }

        private void LateUpdate() => StepFastSpringBone(Time.deltaTime);

        public bool RebuildCanonicalBoneMap()
        {
            ResetDynamics();
            _canonicalBoneMap.Clear();
            if (skeletonRoot == null) return false;
            foreach (Transform bone in skeletonRoot.GetComponentsInChildren<Transform>(true))
            {
                if (bone.name.EndsWith("_end", StringComparison.OrdinalIgnoreCase)) throw new InvalidOperationException("Rejected *_end bone leak: " + bone.name);
                _canonicalBoneMap[bone.name] = bone;
            }
            foreach (string required in Canonical56Bones) if (!_canonicalBoneMap.ContainsKey(required)) return false;
            foreach (string twist in SiblingTwist8Bones) if (!_canonicalBoneMap.ContainsKey(twist)) return false;
            return _canonicalBoneMap.Count >= 64;
        }

        public async Task<bool> StageLoadoutAsync(IReadOnlyList<ModularPartDescriptor> parts, CancellationToken ct)
        {
            List<string> canonicalOrder = new List<string>(64);
            canonicalOrder.AddRange(Canonical56Bones);
            canonicalOrder.AddRange(SiblingTwist8Bones);
            foreach (ModularPartDescriptor part in parts)
            {
                if (string.Equals(part.OutlineChannel, ForbiddenOutlineChannel, StringComparison.OrdinalIgnoreCase))
                    throw new ArgumentException("COLOR_0 outline channel is forbidden; use TEXCOORD_2 texcoord2_octahedral");
                _equippedParts[part.SlotId] = part;
            }
            Transform[] remappedBones = await Task.Run(() =>
            {
                ct.ThrowIfCancellationRequested();
                Transform[] arr = new Transform[canonicalOrder.Count];
                for (int i = 0; i < canonicalOrder.Count; i++) _canonicalBoneMap.TryGetValue(canonicalOrder[i], out arr[i]);
                return arr;
            }, ct);
            Mesh built = new Mesh { name = "ModularCharacter_DoubleBuffered" };
            built.CombineMeshes(BuildCombineInstances(_activeLod), false, false);
            _stagedMesh = built;
            _stagedBones = remappedBones;
            return CommitStagedLoadout();
        }

        public bool CommitStagedLoadout()
        {
            if (_stagedMesh == null || backBuffer == null || frontBuffer == null) return false;
            Stopwatch sw = Stopwatch.StartNew();
            backBuffer.sharedMesh = _stagedMesh;
            backBuffer.bones = _stagedBones;
            backBuffer.rootBone = _canonicalBoneMap.TryGetValue("Hips", out Transform hips) ? hips : skeletonRoot;
            backBuffer.enabled = true;
            frontBuffer.enabled = false;
            (frontBuffer, backBuffer) = (backBuffer, frontBuffer);
            _stagedMesh = null;
            sw.Stop();
            LastSwapMs = sw.Elapsed.TotalMilliseconds;
            return LastSwapMs <= MaxMainThreadSwapMs;
        }

        public void BlitAtlasQuadrant(string quadrantKey, Texture2D sourceTex)
        {
            if (!UvQuadrants4K.TryGetValue(quadrantKey, out RectInt rect)) throw new ArgumentException("Unknown 4096 UV quadrant: " + quadrantKey);
            Stopwatch sw = Stopwatch.StartNew();
            Graphics.CopyTexture(sourceTex, 0, 0, 0, 0, Mathf.Min(sourceTex.width, rect.width), Mathf.Min(sourceTex.height, rect.height), atlas4K, 0, 0, rect.x, rect.y);
            sw.Stop();
            LastSubBlitMs = sw.Elapsed.TotalMilliseconds;
        }

        public void BindTextureArraySlice(Renderer target, int sliceIndex)
        {
            if (target == null) return;
            target.GetPropertyBlock(_mpb);
            _mpb.SetInt(PropTexArraySlice, sliceIndex);
            target.SetPropertyBlock(_mpb);
        }

        public Material ConfigureArchetypeMaterial(ModularPartDescriptor part, Material mat)
        {
            if (string.Equals(part.OutlineChannel, ForbiddenOutlineChannel, StringComparison.OrdinalIgnoreCase))
                throw new ArgumentException("COLOR_0 outline channel is forbidden; use texcoord2_octahedral");
            if (archetype == CharacterArchetype.StylizedAnimeVrm)
            {
                mat.shader = Shader.Find("VRM10/MToon10") ?? mat.shader;
                mat.EnableKeyword("_OUTLINE_TEXCOORD2_OCTAHEDRAL");
                mat.DisableKeyword("_OUTLINE_COLOR0");
                if (part.FaceSdfMap != null) mat.SetTexture(PropFaceSdfMap, part.FaceSdfMap);
                ConfigureBangStencilMaterial(part.SlotId, mat);
            }
            else
            {
                mat.shader = Shader.Find("Universal Render Pipeline/Lit") ?? mat.shader;
                bool isHair = part.SlotId.StartsWith("hair_", StringComparison.Ordinal);
                mat.SetFloat(PropAlphaToCoverage, isHair ? 1.0f : 0.0f);
                if (isHair)
                {
                    mat.EnableKeyword("_HAIR_ANYHAIR_3LOD_A2C");
                    mat.EnableKeyword("_HAIR_BLUE_NOISE_DITHER_TAA");
                }
            }
            return mat;
        }

        public void ConfigureBangStencilMaterial(string slotId, Material mat)
        {
            StencilPassConfig pass = slotId == "head" ? BangStencilPasses4[0] : slotId == "eyes" ? BangStencilPasses4[1] : slotId == "hair_bangs" ? BangStencilPasses4[2] : BangStencilPasses4[3];
            if (slotId == "hair_bangs") mat.SetFloat("_EyeRevealAlpha", pass.EyeRevealAlpha);
            mat.SetInt("_StencilRef", pass.StencilRef);
            mat.SetInt("_StencilComp", pass.CompareRef > 0 ? (int)CompareFunction.Equal : (int)CompareFunction.Always);
            mat.SetInt("_StencilPass", (int)StencilOp.Replace);
        }

        public Dictionary<string, string> ApplyInteractionStates(IReadOnlyDictionary<string, string> requested, Texture2D bodyCullMask, uint bitmask32, int erodePx = 3)
        {
            Dictionary<string, string> resolved = new Dictionary<string, string>(6);
            foreach (KeyValuePair<string, string[]> entry in InteractionZoneStates)
            {
                string state = requested != null && requested.TryGetValue(entry.Key, out string req) && Array.IndexOf(entry.Value, req) >= 0 ? req : entry.Value[0];
                resolved[entry.Key] = state;
                ApplyZoneBlendShapes(entry.Key, state);
            }
            if (frontBuffer != null)
            {
                frontBuffer.GetPropertyBlock(_mpb);
                _mpb.SetTexture(PropBodyCullMask, bodyCullMask);
                _mpb.SetInteger(PropBodyCullBitmask, unchecked((int)bitmask32));
                _mpb.SetInt(PropBodyCullErodePx, Mathf.Clamp(erodePx, 2, 4));
                frontBuffer.SetPropertyBlock(_mpb);
            }
            return resolved;
        }

        private void ApplyZoneBlendShapes(string zone, string state)
        {
            if (frontBuffer == null || frontBuffer.sharedMesh == null) return;
            var (active, morphName) = zone switch
            {
                "waist_hem" => ("tucked", "waist_hem_tuck_shrink"),
                "ankle_cuff" => ("over_pants", "ankle_cuff_under_boot_shrink"),
                "wrist_cuff" => ("under_gloves", "sleeve_cuff_under_glove_shrink"),
                "front_placket" => ("closed", "chest_under_jacket_shrink"),
                "collar_neck" => ("closed", "collar_closed"),
                "thigh_pocket" => ("under_skirt", "thigh_pocket_flatten"),
                _ => (null, null)
            };
            if (morphName == null) return;
            int idx = frontBuffer.sharedMesh.GetBlendShapeIndex(morphName);
            if (idx >= 0) frontBuffer.SetBlendShapeWeight(idx, state == active ? 100.0f : 0.0f);
        }

        public void ApplyHatSuppression(string cutVariant, Matrix4x4 cavityInv, Vector3 radiiM, float falloffMm = 12.0f, float insetMm = 2.5f)
        {
            _activeCutVariant = Array.IndexOf(CutVariants, cutVariant) >= 0 ? cutVariant : "full";
            if (frontBuffer == null) return;
            frontBuffer.GetPropertyBlock(_mpb);
            _mpb.SetMatrix(PropHatCavityInv, cavityInv);
            _mpb.SetVector(PropHatCavityRadii, radiiM);
            _mpb.SetFloat(PropHatFalloffMm, falloffMm);
            _mpb.SetFloat(PropHatInsetMm, insetMm);
            _mpb.SetInt(PropHatActive, _activeCutVariant == "full" ? 0 : 1);
            frontBuffer.SetPropertyBlock(_mpb);
        }

        public void SetMasterLod(int lodLevel)
        {
            int nextLod = Mathf.Clamp(lodLevel, 0, LodClearanceMm.Length - 1);
            if (_activeLod != nextLod) ResetDynamics();
            _activeLod = nextLod;
            if (frontBuffer == null) return;
            frontBuffer.GetPropertyBlock(_mpb);
            _mpb.SetFloat(PropLodClearanceMm, LodClearanceMm[_activeLod]);
            frontBuffer.SetPropertyBlock(_mpb);
        }

        public bool RegisterSpringChain(SpringChainSpec spec)
        {
            if (string.IsNullOrEmpty(spec.LeafBone) || !spec.LeafBone.EndsWith("_Tip", StringComparison.Ordinal)) return false;
            if (string.IsNullOrEmpty(spec.RootBone) || spec.RootBone.EndsWith("_end", StringComparison.OrdinalIgnoreCase) || spec.LeafBone.EndsWith("_end", StringComparison.OrdinalIgnoreCase)) return false;
            if (_springPool.Count >= MaxSpringChainsLod0) return false;
            _springPool.Add(spec);
            return true;
        }

        public void StepFastSpringBone(float deltaTimeSec)
        {
            int budget = LodSpringBudget[_activeLod];
            if (budget <= 0 || _springPool.Count == 0) return;
            _springAccumSec += Mathf.Min(deltaTimeSec, 0.1f);
            while (_springAccumSec >= FixedSpringSubstepSec)
            {
                _springAccumSec -= FixedSpringSubstepSec;
                int activeCount = Mathf.Min(_springPool.Count, budget);
                for (int i = 0; i < activeCount; i++) IntegrateSpringChain(_springPool[i], FixedSpringSubstepSec);
            }
        }

        private void IntegrateSpringChain(SpringChainSpec chain, float dt)
        {
            if (chain.Bones == null) return;
            foreach (string boneName in chain.Bones)
            {
                if (!_canonicalBoneMap.TryGetValue(boneName, out Transform tr)) continue;
                if (!_springs.TryGetValue(tr, out var last) || tr.localPosition != last.applied)
                    last.anchor = tr.localPosition;
                tr.localPosition = last.anchor;
                Vector3 next = last.curr + (last.curr - last.prev) * (1.0f - chain.Drag) + Vector3.down * (chain.GravityPower * dt * dt);
                Vector3 offset = Vector3.Lerp(next, Vector3.zero, Mathf.Clamp01(chain.Stiffness * dt));
                float span = tr.parent != null ? Vector3.Distance(tr.position, tr.parent.position) : 0f;
                float travel = Mathf.Max(span, Mathf.Max(chain.HitRadiusM, chain.GravityPower * dt * dt));
                offset = Vector3.ClampMagnitude(offset, travel);
                tr.position += offset;
                _springs[tr] = (last.curr, offset, last.anchor, tr.localPosition);
            }
        }
        private void OnDisable() => ResetDynamics();
        public void ResetDynamics()
        {
            _springAccumSec = 0.0f;
            foreach (var pair in _springs)
                if (pair.Key != null && pair.Key.localPosition == pair.Value.applied) pair.Key.localPosition = pair.Value.anchor;
            _springs.Clear();
        }

        private CombineInstance[] BuildCombineInstances(int lodLevel)
        {
            List<CombineInstance> list = new List<CombineInstance>(_equippedParts.Count);
            foreach (ModularPartDescriptor part in _equippedParts.Values)
            {
                Mesh chosen = ResolvePartMesh(part, lodLevel);
                if (chosen != null) list.Add(new CombineInstance { mesh = chosen, transform = Matrix4x4.identity });
            }
            return list.ToArray();
        }

        private Mesh ResolvePartMesh(ModularPartDescriptor part, int lodLevel)
        {
            if (part.SlotId.StartsWith("hair_", StringComparison.Ordinal))
            {
                if (_activeCutVariant == "crown_cut" && part.CrownCutHairMesh != null) return part.CrownCutHairMesh;
                if (_activeCutVariant == "low_cap" && part.LowCapHairMesh != null) return part.LowCapHairMesh;
                if (part.FullHairMesh != null) return part.FullHairMesh;
            }
            if (part.LodMeshes == null || part.LodMeshes.Length == 0) return null;
            return part.LodMeshes[Mathf.Clamp(lodLevel, 0, part.LodMeshes.Length - 1)];
        }
    }
}

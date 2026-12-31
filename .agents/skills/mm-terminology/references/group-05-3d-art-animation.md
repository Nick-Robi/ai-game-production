# Group 05: 3D Modeling, Art Styles & Animation

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **56**.

## Geometry & Topology

### Polycount
- **Plain English**: The total number of tiny flat geometric tiles stitched together to form a 3D object's shell—more tiles make curves smoother up close, while too many make the game slow down or overheat phones.
- **Aliases**: polygon count, tri budget, mesh density, model weight
- **Common Symptoms**: This 3D chair looks blocky and faceted around the armrests; The game lags whenever I put five characters in the same room; Why is this tiny teacup making my phone heat up?
- **Example Prompt**: Adjust how much geometric detail each model uses—spending extra smoothness on curves you see up close and trimming hidden flat surfaces—so characters look round without slowing down the frame rate.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Set tier-based triangle budgets per asset class (Hero character LOD0: 25k–65k tris desktop / 15k–30k mobile; Hero prop: 2k–12k tris; Background prop: 200–1,500 tris), enforce LOD0 -> LOD3 cascades (50% reduction per step), allocate silhouette polygons to curved contours rather than flat planes, and verify via blender-game-optimization + blender-asset-qa.
- **Tradeoff**: higher polycount improves silhouette fidelity at the expense of vertex shading, skinning cost, and VRAM.
- **Verification**: Rotate around the character up close and let me know if any curved edges still look angular.

### Triangles (Tris)
- **Plain English**: The three-sided building blocks that every graphics card actually draws on screen; even four-sided squares get split into two triangles before appearing in the game.
- **Aliases**: tris, tri count, triangulation, triangle mesh
- **Common Symptoms**: There is a weird diagonal crease popping across a flat chest plate when the character bends; Blender said 10,000 faces, why does Unity say 20,000?; The shading looks pinched along a sharp diagonal line
- **Example Prompt**: Lock how each flat surface splits before baking the surface detail so the engine draws the exact same smooth shading you see in the preview, with no surprise diagonal creases.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Measure all real-time budgets strictly in triangles (never mixed polygon counts); lock explicit triangulation before Cycles/Marmoset normal-map baking (Triangulate modifier with Keep Normals enabled in Blender 5.3) so DCC and game engine share identical diagonal splits and tangent bases; ban long skinny sliver triangles (aspect ratio > 10:1) that waste GPU 2×2 quad rasterization lanes.
- **Tradeoff**: True hardware rendering unit; locking triangulation before baking prevents diagonal shading mismatches between DCC and engine.
- **Verification**: Check the curved armor and cheeks under moving light—do those pinch lines disappear?

### Quads
- **Plain English**: Neat four-sided tiles arranged in clean rows and columns like graph paper wrapped around a sculpture, allowing characters' faces and limbs to bend smoothly without ugly creasing.
- **Aliases**: four-sided polygons, quad mesh, all-quad topology, quad-dominant
- **Common Symptoms**: The AI 3D model looks lumpy and messy when the character smiles or bends their arm; When we smooth the mesh, it gets pinched stars everywhere; I want the model clean enough to animate expressions cleanly
- **Example Prompt**: Rebuild the messy raw surface into clean, evenly flowing four-sided panels around the face and joints so expressions and bends stay smooth instead of crinkling.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Author or retopologize deforming characters, faces, and cloth in quad-dominant (>= 95% quads) grids using QRemeshify / QuadriFlow (or clean-room part retopo via scripts/character_retopo_pipeline.py), keeping poles (valence != 4) out of high-deformation creases (eyes, mouth, elbows, knees) so Catmull-Clark subdivision and linear-blend skinning bend predictably.
- **Tradeoff**: slightly higher triangle count than raw QEM decimation, dramatically cleaner animation deformation.
- **Verification**: Try a big smile and an elbow bend—does the skin fold naturally now?

### N-gons
- **Plain English**: Awkward surface patches with five or more corners that confuse game engines when splitting into triangles, causing sudden dark shading smudges or torn holes when a model bends.
- **Aliases**: ngons, multi-sided faces, 5+ sided polygons, non-quad faces
- **Common Symptoms**: There's a weird dark triangular smudge or broken shading across the flat tabletop after exporting; Part of the jacket turned inside-out or jagged when I moved the arm; Exporting broke the flat cut-out around the window frame
- **Example Prompt**: Clean up irregular multi-cornered patches on the model that were confusing the game engine's shading, replacing them with neat panels so flat surfaces and bends stay crisp.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Reject all N-gons (vertex_count > 4) on deforming meshes and non-planar hard-surface faces in blender-asset-qa (qa_check.py --profile game); allow planar N-gons strictly during non-destructive Booleans in DCC, then convert to clean quads/triangulated bevel fans before normal baking and .glb/.fbx export.
- **Tradeoff**: Speed up non-destructive hard-surface blockout, but unpredictable engine triangulation causes severe shading and deformation artifacts.
- **Verification**: Check the window cutout and coat hem from several angles—are those dark shading streaks gone?

### Edge Loops
- **Plain English**: Continuous rings of edges wrapped deliberately around eyes, mouths, elbows, and knees—like the stitched accordion ribs on a bendy straw—so joints fold cleanly without flattening like a crushed soda can.
- **Aliases**: deformation loops, support loops, concentric loops, joint loops, edge flow
- **Common Symptoms**: When the character bends their elbow or knee, the arm collapses flat like a kinked hose; Her eyelids poke through her eyeballs when she blinks; The mouth stretches into jagged polygons when talking
- **Example Prompt**: Add structured bending rings around the eyes, mouth, elbows, and knees so the joints hold their rounded thickness when flexed instead of pinching flat.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Enforce concentric facial loops (orbital eye rings, nasolabial fold loop, perioral lip rings) and minimum 3-loop fan/collapse joint spans across shoulders, elbows, wrists, hips, knees, and ankles (outer expansion quads + inner compression collapse loops), validated by extreme-pose ROM bend tests (120°+ shoulder, 135° knee/elbow) in character_artist + character_retopo_pipeline.py + modular_rom_audit.py.
- **Tradeoff**: Clean concentric joint and facial loops guarantee smooth animation folds, at the cost of deliberate manual or guided retopology.
- **Verification**: Watch the character blink and crouch—do the eyelids stay clean and the knees keep their shape?

### Topology
- **Plain English**: The invisible wire-frame blueprint underneath a 3D model's skin that decides how cleanly light glides over curves and how naturally a character moves.
- **Aliases**: mesh flow, polygon flow, wireframe structure, surface layout
- **Common Symptoms**: This downloaded or AI-generated character looks okay standing still, why can't we just use it directly in the game?; The surface has weird ripples and jagged lighting when the character moves; Clothing keeps tearing and poking through when the avatar walks
- **Example Prompt**: Inspect and reorganize the underlying structure of the 3D surface so light flows evenly across it and limbs can move without wrinkling or tearing.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Audit manifoldness (zero non-manifold edges, zero interior faces, zero zero-area faces, consistent outward winding), silhouette-aligned flow, pole placement (valence <= 5 outside crease zones), modular split-plane boundary ring matching (neck_seam_v1.json), and strict <= 4-bone skinning readiness via blender-asset-qa and character_retopo_guards.py.
- **Tradeoff**: Clean manifold quad flow enables crisp animation and baking, whereas raw sculpt/AI triangle soup breaks skinning and LODs.
- **Verification**: Spin the model under bright light and play the walk cycle—does the surface stay clean everywhere?

### Retopology
- **Plain English**: Tracing a lightweight, clean, game-ready outer shell over a super-heavy sculpted or AI-generated 3D model so it looks almost identical while running smoothly and animating cleanly.
- **Aliases**: retopo, game mesh rebuild, auto-retopo, quad remesh, decimation
- **Common Symptoms**: The AI 3D model looks great in the preview, but it's 500,000 polygons and crashes or freezes the game; Turn this detailed sculpt into a real playable game character; Make this AI prop lightweight without turning it into mush
- **Example Prompt**: Rebuild the heavy raw sculpt into a fast, game-ready version that keeps the exact same outline and details while cutting the geometric weight by over 90%.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Route per asset class via scripts/character_retopo_pipeline.py & global blender-retopology-uv: preserve face shell landmarks (model-first quad wrap, never blind full-head Shrinkwrap), run QRemeshify / QuadriFlow on structured body/garments, use QEM decimation (gltfpack -si or Blender Decimate) on non-deforming micro-accessories, enforce hard-edge preservation on architectural kits (forbidding blind all-smooth decimation that causes pillowy clay shading), and validate silhouette deviation (<= 1–2% Hausdorff/Chamfer error via calibration_diff_oracle.py).
- **Tradeoff**: Turns dense raw sculpts or AI meshes into fast animation-ready game assets, adding an explicit cleanup stage before UV and rigging.
- **Verification**: Put the before-and-after side by side—can you spot any lost silhouette shape?

### High-Poly to Low-Poly Baking
- **Plain English**: Photographing all the tiny carved grooves, stitches, wrinkles, and beveled edges from an ultra-detailed heavy sculpture onto flat "cheat sheet" paint maps wrapped around a fast lightweight model—giving you movie-level detail at real-time speed.
- **Aliases**: texture baking, normal baking, map baking, high-to-low transfer
- **Common Symptoms**: When we made the model lightweight, all the carved scrollwork, fabric folds, and stitches vanished!; How do AAA games make leather armor look super carved without lagging?; Bake the sculpted details onto the game mesh
- **Example Prompt**: Transfer all the fine carved folds, stitches, and subtle crevices from the ultra-detailed master sculpture onto lightweight surface maps so the fast in-game model looks just as rich under light.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Bake tangent-space Normal (16-bit PNG/EXR downsampled to BC5/BC7/ASTC, OpenGL +Y for Godot/Unity/Three.js vs DirectX -Y for UE5), Ambient Occlusion, Curvature, Thickness, Material ID, and Base Color maps in Blender 5.3 Cycles (blender-texture-baking) with 4–16 px dilation margin, >= 2x supersampling, synchronized MikkTSpace tangents, and ORM channel packing (R=AO, G=Roughness, B=Metallic, linear).
- **Tradeoff**: baking captures surface shading detail, not large silhouette depth.
- **Verification**: Move a light around the model up close—do the carved details catch highlights cleanly?

### Cage Mesh
- **Plain English**: An invisible puffed-up bubble wrapped snugly around a low-detail model during detail baking so the transfer camera captures every corner cleanly without seeing through to the opposite arm or splitting sharp edges.
- **Aliases**: bake cage, projection cage, ray extrusion envelope
- **Common Symptoms**: When we baked the character, the inner arm got weird smeared marks from the torso!; There are bright black gaps or torn seams along every sharp corner of the treasure chest; Part of the belt buckle bled onto the shirt underneath
- **Example Prompt**: Add a custom capture envelope and separate tight overlapping parts during detail baking so the arms, belts, and sharp box corners stopped bleeding onto each other.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Generate an explicit averaged-normal push cage (or per-part exploded bake + name-matched _high/_low groups) covering 100% of high-poly surface extrema without intersecting neighboring limbs/fingers, configured in blender-texture-baking (use_cage=True, custom cage_object, cage_extrusion=0.01–0.05 m), eliminating ray misses at hard-edge UV splits and cross-limb projection bleed.
- **Tradeoff**: Eliminates split-normal ray misses and skewed normal bakes on hard edges, requiring an extra envelope mesh matched to the low-poly.
- **Verification**: Inspect under the arms and along the sharp box edges—are those smeared artifacts completely gone?

### Vertex Normals
- **Plain English**: Invisible arrows at every corner of a 3D surface telling light which direction that spot is facing—editing them lets you make anime faces shade like clean hand-drawn illustrations or make simple beveled stone blocks catch crisp studio highlights.
- **Aliases**: custom normals, face-weighted normals, FWN, split normals, anime face normals, smoothed outline normals
- **Common Symptoms**: My anime character's nose and cheeks have ugly harsh triangular shadows when she turns her head; The flat walls of this stylized house look weirdly bulbous and pillowy; The dark outline around my cartoon character breaks apart at the corners
- **Example Prompt**: Tune how light reads across the surface angles—flattening the architectural walls so they stop looking pillowy and smoothing the character's face shading so shadows glide softly across the cheeks like an anime cel.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Apply three specialized normal techniques via blender-hardsurface-modeling, blender-stylized-npr, and scripts/outline_and_material_baker.py: (1) Face-Weighted Normals (WEIGHTED_NORMAL, keep_sharp=True) on beveled hard-surface/architecture so large flat faces never pillow; (2) Tilted-ellipsoid / Data-Transfer custom normals on stylized/anime faces to produce clean cel shadow shapes; (3) Welded smooth outline normals encoded in TEXCOORD_2 octahedral format or vertex color (bake_vrm_smooth_normals / encode_texcoord2_octahedral_outlines) so inverted-hull outlines never crack at hard seams.
- **Tradeoff**: Custom weighted or anime face normals create clean studio shading with fewer polygons, but break if re-imported with recalculate normals.
- **Verification**: Turn the light around the face and walls—does the shadow shape look clean and intentional?

### Smoothing Groups
- **Plain English**: A grouping rule that tells the engine which neighboring faces should blend together into one sleek curved surface (like a vase) and which should break into a crisp crease (like a cardboard box corner).
- **Aliases**: shade smooth, shade flat, auto smooth, smooth by angle
- **Common Symptoms**: Why does my round metal barrel look like a choppy disco ball?; Why does my crisp wooden crate look like a soft melted marshmallow?; When I brought the model into Unity/Unreal, all the crisp edges turned blurry
- **Example Prompt**: Group curved surfaces to blend smoothly and mark crisp corners to stay sharp so cylindrical shapes look silky while rectangular edges stay crisp.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Configure Blender 5.3 Smooth by Angle (30°–45°, default ~38° for architecture) + explicit sharp edge marks (edge.use_edge_sharp = True / sharp_edge attribute), export with Smoothing: Face (FBX) or explicit NORMAL attributes (glTF 2.0), and enforce mandatory UV island seam along every sharp/smoothing-group split so baked normal maps never produce black edge lines.
- **Tradeoff**: Controls crisp mechanical creases vs curved shading cheaply, but every hard edge duplicates vertices at GPU export.
- **Verification**: Look at the barrel sides versus the crate corners—do both catch light the way you expect?

### Hard vs. Soft Edges
- **Plain English**: Deciding whether a fold where two panels meet looks razor-crisp (hard edge, like folded metal) or seamlessly rounded (soft edge, like a smooth ceramic cup).
- **Aliases**: sharp edges, creased edges, smooth edges, edge split
- **Common Symptoms**: The sword blade edge looks blunt and muddy instead of crisp; There's a dark seam running down the middle of the character's arm where it should be smooth; Make the stone molding edges crisp while keeping the pillar shaft round
- **Example Prompt**: Sharpen the crisp creases on the trim and blades while smoothing out unintentional seams along rounded limbs, so edges look deliberate instead of muddy or cracked.
- **Owning Roles**: `character_artist`, `technical_artist`, `environment_artist`
- **Guidance**: Mark hard edges strictly at silhouette/material breaks (>= 38°–60° or deliberate crease lines), split UV islands with 4–8 px padding at every hard edge before normal baking, keep continuous organic limbs 100% soft-edged (zero unintentional split normals along mirror seams), and pair hard edges on hero props with 1–2 segment chamfer bevels + FWN to catch specular rim highlights.
- **Tradeoff**: vertex cost
- **Verification**: Inspect glancing highlights; Check the metal rim and the character's sleeves—does the contrast between crisp and smooth look right?

### Modular Kitbashing
- **Plain English**: Building a whole town, castle, or dungeon from a tidy set of interchangeable walls, roofs, windows, and beams that snap cleanly together on a grid like architectural LEGO bricks.
- **Aliases**: modular kit, snap kit, modular architecture, building blocks, Lego-style level kit
- **Common Symptoms**: I want to build a whole cozy village quickly without making 50 completely separate houses from scratch; The wall pieces leave tiny glowing cracks between rooms; Nothing snaps together cleanly—everything floats or overlaps weirdly
- **Example Prompt**: Build the buildings as a snap-together set of walls, roofs, corners, and windows with thick light-tight walls and align anchors, so we can assemble dozens of distinct buildings quickly with zero glowing gaps.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Enforce environment_artist + global blender-environment-kits metrics: 0.25 / 0.5 / 1 / 2 / 4 m grid increments, consistent floor-corner pivots ((0,0,0)), watertight >= 10–20 cm wall/floor thickness (zero single-sided planes that leak GI/shadows), 5.12–10.24 px/cm texel density, UCX_/-colonly simplified collision hulls, and kit normalization via scripts/asset_pipeline.py normalize-kit -> game/assets/kit_catalog.json.
- **Tradeoff**: Rapidly scales large worlds with low VRAM and instanced draw calls, but careless grid/seam discipline creates repetitive visible tiling.
- **Verification**: Walk down the street and peek inside a doorway—do all the joints sit flush?

### Trim Sheets
- **Plain English**: One shared "wallpaper sampler" texture packed with horizontal bands of wood beams, stone moldings, brass rivets, and plaster edges that dozens of walls, doors, and furniture pieces reuse to stay crisp without filling up memory.
- **Aliases**: trim texture, horizontal strip atlas, reusable detail strips
- **Common Symptoms**: Every building uses huge textures and the download size is getting gigantic; The wooden beams and stone trim look blurry up close compared to the hero props; Give all the village shops matching carved wood and brass accents
- **Example Prompt**: Create one shared master sheet of carved wood, stonework, and brass strips that all the shopfronts and trims draw from, making everything look cohesive and sharper up close while keeping memory usage tiny.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Author a 2048×2048 or 4096×4096 tileable-U trim sheet (Albedo [30–240 sRGB], Normal, linear ORM) in blender-texturing + environment_artist covering 80%+ of architectural details at uniform 5.12–10.24 px/cm texel density, map modular kit UV strips cleanly to strip bands (eliminating unique 4K bakes per wall), and combine with DBuffer/mesh decals to break repetition.
- **Tradeoff**: Dramatically cuts draw calls and texture memory across architecture, requiring upfront UV layout planning on every modular piece.
- **Verification**: Walk along the shop trims—do the moldings look crisp without obvious repeating lines?

### Hero Assets
- **Plain English**: The star objects players look at right up close—like a bespoke ornate makeup compact, a legendary sword, or a main character—that deserve extra geometric detail, unique hand-crafted textures, and close-up animation.
- **Aliases**: focal props, centerpiece models, showcase assets, key props
- **Common Symptoms**: This main item you hold right up to the camera looks as plain and low-res as a background crate; Spend extra care on the hero compact / centerpiece fountain—it's the star of the screen; Make sure the main item looks gorgeous in close-up screenshots
- **Example Prompt**: Upgrade this centerpiece item to Hero quality—doubling its close-up texture crispness, adding real rounded bevels on every catch-light edge, and crafting unique materials so it holds up right in front of the camera.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Allocate Hero tier budgets (10.24–20.48 px/cm texel density, dedicated 2K–4K unique baked PBR map set, beveled silhouette chamfers, 2k–15k tris for close-up hero prop / 30k–65k for hero character, full LOD0–LOD3 chain, articulated sub-parts/hinges), route through blender-asset-qa (qa_check.py --profile game) and Market-Calibrated Grading (scripts/grading_rubric.py >= 8.0/10 bar).
- **Tradeoff**: Focuses polygon, shader, and texture budgets where players look longest, requiring strict tier caps so background props stay lean.
- **Verification**: Inspect it at full zoom—does it feel worthy of being the star object?

### Props
- **Plain English**: The everyday objects that make a world feel lived-in—chairs, crates, teacups, street lamps, potted plants—built lightweight so you can scatter hundreds without slowing the game down.
- **Aliases**: set dressing, environment props, background objects, clutter, interactive props
- **Common Symptoms**: The room feels sterile and empty—fill it with lived-in salon/tavern clutter; Don't let background barrels and books tank the frame rate; I keep snagging my feet on decorative rugs and buckets
- **Example Prompt**: Populate the space with lightweight lived-in props sharing efficient textures so the room feels warm without hurting speed, and kept small decorative items out of your walking collision so you never trip on them.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Author lightweight props (150–1,500 tris static, shared trim/atlas materials for GPU instancing ISM/HISM/MultiMesh, 5.12 px/cm texel density, [30–240 sRGB] albedo), strip collision on micro-clutter or wrap interactive props in clean convex/box hulls (UCX_/-colonly) so player navigation (>= 1.2 m corridor clearance) never snags, and run scripts/grading_rubric.py audit-qa-json --domain 3d_prop_environment.
- **Tradeoff**: Populate living worlds efficiently when tightly budgeted and atlased, but unbudgeted hero-density clutter quickly wrecks frame rate.
- **Verification**: Walk around the room—does it feel cozy while staying effortless to navigate?

### Foliage Cards
- **Plain English**: Clusters of painted leaves placed on tiny bent flat sheets arranged around tree branches—creating lush, fluttering canopies at a fraction of the cost of modeling every single leaf in 3D.
- **Aliases**: leaf cards, alpha cards, branch cards, cutout foliage
- **Common Symptoms**: Looking at the forest tanks the FPS, especially when walking near bushes; The tree leaves look like flat square stickers sticking out of the branches; The bushes look harsh and jagged around the edges or have weird dark borders
- **Example Prompt**: Tightly trim the leaf clusters so the GPU isn't wasting time drawing invisible corners, blended their shading into a single soft canopy so they stop looking like flat paper stickers, and added gentle layered breeze motion.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Tightly trim foliage card polygons around opaque leaf silhouettes (>= 50% opaque pixel coverage, cutting empty alpha-quad overdraw), transfer spherical/canopy-outward custom vertex normals (Data Transfer) so individual planes shade as one lush volume rather than flat stickers, author bleed-padded albedo + alpha cutout / Alpha-to-Coverage + subsurface translucency mask, encode Pivot-Painter/vertex-color wind sway, and pair with LOD2+ hemi-octahedral 8-strip impostors (environment_artist + visual_pipeline.py audit-image --check-alpha-coverage).
- **Tradeoff**: overbright canopy
- **Verification**: Compare front and back lighting; Walk right up to the trees and view the forest skyline—do the leaves look fuller and run smoother?

### Spline Meshes
- **Plain English**: Smart 3D pieces (like cobblestone roads, wooden fences, garden hoses, or hanging lanterns) that automatically bend and stretch smoothly along a drawn curve so paths wind naturally across hills without choppy kinks.
- **Aliases**: curve meshes, path-deformed meshes, spline roads/fences/pipes/cables
- **Common Symptoms**: The winding cobblestone road looks jagged and broken at every turn; I want hanging garlands / stone walls / riverbanks that curve smoothly around the village; The fence stretches and looks squashed on tight corners
- **Example Prompt**: Turn the paths, fences, and hanging trim into smooth curve-following pieces that bend gracefully around corners without kinks or stretched stonework.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Author tileable end-capped base segments with evenly subdivided bend axis loops (>= 4–8 lengthwise segments) and world-scaled UV projection (preventing texture stretch on variable segment lengths), driven via Unity Splines (SplineInstantiate / SplineExtrude), Godot Path3D + CSGPolygon3D/custom PathFollow3D mesh baker, UE5 USplineMeshComponent, or Blender Geometry Nodes (Curve to Mesh / Deform Curves), generating simplified matching collision strips.
- **Tradeoff**: Generates curved roads, cables, and fences seamlessly along paths, at the cost of unique deformed geometry that limits simple instancing.
- **Verification**: Follow the curving lane around the bend—do the cobblestones and fence posts stay evenly proportioned?

### Procedural Mesh Generation
- **Plain English**: Teaching the computer a recipe of sliders (like height, width, roof slope, brick wear, or vine density) so it builds clean, varied 3D models automatically instead of hand-sculpting every single variation.
- **Aliases**: parametric 3D, Geometry Nodes, procedural assets, rule-based geometry, PCG meshes
- **Common Symptoms**: I want to tweak the balcony width, staircase steps, or fence length with sliders and have the 3D model update cleanly; All 20 houses and rock cliffs look copy-pasted—make varied versions automatically; Generate clean staircases/bridges/buildings from exact measurements
- **Example Prompt**: Build a recipe-driven generator for these structures so changing height, length, or style seed instantly creates clean new variations with matching texture scale and no stretching.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Author deterministic, seed-locked parametric generators in Blender 5.3 Geometry Nodes (blender-geometry-nodes / geometry-script), scripts/parametric_3d_dsl.py, or runtime engine mesh builders (Unity Mesh API, Godot ArrayMesh/SurfaceTool, UE5 Geometry Script / PCG, Three.js BufferGeometry), automatically maintaining UV texel density (5.12–10.24 px/cm), outward normals, watertight thickness, and baked static export for runtime zero-overhead rendering.
- **Tradeoff**: Builds infinite parametric geometry variations on demand, adding runtime CPU generation cost and harder hand-tuned UV authoring.
- **Verification**: Try three different seeds—do the buildings feel hand-crafted and naturally varied?

### Homeomorphic Hermite FFD Garment Sizing
- **Plain English**: A smooth 3D elastic cage shared identically by both the character body and every fitted garment so outfits resize naturally together without colliding—then pauses at zero frame cost once fitted.
- **Aliases**: homeomorphic hermite ffd, hermite ffd garment sizing, tricubic lattice garment sizing, paused ffd cloth fitting
- **Common Symptoms**: Changing body sliders makes clothes explode through skin or lags every frame; Tailored pleats flatten out when scaling outfits across body sizes
- **Example Prompt**: Resize the body and tailored garment panels through one shared homeomorphic Hermite FFD lattice and pause updates after fitting so pleats stay crisp at zero runtime cost.
- **Owning Roles**: `character_artist`, `technical_animator`
- **Guidance**: Deform body and mounted garment panels with one shared C1 tricubic Catmull-Rom/Hermite lattice (det J > 0) paired with an analytic dual-capsule ArmMask to protect sleeves, then switch the lattice to UpdateMode.Pause once settled (0.00 ms/frame).
- **Tradeoff**: Eliminates per-frame collision solvers and preserves baked pleats/UV0 grain at the cost of upfront lattice authoring per archetype.
- **Verification**: Sweep all body slider corners and confirm <= 0.1 mm layer-order preservation, 0% sleeve distortion, and 0.00 ms/frame after pause.

### Cubic Bezier Crescent Hair Cards
- **Plain English**: Stylized hair locks sculpted from clean 4-point curves with a thin crescent profile—curved in front, flat in back—tapering smoothly to a single sharp tip vertex for crisp silhouettes at a third of the triangle cost.
- **Aliases**: cubic bezier crescent hair, thin crescent hair ribbons, single tip vertex hair clump
- **Common Symptoms**: Stylized hair clumps look thick and chunky like udon noodles; Hair geometry uses way too many triangles and still looks blobby on silhouettes
- **Example Prompt**: Rebuild the bangs and side locks as thin crescent 4-point cubic Bezier clumps tapering to a single tip vertex so the silhouette reads razor-clean at low triangle count.
- **Owning Roles**: `character_artist`, `technical_artist`
- **Guidance**: Author ~20 independent 4-point cubic Bezier hair clumps extruded along Bishop frames with a thin convex-front/flat-back crescent cross-section tapering monotonically to tip_vertex_count == 1, using error-bounded mm/px LODs and linear non-albedo mask naming.
- **Tradeoff**: Requires clean numerical curve tooling while cutting hair triangles by ~60% and eliminating thick noodle-like bulk.
- **Verification**: Assert tip_vertex_count == 1 per clump, zero face clipping under head turns, and clean silhouette readability at target LOD distances.

## Art Styles

### Photorealistic
- **Plain English**: Making the game look like a real movie camera filmed real materials, skin, metal, and daylight—relying on physically accurate light bounce, fine surface imperfections, and realistic proportions.
- **Aliases**: realistic, PBR realism, live-action look, true-to-life
- **Common Symptoms**: Make it look like a real-life movie or a high-end next-gen console game; The surfaces look too plastic and toy-like—I want real weathered leather, skin pores, and natural sunlight
- **Example Prompt**: Calibrate the lighting, skin scatter, and fine surface textures against real-world material behavior so leather, glass, and daylight read like a film camera rather than plastic.
- **Owning Roles**: `art_director`, `technical_artist`, `character_artist`
- **Guidance**: Calibrate physically measured PBR albedo (30–240 sRGB, strict 50–243 charcoal-to-snow), GGX multi-scatter roughness, micro-detail normal maps, dual-lobe SSS skin, EV100 physical sky/sun units, AgX / ACES display transform, 10.24–20.48 px/cm hero texel density, and realistic human proportions (7.5–8 heads tall); benchmark in scripts/grading_rubric.py --domain realistic_3d_humanoid (GTA VI 10/10 anchor).
- **Tradeoff**: highest authoring, VRAM, and uncanny-valley risk.
- **Verification**: Inspect a close-up in both bright sun and shade—do the materials feel tactile and believable?

### Stylized PBR
- **Plain English**: Mixing expressive, simplified shapes and rich storybook colors with real-world lighting—so wooden tables feel warmly brushed and gold trim genuinely glints, without getting lost in messy photoreal clutter.
- **Aliases**: Pixar/Overwatch/Genshin-style PBR, semi-stylized, tactile stylized, hand-crafted PBR
- **Common Symptoms**: I want it to look like an animated feature film, Infinity Nikki, Overwatch, or Zelda: Breath of the Wild—not flat cartoons, but not gritty realism either; Keep the shapes clean and charming, but let silk, gold, and glass still sparkle naturally
- **Example Prompt**: Pair clean, readable stylized shapes with realistic surface sheen so matte plaster stays soft and cozy while silk, glass, and brass catch rich highlights.
- **Owning Roles**: `art_director`, `technical_artist`, `character_artist`
- **Guidance**: Lock bold big-medium-small silhouettes, simplified high-frequency detail, calibrated roughness contrast (broad matte clay/plaster 0.65–0.9 vs crisp satin/metallic focal accents 0.15–0.35), [30–240 sRGB] value-clamped OKLCH palette (art_director), sculpted stylized bevels (2–4× wider than realistic), subtle AO/curvature warm-tint shading, and stylized_3d_character grading anchor (Infinity Nikki / Genshin Impact 10/10).
- **Tradeoff**: Combines cohesive painterly appeal with consistent physical lighting across times of day, requiring disciplined value/roughness curation.
- **Verification**: Look at a character standing next to a storefront—do the shapes read cleanly while materials still feel touchable?

### Cel-Shaded
- **Plain English**: Stepping light and shadow into crisp, bold bands of color—often paired with ink outlines—so 3D characters and worlds look like a living anime or graphic novel in motion.
- **Aliases**: toon shaded, anime shading, comic shading, 2D-in-3D look, MToon, lilToon
- **Common Symptoms**: Make the 3D models look like a hand-drawn anime or comic book; The shadows look too soft and blurry—I want crisp cartoon shadow shapes and clean ink outlines; Give it a Genshin Impact / Guilty Gear / Wind Waker look
- **Example Prompt**: Switch the shading to crisp stepped anime bands with tinted shadows, custom smooth face shadows, and continuous ink outlines that stay clean as you zoom in and out.
- **Owning Roles**: `art_director`, `technical_artist`, `character_artist`
- **Guidance**: Deploy stepped/ramp toon shading (MToon / lilToon / custom URP/Godot/UE5 toon shader via blender-stylized-npr & technical_artist), SDF face shadow threshold maps + tilted-ellipsoid custom face normals (eliminating harsh nose triangles), hue-shifted warm/cool shadow tints (never grey-black multiplication), welded smooth-normal inverted-hull outlines (scripts/outline_and_material_baker.py, screen-space width clamped), and suppressed albedo micro-normal noise (0.0–0.15) to eliminate cel shadow acne.
- **Tradeoff**: Delivers iconic graphic readability and ageless visuals, but demands custom normal/ramp authoring rather than off-the-shelf PBR shaders.
- **Verification**: Rotate the camera around the character's face—do the shadow shapes stay bold and flattering?

### Low-Poly
- **Plain English**: Deliberately using visible, chunky, geometric facets and bold color palettes—like folded origami or sculpted paper craft—for an iconic, clean aesthetic that runs effortlessly on any device.
- **Aliases**: faceted 3D, minimalist low-poly, flat-shaded 3D, stylized low-poly
- **Common Symptoms**: I want that charming chunky paper-craft / faceted indie look like Monument Valley, A Short Hike, or Firewatch; Keep the models super simple and geometric, where the sharp facets are part of the charm
- **Example Prompt**: Keep every shape boldly faceted at a matching geometric scale and paint them using one unified color palette so the world reads like clean crafted dioramas and runs butter-smooth.
- **Owning Roles**: `art_director`, `technical_artist`, `character_artist`
- **Guidance**: Enforce deliberate low-frequency silhouette design (100–3,000 tris per prop/character), consistent facet scale across all assets (no accidental high-poly object breaking style cohesion), deliberate Shade Flat or hard-edged bevel planes with subtle vertex-color/gradient palette-atlas texturing (1 tiny 64×64 palette texture across many assets for ultra-low draw calls), paired with strong color-scripted lighting (art_director).
- **Tradeoff**: Extremely fast to render and author across mobile/web targets, relying heavily on strong silhouette, color, and lighting craft.
- **Verification**: Check a wide street view—does every object feel like it belongs to the same geometric world?

### PS1 / Retro Lo-Fi (Affine Texture Mapping, Vertex Jitter)
- **Plain English**: Recreating the moody, crunchy 1990s 3D console vibe where textures gently warp on tilted walls (Affine Texture Mapping), corners subtly snap and wobble on a coarse screen grid (Vertex Jitter), and pixels stay chunky and unfiltered.
- **Aliases**: PSX style, PlayStation 1 aesthetic, retro 3D, sub-concepts: Affine Texture Mapping, Vertex Jitter / vertex snapping
- **Common Symptoms**: Make it look like an eerie old PlayStation 1 horror or adventure game; The 3D looks too smooth and modern—I want that wobbly retro vertex snap, crunchy low-res textures, and colour banding
- **Example Prompt**: Apply the classic 1990s 3D look: chunky unfiltered textures, subtle retro corner snapping, vintage texture warping on angles, and atmospheric colour dithering—plus a comfort slider if the wobble ever feels too strong.
- **Owning Roles**: `art_director`, `technical_artist`, `character_artist`
- **Guidance**: Author an authentic retro shader + low-res render pipeline (technical_artist): (1) Vertex Jitter: snap clip-space vertices (xy / w) to a configurable virtual screen grid (320×240 or 480×270) in the vertex shader; (2) Affine Texture Mapping: pass noperspective / un-perspective-corrected UVs (uv * clip.w interpolated, divided in fragment or native noperspective qualifier) with subtle blending toggle for comfort; (3) Point-filtered 64×64–128×128 textures, Gouraud per-vertex lighting, 15-bit RGB555 Bayer dithering, and short linear distance fog; expose a Retro Jitter Comfort Toggle (0–100%) for ux_researcher motion comfort.
- **Tradeoff**: Instant nostalgic identity with minimal asset overhead, but excessive vertex jitter and affine warp can hurt readability or cause eye strain.
- **Verification**: Walk down the hallway—does it nail that nostalgic retro mood?

### Voxel Art
- **Plain English**: Building everything out of tiny colorful 3D cubes—like 3D pixel art or miniature LEGO dioramas—where every surface, tree, and character shares one crisp cubic grid.
- **Aliases**: 3D pixel art, blocky cubic art, MagicaVoxel style, volumetric blocks
- **Common Symptoms**: Make the world look like Minecraft, Crossy Road, Teardown, or a cozy MagicaVoxel diorama; Some blocks look bigger than others and break the miniature LEGO feel
- **Example Prompt**: Build the scene on one uniform 3D cube grid so every character and prop matches the exact same miniature block size, while invisibly merging flat areas under the hood so it renders fast.
- **Owning Roles**: `art_director`, `technical_artist`, `character_artist`
- **Guidance**: Lock one global Voxels Per Meter (VPM) grid across characters, props, and terrain (zero mixed voxel scales — "3D mixels"), run greedy meshing (merging coplanar same-color faces to cut triangle counts by 60–85%), bake crisp per-voxel ambient occlusion into vertex colors, align shadows to eliminate voxel shadow acne, and validate export via blender-game-optimization + visual_pipeline.py.
- **Tradeoff**: Enables destructible worlds and crisp geometric charm, but naive unmerged voxel meshes explode triangle counts without greedy meshing.
- **Verification**: Inspect a character next to a tree—do all the cubes feel consistently scaled?

### Pixel Art (Sub-pixel animation, Pixel-perfect scaling)
- **Plain English**: Hand-crafted 2D art where every single colored square dot is placed deliberately—Pixel-perfect scaling keeps every dot razor-sharp and equal-sized on any monitor, while Sub-pixel animation gently shifts colors between adjacent dots to create silky breathing or fabric sway without jumping a full clunky pixel.
- **Aliases**: retro 2D, sprite art, sub-concepts: Sub-pixel animation, Pixel-perfect scaling, mixel-free
- **Common Symptoms**: My pixel art looks blurry, shimmering, or stretched unevenly when the camera moves; The character's pixels are tinier than the background pixels—it looks cheap; The idle breathing animation looks too jittery when shifting whole pixels
- **Example Prompt**: Lock every sprite and tile to one exact pixel size with crisp integer scaling so nothing blurs or shimmers as the camera scrolls, and smoothed the idle breathing by softly shifting edge tones between neighboring pixels.
- **Owning Roles**: `2d_art_animation_specialist`, `art_director`
- **Guidance**: Route to 2d_art_animation_specialist + global configure-2d-pixel-perfect (Unity PixelPerfectCamera / Godot integer viewport scaling canvas_items or viewport mode + nearest-neighbor filtering): lock global PPU (e.g., 16/24/32 px/unit), enforce integer zoom scaling and camera/sprite pixel snapping (Pixel-perfect scaling), forbid rotated/scaled sprites that create mixels, author Sub-pixel animation via value-shifting anti-aliased edge pixels in Aseprite/Pixelorama, add 2–4 px atlas border extrusion, and gate via python scripts/visual_pipeline.py audit-sprite <sheet.png> --pixel-scale <S> --max-colors <N>.
- **Tradeoff**: Timeless readability on integer grids, but mixing mismatched pixel densities or non-integer camera motion causes ugly shimmer.
- **Verification**: Walk diagonally across the map—do all pixels stay crisp and evenly sized?

### Painterly / Hand-Painted
- **Plain English**: Surfacing 3D models so they look brushed by an illustrator's hand—showing visible paint strokes, warm shadows, and soft color shifts instead of sterile computer gradients.
- **Aliases**: brushstroke style, storybook painted, Arcane / Disco Elysium / World of Warcraft style, gouache / watercolor 3D
- **Common Symptoms**: I want the game to feel like stepping inside a storybook watercolor or oil painting; The textures look too smooth and digital—add visible handcrafted brushstrokes and painted warmth
- **Example Prompt**: Add directional hand-painted brushstroke texture and warm-to-cool color richness across the surfaces so models read like storybook illustrations rather than smooth plastic.
- **Owning Roles**: `art_director`, `technical_artist`, `character_artist`
- **Guidance**: Combine deliberate brushstroke-directional albedo painting (art_director OKLCH master palette, [30–240 sRGB] clamped, hue-shifted shadow/highlight gradients baked subtly into base color without violating dynamic relighting), low-frequency sculpted bevels, optional directional Kuwahara/brushstroke post-filter or normal-guided painterly specular breakup (glsl-shader-toolkit / technical_artist), and consistent brush-stroke density (px/cm) across characters and world props.
- **Tradeoff**: Rich artistic signature with minimal shader cost, but baked lighting cues limit dramatic dynamic time-of-day shifts.
- **Verification**: View a wide courtyard and a close-up doorway—does the brushstroke scale feel cohesive?

### Isometric 2.5D
- **Plain English**: A slanted miniature-tabletop look where flat hand-drawn art and 3D depth work together—giving you the charm of 2D illustrations with real shadows, stairs, and layered height.
- **Aliases**: 2.5D diorama, HD-2D, tilted tactical 2.5D, 2D sprites in 3D world / 3D dimetric diorama
- **Common Symptoms**: I want it to look like Hades, Octopath Traveler (HD-2D), or Tunic—that angled miniature world feel; My 2D characters keep disappearing behind walls or floating above stairs in the angled view
- **Example Prompt**: Set up the angled miniature world so characters, stairs, and walls layer cleanly in depth with grounded shadows and crisp angled proportions.
- **Owning Roles**: `2d_art_animation_specialist`, `art_director`
- **Guidance**: Lock orthographic or narrow-FOV (20°–30°) tilted camera (~30°–45° elevation, 45° yaw; dimetric 2:1 pixel ratio for pixel art), configure Y-sorting / depth-tested sprite cards with shadow-casting proxy geometry (or full 3D models styled to match 2.5D proportions: 1.5×–2× exaggerated heads/shoulders and feet-dark-to-head-bright value gradient), and align 2D/3D tile collision grids strictly to isometric axes (2d_art_animation_specialist + level_designer).
- **Tradeoff**: Gives crisp diorama clarity and tactical readability, but requires careful depth-sorting and occlusion cutouts behind tall walls.
- **Verification**: Walk behind a house and climb the stairs—does the character layer properly behind roofs and stay planted on steps?

### Claymation / Stop-Motion
- **Plain English**: Giving a 3D game the tactile charm of miniature hand-sculpted clay puppets filmed frame by frame—combining subtle thumbprint/clay texture with snappy, deliberately stepped motion (12 or 8 poses per second instead of silky 60 FPS motion).
- **Aliases**: stepped frame animation, animated on twos/threes, Spider-Verse stepped motion, sculpted clay aesthetic
- **Common Symptoms**: Make it look and move like Wallace & Gromit, The Midnight Walk, or Into the Spider-Verse; The animation looks too slippery and CGI-smooth—make the characters move with snappy stop-motion charm without making the camera feel laggy
- **Example Prompt**: Step the character poses to a crisp handmade stop-motion rhythm and add tactile clay surface detail while keeping the camera and movement controls silky smooth at 60 FPS so it never feels laggy.
- **Owning Roles**: `art_director`, `technical_artist`, `character_artist`
- **Guidance**: Decouple character animation evaluation rate (12–15 fps, stepped/constant curve quantization) from smooth 60/120 fps camera and player physics simulation (so controls stay ultra-responsive and motion-comfort safe while characters read as handcrafted stop-motion!). Pair with tactile clay micro-roughness/fingerprint normal maps (0.55–0.85 roughness), warm miniature shallow DoF, and quantized silhouette morphs (gameplay_animator + technical_artist).
- **Tradeoff**: Distinctive tactile charm via stepped animation frames, but low frame rates on camera or movement controls can feel unresponsive.
- **Verification**: Run and jump around—does it feel snappy to control while moving like a stop-motion film?

## Rigging & Animation

### Skeletal Mesh
- **Plain English**: A flexible 3D character or creature model attached to an internal moving skeleton so its arms, legs, cloth, and face can bend and perform animations—unlike a rigid statue.
- **Aliases**: skinned mesh, rigged model, animated character mesh
- **Common Symptoms**: My character imported as a stiff statue that won't animate!; Why can't I swap this prop into the character slot?; Turn this static 3D model into a movable, playable character
- **Example Prompt**: Convert the static statue into a fully flexible animated character mesh bound to a clean internal skeleton, ready to walk, emote, and wear outfits.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Convert static mesh to manifold 30°–45° A-pose bind mesh at identity world (0,0,0) TRS (1 unit = 1 m), bind clean DEF- skeleton (<= 4 bone weights/vertex, normalized |sum - 1.0| <= 2e-3, <= 256 bones/section), export glTF 2.0 .glb (or .fbx for Unity Humanoid muscle-space retargeting), and pass python scripts/rig_pipeline.py validate <char.glb> --max-influences 4 --deform-only.
- **Tradeoff**: Enables expressive real-time character animation, at higher per-vertex GPU skinning, bone-matrix, and draw-call cost than static meshes.
- **Verification**: Play the idle and walk animations—do all limbs move cleanly without any frozen parts?

### Armature / Rig
- **Plain English**: The hidden puppet strings and steering handles built inside a 3D character so animators (or automated tools) can pose hands, hips, eyes, and smiles easily without dragging hundreds of tiny pieces one by one.
- **Aliases**: rig, control rig, skeleton rig, puppet rig, Rigify, mGear
- **Common Symptoms**: Set up the character so we can animate them easily; Why are there weird green floating circles and extra helper bones showing up in the game engine?; Rig this new monster / villager so it can move
- **Example Prompt**: Build a clean internal puppet setup for animation and keep only the lean movement skeleton in the final game file so nothing extra bloats or breaks the engine.
- **Owning Roles**: `technical_animator`, `character_artist`, `game_programmer`, `gameplay_animator`
- **Guidance**: Strictly separate animator-facing Control Rig (Rigify / CloudRig / mGear / UE5 Modular Control Rig with CTRL-/MCH-/ORG- layers) from the lean Game Export Deform Skeleton (DEF-); use MIT SkinTokens/UniRig (Option 1) for rapid humanoid starting rigs and manual bpy Control Rigs for non-humanoids/heroes; enforce --deform-only export stripping all CTRL-/MCH-/Pole-* bones verified by scripts/rig_pipeline.py validate.
- **Tradeoff**: bone and morph cost
- **Verification**: Import in engine and check idle run turn and jump under player control; Test a few poses and inspect the character in-game—is everything moving cleanly with no stray artifacts?

### Bones & Joints
- **Plain English**: The rigid internal rods and hinge points (hips, spine, shoulders, elbows, fingers, jaw) placed right where a body actually bends so limbs rotate naturally like real anatomy instead of bending in the middle of the forearm.
- **Aliases**: skeleton hierarchy, joint pivots, deform bones, twist bones, leaf sockets
- **Common Symptoms**: When she raises her arm, her shoulder bends from the middle of her chest instead of her shoulder socket; When he twists his wrist, the forearm collapses like a twisted candy wrapper; Where do I attach a handheld brush or sword so it follows the hand?
- **Example Prompt**: Reposition the internal hinge joints right into the true shoulder, elbow, and hip sockets, added smooth forearm twist helpers to stop candy-wrapper pinching, and place a clean hand attachment slot for held tools.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Place anatomical pivot landmarks (pelvis/hips under (0,0,0) unscaled root), orient clean local rotation axes (zero negative-determinant flips, zero parent non-uniform scale shear), add parallel sibling twist helpers (upperarm_twist_01_l, forearm_twist_01_l splitting axial roll < 45°–60°), author unskinned attachment sockets (weapon_r, hand_tool_r), prune leaf finger/face bones across LOD2–LOD3, and verify canonical 56-bone mapping (scripts/skeleton_canonical_56.py + scripts/rig_pipeline.py inspect).
- **Tradeoff**: More bones enable nuanced fingers, cloth, and faces, at higher CPU pose evaluation and GPU skinning palette cost (cap mobile rigs).
- **Verification**: Watch the arm raise and wrist twist—does it pivot naturally now?

### Skinning / Weight Painting
- **Plain English**: Painting how strongly each patch of skin or fabric follows each bone—like choosing how much a sleeve stretches with the shoulder versus the chest—so limbs bend smoothly without spikes shooting across the screen.
- **Aliases**: skin weights, vertex weights, LBS, DQS, RBF-PSD, weight transfer
- **Common Symptoms**: When the character lifts their leg, part of the skirt or other leg stretches across like melted taffy!; A spiky triangle explodes out of the armpit when raising arms; The belt warps and squishes weirdly when the character twists
- **Example Prompt**: Smooth out how each section of fabric and skin follows the nearest joints—removing stray cross-leg pulls and locking rigid buckles to move solidly—so extreme poses stay clean with zero stretching spikes.
- **Owning Roles**: `technical_animator`, `character_artist`, `game_programmer`, `gameplay_animator`
- **Guidance**: Enforce normalized <= 4-bone LBS (|sum - 1.0| <= 2e-3, best_four_qp reduction in scripts/character_studio/rig_solvers.py), lock identical JOINTS_0/WEIGHTS_0 across modular split-plane rings (neck/wrist/waist/ankle), use 100% rigid single-bone weighting on metal buckles/buttons/glasses so rigid accessories never stretch, add swing-only geodesic RBF-PSD correctives on hero shoulders/hips, and torture-test with calisthenics ROM clips (modular_rom_audit.py + rig_pipeline.py validate --max-influences 4).
- **Tradeoff**: bone and morph cost
- **Verification**: Import in engine and check idle run turn and jump under player control; Test a high kick and raised arms—does every garment bend cleanly?

### Forward Kinematics (FK)
- **Plain English**: Posing a limb from the root outward—rotating the shoulder, then the elbow, then the wrist—which naturally creates smooth, graceful swinging arcs like waving hello or swinging a sword.
- **Aliases**: FK, FK chains, parent-to-child posing, arc posing
- **Common Symptoms**: The character's arm swings look stiff and mechanical instead of sweeping in a graceful arc; When waving or swinging a brush, the hand takes a straight robotic line instead of a natural curved swing
- **Example Prompt**: Switch the free-moving arm gestures to follow natural shoulder-to-wrist swinging arcs instead of straight-line pulls, giving waves and swings much more graceful flow.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Default arms, tails, capes, and spine chains to FK for free-space sweeping arcs (walk arm swings, gestures, attacks), providing seamless FK/IK switch controls with space matching in blender-character-rigging / Control Rigs so animators use FK for arcs and switch to IK only when hands/feet must plant on a world surface.
- **Tradeoff**: Produces natural swinging arcs for arms and tails cheaply, but cannot easily lock hands or feet onto uneven world surfaces.
- **Verification**: Watch the idle gesture and tool flourish—does the arm sweep feel organic?

### Inverse Kinematics (IK)
- **Plain English**: Placing a hand or foot exactly where it needs to touch—like gripping a doorknob or planting a boot on a stair—and letting the computer automatically bend the elbow or knee to reach it naturally.
- **Aliases**: IK solver, Two-Bone IK, FABRIK, CCDIK, PBIK, goal-driven posing
- **Common Symptoms**: Her hand floats two inches away from the steering wheel / doorknob / makeup brush; When two characters hold hands or interact with a counter, their wrists miss completely; Make the character reach naturally toward whatever object they're picking up
- **Example Prompt**: Hook up automatic reach solving so the character's hands and elbows bend naturally to lock right onto surfaces and held items without floating or clipping.
- **Owning Roles**: `technical_animator`, `character_artist`, `gameplay_animator`
- **Guidance**: Configure ordered post-animation runtime IK on worker threads (technical_animator): TwoBoneIK (~0.08 µs/limb) with explicit pole-vector knee/elbow hints (preventing backward hyperextension pops) and smooth stretch/soft-lock falloff (0.95–0.99 limb length), escalating to FABRIK / PBIK for multi-bone spines/tentacles (LOD0–LOD1 gated; pruned at LOD2+).
- **Tradeoff**: knee pops
- **Verification**: Replay stairs and slopes and measure stance drift and penetration; Try picking up an item on a tall shelf and a low table—does the hand land cleanly on target?

### Foot IK
- **Plain English**: Making a character's boots actually feel the ground—adjusting knees, ankles, and hip height automatically so one foot rests flat on an upper stair while the other stays planted below, with zero ice-skating or floating.
- **Aliases**: foot planting, foot locking, ground adaptation, stair IK, slope IK
- **Common Symptoms**: My character's feet float in midair on stairs and slopes; Their boots sink half-way through the cobblestones on hills; The character looks like they're moonwalking or ice-skating while turning
- **Example Prompt**: Add automatic ground sensing to both feet and hips so each boot plants solidly on stairs and sloped cobbles instead of hovering or sinking into the floor.
- **Owning Roles**: `technical_animator`, `character_artist`, `gameplay_animator`
- **Guidance**: Execute spherecast ground probes per foot bone (<= 45° walkable slope clamp), lower pelvis Z-offset to the lowest grounded foot (preventing over-extended floating legs), align ankle pitch/roll to surface normal, lock stance-phase world foot position via TwoBoneIK (<= 1 cm contact-phase foot-slide tolerance), and validate on Metric Gym stairs/ramps (gameplay_animator + technical_animator).
- **Tradeoff**: knee pops
- **Verification**: Replay stairs and slopes and measure stance drift and penetration; Walk slowly up the steps and stop sideways on a hill—do both feet stay firmly planted?

### Look-At IK
- **Plain English**: Making a character's eyes, head, and upper shoulders subtly turn to follow whoever is speaking, an interesting object, or the player's camera—making NPCs feel genuinely alive and aware of you.
- **Aliases**: head tracking, eye tracking, aim offset, gaze IK, spine look-at
- **Common Symptoms**: The villagers stare dead-eyed straight ahead even when I walk right up and talk to them!; Make the customer's eyes and head naturally follow the makeup mirror or look at me; When I walk behind the NPC, their neck twists around backward like an owl!
- **Example Prompt**: Give characters natural eye-and-head tracking so their gaze leads gently toward you or objects of interest—and smoothly looks back ahead if you walk behind them so their neck never twists unnaturally.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Run eye-lead + damped head + partial chest weighted distribution (eyes 100% fast saccade -> head 60% damped -> upper spine 25%), strictly clamp anatomical yaw/pitch limits (head yaw ±55°..65°, pitch ±30°, eyes ±25°) with smooth blend-out deadzone behind the character (> 110° returns smoothly to forward rest—zero owl-neck twists), executing first in the ordered IK stack (Unity Animation Rigging MultiAimConstraint, Godot AimModifier3D, UE5 AimOffset / LookAt).
- **Tradeoff**: Makes characters feel alive and attentive automatically, requiring strict angle limits and eye-first damping to avoid eerie neck twisting.
- **Verification**: Walk in a circle around a villager—do they feel attentive and natural?

### Blend Shapes / Morph Targets
- **Plain English**: Pre-sculpted snapshots of a face or body—like "blink", "wide smile", "raised brow", or "saying O"—that the game can mix together smoothly like paint sliders for rich expressions, lip-syncing, and body customization.
- **Aliases**: shape keys, blendshapes, facial morphs, ARKit 52, FACS, visemes
- **Common Symptoms**: My character's face is frozen like a mannequin when talking or reacting; Her mouth doesn't match the voice acting; I want players to adjust nose shape / cheek fullness / expressions smoothly
- **Example Prompt**: Add a full library of mixable facial expressions—blinks, eyebrows, smiles, and speech mouth shapes—timed slightly ahead of spoken words so dialogue and emotions read naturally up close.
- **Owning Roles**: `technical_animator`, `character_artist`, `game_programmer`, `gameplay_animator`
- **Guidance**: Author standardized Apple ARKit 52 / Ekman FACS facial shapes (zero-delta strip tolerance 15–150 µm, preserving 0.000 mm brow drift during pure blinks), wire viseme playback (Audio2Face-3D / Rhubarb within ITU-R BT.1359-1 +45 ms to -125 ms, biased 40–60 ms ahead of acoustic peaks), lock Blender 5.3 Slotted Actions (strip.action_slot) so shape-key tracks never split into .001 clips, prune facial morphs at LOD2+, and verify via scripts/rig_pipeline.py validate + scripts/voice_audio_pipeline.py audit-viseme.
- **Tradeoff**: bone and morph cost
- **Verification**: Import in engine and check idle run turn and jump under player control; Watch a dialogue scene up close—do the eyes blink cleanly and do the lips match the voice?

### Animation State Machine
- **Plain English**: The traffic-control map that decides which animation plays right now—idle, walking, jumping, sitting, talking—and how cleanly one movement switches into the next when you press a button.
- **Aliases**: AnimGraph, Animator Controller, AnimationTree StateMachine, state graph
- **Common Symptoms**: My character gets stuck looping the jump pose after landing on the ground!; Switching from running to talking snaps abruptly in one ugly frame; He finishes his whole 2-second wave before letting me walk away
- **Example Prompt**: Organize all the character actions into clean transition rules with smooth blends and instant movement interrupts so the character never gets stuck in a pose or feels locked out of your controls.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Architect hierarchical state graphs with explicit entry/exit conditions, frame-1 pose break (<= 16–33 ms acknowledgment), priority interrupt transitions (movement/dodge cancels recovery), Inertialization or 0.10–0.20 s crossfades (never 0 s hard snaps except deliberate stepped hit-frames), and guaranteed terminal return-to-idle convergence verified by rapid input-spam tests (gameplay_animator + engine_qa_pipeline.py verify-replay).
- **Tradeoff**: Provides explicit predictable state transitions for combat and movement, but flat graphs become spaghetti without sub-states or blend trees.
- **Verification**: Rapidly switch between walking, jumping, and emoting—does every switch feel seamless?

### Blend Tree / Blend Space
- **Plain English**: A smooth dimmer dial that automatically mixes animations together based on speed or steering—gradually shifting from a gentle stroll to a brisk jog to a leaning sprint as you push the stick farther.
- **Aliases**: 1D/2D blend space, locomotion blend, parametric blending
- **Common Symptoms**: The character snaps abruptly between walking and full-speed sprinting with nothing in between; Strafing diagonally looks awkward and stiff; Make leaning into sharp turns look natural as speed changes
- **Example Prompt**: Replace the abrupt walk-to-run switch with a smooth speed and turn mixer with synced footsteps, so easing the stick gently glides from a stroll to a leaning sprint.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Build synchronized 1D (speed) or 2D (velocity_x, velocity_y / speed × lean_angle) blend spaces with foot-phase sync markers (aligning left/right heel-strikes across walk/jog/run clips so blended feet never tangle or stutter), matching clip speeds to capsule movement speeds (0 foot-slide drift).
- **Tradeoff**: Smoothly interpolates walk/run/strafe speed and direction without extra states, but mismatched foot phases cause awkward stride blending.
- **Verification**: Slowly push the movement stick from tiny tilts to full speed—do the footsteps blend smoothly without tangling?

### Additive Animation
- **Plain English**: Layering a small extra motion on top of whatever the character is already doing—like subtle breathing, leaning uphill, or flinching when bumped—without interrupting their walk or having to animate 50 separate combinations.
- **Aliases**: additive layer, pose delta, flinch overlay, breathing overlay
- **Common Symptoms**: When my character gets lightly bumped or drinks a potion, they freeze completely instead of reacting while walking; The idle stance feels robotic—add subtle chest breathing and weight shift on top of everything; Make the character lean forward slightly when running uphill
- **Example Prompt**: Layer subtle reactive motion—like breathing, slight leaning, and bump flinches—right on top of existing animations so characters stay expressive without stopping what they're doing.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Compute pose deltas relative to a locked reference/base frame (local space for limbs, mesh space for aim/look offsets) and apply as weighted additive nodes in the AnimGraph / Animator / AnimationTree, clamping combined additive weights (<= 1.0) so stacked flinches never over-rotate joints past anatomical bounds.
- **Tradeoff**: Layers breathing, hit flinches, and aim offsets over any base pose cheaply, but stacking unmanaged additives can push joints past limits.
- **Verification**: Walk around while triggering a small reaction—do the legs keep striding smoothly while the upper body reacts?

### Layered Animation / Avatar Masks
- **Plain English**: Splitting the body into independent zones—like letting the legs keep running while the upper body waves, holds an umbrella, or drinks tea—so actions mix naturally.
- **Aliases**: upper-body mask, bone mask, partial-body blending, Layered Blend Per Bone
- **Common Symptoms**: I want the character to wave / hold a lantern / check their compact while walking!; Right now, playing the drinking animation makes their legs glide stiffly across the floor
- **Example Prompt**: Separate upper-body gestures from leg movement with a gentle waist transition, so your character can carry items, wave, or react while walking naturally.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Define explicit bone masks (upper_body from spine_01 upward, right_arm_only, head_face_only) with gradual spine feather weights (spine_01: 0.35, spine_02: 0.7, spine_03: 1.0) so torso twist transitions naturally between lower-body locomotion and upper-body action clips (Unity AvatarMask, Godot AnimationNodeBlend2 filters, UE5 Layered Blend Per Bone).
- **Tradeoff**: Lets characters reload, wave, or hold items while walking freely, requiring careful spine weighting so upper and lower body stay cohesive.
- **Verification**: Trigger a wave mid-walk—do the legs keep stepping cleanly while the arm waves?

### Root Motion vs. In-Place Animation
- **Plain English**: Choosing who drives the character's position: Root Motion lets the character's actual animated footsteps pull them forward (super weighty, zero foot-skating), while In-Place animates them like running on a treadmill while your game controls push them directly (ultra-snappy arcade responsiveness).
- **Aliases**: root motion, in-place clip, animation-driven movement, capsule-driven movement
- **Common Symptoms**: The character's feet slide on the floor like they're on a treadmill that's moving at the wrong speed; My character feels heavy and slow to turn when I flick the stick—I want instant snappy arcade control; During a lunge/dodge/vault, the character snaps back to where they started when the animation finishes!
- **Example Prompt**: Match movement speed directly to the character's stride for snappy everyday walking while using animation-driven motion for lunges and climbs so feet stay planted with no sliding or teleporting back.
- **Owning Roles**: `gameplay_animator`, `technical_animator`, `game_programmer`
- **Guidance**: Choose explicitly per verb (gameplay_animator + game_programmer): use In-Place + Stride Warping / Speed-Matched Blend Trees for responsive arcade/cozy exploration controls (<= 50 ms reversal) and Root Motion (with ground-projected root bone delta reconciled against collision capsule + wall-slide clamping) for weighty lunges, climbs, vaults, and seated transitions; verify zero snap-back and <= 1 cm foot-slide drift.
- **Tradeoff**: network drift
- **Verification**: Compare root and capsule distance; Try quick direction changes and a step-up—do controls feel crisp with zero foot-skating?

### Motion Matching
- **Plain English**: Instead of hand-wiring dozens of rigid animation transitions, the game searches a library of real movement clips every split-second and automatically picks the exact footstep, pivot, or stop that matches where you're steering next—delivering ultra-fluid AAA movement.
- **Aliases**: Pose Search, trajectory matching, next-gen locomotion
- **Common Symptoms**: Turning around 180 degrees or starting and stopping looks stiff and jerky compared to big-budget games like The Last of Us or Spider-Man; I want super fluid, natural footwork no matter which direction the player weaves
- **Example Prompt**: Upgrade locomotion to continuously pick the best matching real footstep and turn from our movement library as you steer, smoothing every start, pivot, and sudden stop.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Deploy Pose Search + Chooser Tables (UE 5.8/5.9) or runtime Motion Matching search database (Unity / custom C++) indexing 0.2–0.6 s past/future capsule trajectory + foot/pelvis velocities paired with Inertialization (0.15–0.25 s) blending and ACL (0.01 cm) compression to control RAM footprint.
- **Tradeoff**: requires dense, consistent coverage of starts/stops/pivots/arcs and larger animation memory than a lean Blend Tree.
- **Verification**: Measure transition discontinuity; Weave in tight figure-eights and slam to a stop—does the footwork stay fluid without snapping?

### Procedural Animation
- **Plain English**: Generating parts of a character's or creature's motion live with smart math instead of pre-recording every frame—like a character naturally banking into turns, spider legs stepping over bumpy rocks, or a lantern swaying when you sprint.
- **Aliases**: runtime posing, math-driven animation, dynamic secondary tilt, procedural walk/sway
- **Common Symptoms**: The character stays bolt-upright when sprinting around tight corners—make them lean into turns; This multi-legged creature / robot / floating companion needs to react naturally to uneven rocks without hand-animating 100 clips
- **Example Prompt**: Add live physics-inspired leaning and subtle reactive motion that responds automatically to your turning speed and terrain bumps without stiff canned loops.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Layer constrained procedural modifiers after keyframe evaluation using spring-damper math (2nd-order dynamics / critically damped springs, dt-independent): banking lean proportional to angular velocity, breathing sine harmonics, dynamic hand/foot step targets, bounded by angular velocity limits (LimitAngularVelocityModifier3D) and ResetDynamics on teleports.
- **Tradeoff**: runtime solver CPU budget and tuning risk of unnatural floaty wobbles if under-damped.
- **Verification**: Inspect extreme terrain poses; Sprint in circles and stop suddenly—does the lean feel weighty and alive?

### Ragdoll Physics
- **Plain English**: Turning a character's rigid skeleton into a floppy, gravity-driven puppet when knocked down—or using an Active Ragdoll where the character still tries to keep their balance while reacting physically to bumps and falls.
- **Aliases**: ragdoll, active ragdoll, physics puppet, physical animation, physics ragdoll
- **Common Symptoms**: When enemies get knocked out on stairs, they float horizontally off the edge instead of tumbling down realistically; When the character gets back up from a fall, they flash into a weird T-pose for a split second!; Their limbs twist backward like rubber noodles when ragdolled
- **Example Prompt**: Give knockdowns realistic jointed weight with natural elbow and knee limits so characters tumble cleanly down stairs without twisting backward, and smoothed their get-up transition so there is never a glitchy T-pose flash.
- **Owning Roles**: `technical_animator`, `game_programmer`, `character_artist`
- **Guidance**: Configure anatomically clamped PhysicsAsset / CharacterJoint / PhysicalBoneSimulator3D angular swing/twist limits (0 inverted knees/elbows), use Active Ragdoll PD motors (spine_01+) for physical hit-reacts, and implement the mandatory 5-step Pose-Snapshot + Inertialization (0.20–0.35 s) recovery pipeline (capsule XY/Z sync -> supine/prone heading check -> SavePoseSnapshot before physics disable -> same-tick reattach + ResetDynamics -> get-up clip) tested on 35° slopes and corners.
- **Tradeoff**: unstable joints
- **Verification**: Replay falls and recovery; Test a knockdown on stairs and corners—does the fall and recovery look clean?

### Secondary Motion (Cloth, Hair, Jiggle/Spring Bones)
- **Plain English**: The lively trailing sway of skirts, ponytails, ribbons, earrings, and coats that lag slightly behind as a character runs, jumps, or turns—making characters feel alive instead of sculpted out of solid plastic.
- **Aliases**: follow-through physics, dynamic hair/cloth, sub-concepts: Cloth / cloth simulation, Hair dynamics, Jiggle/Spring Bones / SpringBone / KawaiiPhysics / MagicaCloth 2
- **Common Symptoms**: Her ponytail and skirt are frozen like stiff concrete when she runs or turns around!; The long dress clips right through her thighs when walking; Whenever the camera cuts to a new scene, her hair explodes across the screen for a second!
- **Example Prompt**: Bring the hair, ribbons, and skirt to life with gentle trailing motion and invisible body bumpers so fabric flows cleanly without cutting through legs—and added a reset guard so hard camera cuts never make hair whip wildly.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Keep garment/hair meshes decoupled from base bodies (>= 1.5 mm clearance, Hidden_<garment> body culling); drive standard/mobile secondary motion via lightweight Verlet/XPBD bone chains (VRM 1.0 SpringBone, KawaiiPhysics, SpringBoneSimulator3D ~4.1 µs/char, Unity MagicaCloth 2 Burst jobs, or NeDO prototype via nedo-unity-cloth) evaluated in local hips/chest inertia space with body capsule colliders, swept_folds quartic anti-inversion checks (scripts/modular_cloth_motion.py), and mandatory ResetDynamics on every hard camera cut, teleport, or outfit swap.
- **Tradeoff**: solver time
- **Verification**: Replay rapid turns and measure penetration; Spin fast, jump, and cut between cameras—does the hair and cloth settle gracefully?

### Motion Capture (Mocap)
- **Plain English**: Recording real human body movement (or using AI motion models trained on human movement) and transferring that realistic weight and timing onto a digital 3D character.
- **Aliases**: performance capture, mocap cleanup, BVH/FBX mocap, AI motion gen / Kimodo
- **Common Symptoms**: The character's walking and gestures look robotic and hand-guessed—can we use realistic human movement data?; I imported a motion capture clip from Mixamo / Quaternius, and the character's shoulders look hunched and feet slide everywhere
- **Example Prompt**: Transfer realistic human movement onto your character's exact proportions, trimmed out sluggish lead-in frames so controls stay crisp, and locked the footsteps to the ground so nothing slides or hunches.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Retarget commercial-safe CC0 libraries (Quaternius, KayKit), Mixamo, or Option 1 NVIDIA Kimodo (SOMA) (hard-blocking NC kimodo-smplx & EU/UK/KR-excluded HY-Motion 1.0) via proportion-aware IK Retargeter / Unity Humanoid / Godot RetargetModifier3D / scripts/asset_pipeline.py retarget-anim, apply foot-contact locking, Cascadeur/Blender CoM ballistic cleanup, ms-snapped gameplay AnimNotify trimming (trimming dead mocap lead-in frames to hit <= 50 ms feel), and ACL (0.01 cm) compression.
- **Tradeoff**: Captures subtle realistic human weight quickly, but raw data requires cleanup, retargeting, and snipping startup frames for snappy gameplay.
- **Verification**: Watch the walk, turn, and gesture—does it feel naturally human yet still responsive?

### Sprite Sheets
- **Plain English**: A single tidy image grid holding every pose of a 2D character or effect side-by-side—like frames on a film strip—that the game flips through rapidly to create smooth 2D animation without loading dozens of separate files.
- **Aliases**: flipbook sheet, sprite atlas, 2D animation strip, 4/8-direction sheet
- **Common Symptoms**: My 2D character teleports a couple pixels left and right every time they change facing direction; Weird thin lines appear around the edges of my 2D character tiles; Pack all these 2D walk frames into something the game engine can actually animate fast
- **Example Prompt**: Pack all the 2D poses onto a clean power-of-two sheet with aligned foot anchors and edge padding so the character animates smoothly without jittering on turns or showing thin border lines.
- **Owning Roles**: `2d_art_animation_specialist`, `gameplay_animator`
- **Guidance**: Author uniform-PPU, locked-foot-pivot 4/8-direction sheets in Aseprite / Pixelorama / PixelLab, pack into power-of-two atlases (<= 2048×2048 mobile / <= 4096×4096 desktop) with 2–4 px border extrusion, >= 25% trimmed opaque coverage, zero 1..254 semi-transparent fringe on pixel art, and verify via python scripts/visual_pipeline.py audit-image --check-pot --check-alpha-coverage (plus audit-sprite for pixel scale).
- **Tradeoff**: Packs 2D frames into one draw-call-friendly atlas, but huge high-res animations rapidly consume VRAM and require bleed padding.
- **Verification**: Walk in all directions and watch closely—do the feet stay anchored with clean edges?

### Frame-by-Frame / Keyframe Interpolation
- **Plain English**: Two ways to create motion: Frame-by-Frame draws every single pose by hand for expressive, punchy smear frames (like classic hand-drawn cartoons), while Keyframe Interpolation sets the start and end poses and lets the computer smoothly fill in the motion between them (faster, silky smooth, editable with curves).
- **Aliases**: traditional 2D animation, cel animation, keyframing, spline vs stepped interpolation, F-curves, breakdown frames
- **Common Symptoms**: The animation moves at one boring constant speed from start to finish like a robot; I want snappy cartoon smears on fast swings, not floaty computer-blended motion; Can we keep the pose snappy on hits while staying smooth on slow gestures?
- **Example Prompt**: Replace the even robotic motion with expressive pose timing—building crisp wind-up and punchy impact beats instead of drifting at one flat speed.
- **Owning Roles**: `2d_art_animation_specialist`, `gameplay_animator`
- **Guidance**: Block all animations in stepped keyframes first (gameplay_animator / blender-animation) aligned to systems_designer ms envelopes (wind-up -> active -> recovery), then either polish with hand-drawn smear/breakdown frames (Frame-by-Frame / stepped 2D/3D) or sculpted Bezier F-curves (ease-in anticipation, explosive mid-arc, ease-out overshoot settle—banning default linear curves) using Blender 5.3 Slotted Actions / channelbag API (strip.action_slot).
- **Tradeoff**: Stepped poses preserve crisp hand-crafted timing, while smooth curve interpolation saves art hours at the risk of floaty motion.
- **Verification**: Play the action at normal speed—does it feel snappy and deliberate now?

### Onion Skinning
- **Plain English**: Showing faint see-through "ghosts" of the previous and next animation frames layered right behind the current pose—like translucent tracing paper—so you can instantly see whether a movement arc is smooth or accidentally jumping backward.
- **Aliases**: ghost frames, motion trail overlay, animation arc preview
- **Common Symptoms**: It's hard to tell why the sword swing / walk cycle looks hitchy between frames; Show me the previous and next poses overlaid so we can check the spacing and motion arc
- **Example Prompt**: Generate a motion-arc ghost preview showing the poses right before and after each beat so we can spot any tiny jump or spacing hiccup immediately.
- **Owning Roles**: `2d_art_animation_specialist`, `gameplay_animator`
- **Guidance**: Enable authoring-time ghost overlays (Aseprite / Pixelorama onion skinning, Blender 5.3 Grease Pencil onion skinning or Motion Paths arc visualization, Spine ghosting) and automated contact-frame overlay sheets (frame t-1 tinted red, frame t opaque, frame t+1 tinted blue) during independent review packets (scripts/character_art.py) to expose timing hitches, popping limbs, or broken lines of action.
- **Tradeoff**: Essential authoring preview for clean animation arcs and spacing, strictly an editor/DCC tool with zero runtime cost.
- **Verification**: Look at the red-to-blue flow curve—does the swing trace one clean smooth arc?

### Shared Body Anti-Clipping Boundary Envelope
- **Plain English**: An invisible 0.5 mm safety shell moving with the character that sets one clear rule: every outfit stays inside the shell and every hairstyle stays outside it, preventing clipping across all combinations automatically.
- **Aliases**: shared body boundary envelope, anti clipping garment envelope, o(n+m) cloth hair clearance
- **Common Symptoms**: Every new hairstyle clips into coats unless we test hundreds of outfit combinations; Long bangs keep poking inside collars and jackets when characters walk
- **Example Prompt**: Enforce a shared 0.5 mm body boundary envelope so all garments stay inside and all hair locks stay outside, preventing outfit-by-hair clipping in linear time.
- **Owning Roles**: `character_artist`, `technical_animator`
- **Guidance**: Author one moving boundary envelope offset 0.5 mm outside standard clothing: validate garments strictly inside and hair locks >= 0.5 mm outside (2 mm rest / 1 mm motion), reducing combinatorial O(N*M) outfit-hair QA to linear O(N+M) envelope checks.
- **Tradeoff**: Adds a tight geometric envelope contract during asset creation while preventing combinatorial wardrobe-hair clipping regressions.
- **Verification**: Run backface-aware poke and envelope clearance tests across extreme motions and confirm zero garments breach outward or hair breaches inward.

### Unmapped Corrective Sibling Joints
- **Plain English**: Extra half-angle helper joints attached beside shoulders, elbows, hips, and knees—kept outside the standard humanoid map so every shared animation clip plays untouched while joints bend smoothly.
- **Aliases**: unmapped corrective sibling joints, half angle hinge corrective bone, swing twist rbf helper bone
- **Common Symptoms**: Elbows and knees pinch flat like bent paper straws when characters squat or wave; Adding helper bones broke humanoid animation retargeting across characters
- **Example Prompt**: Add unmapped half-angle and swing-twist corrective sibling joints at shoulders, elbows, hips, and knees so extreme bends hold clean volume without breaking humanoid animation sharing.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Parent auxiliary 0.5x hinge fans and swing-twist RBF helpers as unmapped Humanoid sibling bones (<= 4 weights/vert, LOD0 ~80–96 bones, pruned on LOD1–2) evaluated in strict Clip/IK -> Corrective Job -> Springs -> Skinning order with SkinQuality.Bone4 forced across all quality levels.
- **Tradeoff**: Adds ~12–16 bones at LOD0 in exchange for clean volume preservation at 120-degree bends and zero Humanoid retarget drift.
- **Verification**: Capture a 2x6 knee/elbow bend board at 0, 45, 90, and 120 degrees and verify zero joint collapse and zero retargeting offset.

## Studio Core (Geometry and detail)

### Silhouette detail
- **Plain English**: Spend geometry on contour changes
- **Aliases**: outline detail
- **Common Symptoms**: shape unreadable
- **Example Prompt**: Address Silhouette detail so the player sees clean results verified by: Compare silhouettes at gameplay distance.
- **Owning Roles**: `character_artist`
- **Guidance**: Spend geometry on contour changes
- **Tradeoff**: triangle count
- **Verification**: Compare silhouettes at gameplay distance

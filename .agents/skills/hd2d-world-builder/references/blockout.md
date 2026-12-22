# 从规划数据生成可走白模

准备 Node.js 18 或更高版本。以下命令从安装后的 Skill 目录执行，输出放在项目的新目录。使用内附 Three.js r180 离线组件，无需 npm 安装或联网。可先把 examples/grove 或 examples/terraces 复制到自己的项目。修改源数据后重新生成，不直接改输出中的 walk-data.json。

```sh
node scripts/check-world.mjs examples/terraces/world.json
node scripts/blockout.mjs examples/terraces/world.json ../demo-port
node scripts/blockout.mjs examples/grove/world.json ../demo-forest
```

两条命令默认读取 world.json 同目录的 routes.json，也可在命令末尾再传入路线文件路径。若没有测试路径，只检查站位，并报告未验证路线。输出目录必须为空或不存在，避免覆盖已通过的版本。新地图请写一份自己的 world.json，生成器不直接读取自然语言或图片。

- 双击 index.html 离线打开。用 WASD 或方向键，Shift 跑步，空格切换鸟瞰，滚轮缩放，拖动旋转，R 回起点。移动端用摇杆。选地点只是查看机位，点「沿路走」依次试走可通行路线，键盘可接管。
- Godot 4.8 导入 project.godot 后运行。WASD 或方向键移动，Shift 跑步，B 鸟瞰，N 换站位，R 复位，H 隐藏界面。按 1 至 7 换光照，F 单独切换景深。见[灯光与焦点](lighting.md)。
- blockout.glb 可导入 Blender 或引擎。它只提供几何和材质，运行时的移动、碰撞、相机、灯光在预览脚本里。白模中的房子和树用来判断比例。精模阶段另存，保留本目录的 world.json 和 routes.json 作基线。

## 数据约定 v1

以米为单位，X 向右，Z 向南，Y 向上。JSON 点位按地图平面优先写成 `[x,z,y]`，转换到 Godot 是 `Vector3(x,y,z)`。范围是轴对齐矩形，旋转建筑可用多个矩形近似。格式见 [world.schema.json](../schemas/world.schema.json)、[routes.schema.json](../schemas/routes.schema.json) 和[风铃港](../examples/terraces/world.json)。字段关系、站位和路径还要用 check-world 检查。

| 字段 | 约定 |
| --- | --- |
| version、name | 新地图填 1 和地图名。仍可读取符合旧格式的无版本号数据，老的美术扩展只保留原数据，不重建装饰。 |
| player | 可选。height、radius、step 默认 1.8、0.32、0.35 米。step 是连续采样时允许的高度差，必须小于身高。 |
| floors | 至少一块。name、x、z、X、Z、y 必填，x < X 且 z < Z。type 可选 land、deck、bridge、ramp、stairs。斜坡与台阶用 axis 指定 x 或 z，并填 end 表示最大坐标一侧的高度。平地省略两项。thickness 可选，桥板默认 0.22 米，独立地块可自动加厚。 |
| solids | 阻挡体用 x、z、X、Z、y、top，top 是绝对顶高。kind 可选 box、house、tower、tree。底边与上层地面齐平的桥墩可以承托桥面。 |
| lights | 可选点列，每个对象含 x、z、y。y 是灯芯绝对高度，灯柱自动延伸至下方最近地面，柱脚计入阻挡。不要摆在楼梯中心。 |
| spots | 至少一个 `["名称",x,z,y]`，首项为出生点。桥面与桥下应各留一个站位。 |
| routes.json | 每条路线是一组点，文件最外层是路线数组。每段按直线连续采样，在转弯处补路点。仅最后一点可写成 `[x,z,y,false]`，表示沿这段直线应受阻。 |

一次最小试验可用下面两份数据。把最后一个目标改成可通过，确认检查会失败。

```json
{"version":1,"name":"山门","floors":[{"name":"石坪","x":-6,"z":-4,"X":6,"Z":4,"y":0}],"solids":[{"kind":"house","x":1,"z":-2,"X":4,"Z":2,"y":0,"top":3}],"spots":[["入口",-4,0,0]]}
```

```json
[[[-4,0,0],[0,0,0],[0,3,0],[5,3,0]],[[-4,0,0],[2,0,0,false]]]
```

## 锁定与检查

将两份原始 JSON 一起保留，验收过的目录只读使用。模型检查默认比较原始布局和同目录路线，并验证当前路线。改了道路就先让用户重新确认基线。旧工程只比较 world.json 时两个目录都不放路线文件。

```sh
node scripts/check-modeling.mjs accepted/world.json current/world.json current/model.glb
node scripts/check-stage.mjs accepted/world.json current/world.json current/town.glb
```

按阶段二选一。建模检查适用于无贴图三角网格，材质检查要求至少一组带 UV、内嵌 PNG 或 JPEG 的基础色材质。面向普通单缓冲 GLB，不处理 Draco、KTX2 或稀疏数据等扩展。模型内容、全部贴图、美术和实际通行需单独验证。若项目约定了节点名或数量，在命令末尾附加 [rules.json](../examples/terraces/rules.json)。minPrimitives、minVertices、prefixes 可分别省略。文件检查不评价精细程度。

路线检查只覆盖提供的折线与站位，周边以八点近似角色半径。不会遍历整个导航空间。再用 [Blender 净空检查](clearance.md) 和目标引擎试走，重点看桥、斜坡、窄路、实体遮挡与模型悬空。

# 数据来源、署名与修改说明

本目录（`data/hagridv2_gestures/`）中的手势关键点数据是以下公开数据集的
**衍生物（Adapted Material）**：

- 数据集：**HaGRIDv2 — HAnd Gesture Recognition Image Dataset**
- 项目主页：<https://github.com/hukenovs/hagrid>
- 论文：
  - A. Nuzhdin, A. Nagaev, A. Sautin, A. Kapitanov, K. Kvanchiani.
    *HaGRIDv2: 1M Images for Static and Dynamic Hand Gesture Recognition*,
    arXiv:2412.01508, 2024.
  - A. Kapitanov, K. Kvanchiani, A. Nagaev, R. Kraynov, A. Makhliarchuk.
    *HaGRID — HAnd Gesture Recognition Image Dataset*. WACV 2024.
- 数据作者：Alexander Kapitanov、Andrey Makhlyarchuk、Karina Kvanchiani、
  Aleksandr Nagaev、Roman Kraynov、Anton Nuzhdin。
- 来源标注包：
  <https://rndml-team-cv.obs.ru-moscow-1.hc.sbercloud.ru/datasets/hagrid_v2/annotations_with_landmarks/annotations.zip>
- 许可：**HaGRID Public License**（Public license with attribution and conditions
  reserved，一种 CC BY-SA 4.0 的变体）。许可全文见
  [LICENSE_HaGRIDv2_en.pdf](LICENSE_HaGRIDv2_en.pdf) 或
  <https://github.com/hukenovs/hagrid/blob/master/license/en_us.pdf>。

> 本目录数据的许可与仓库中代码的 MIT 许可分开处理。再分发或修改本目录数据时，
> 请继续遵循 HaGRID Public License，保留本 NOTICE 和许可文件，并说明修改内容。
> 本数据按许可第 5 节以“现状”提供，不附带任何明示或默示担保。

## 本仓库所做的修改

1. 从官方 `annotations_with_landmarks/annotations.zip` 中读取
   `annotations/{train,val,test}/<gesture>.json`，不下载、不转发原图。
2. 只保留“单只手、单标签、21 个 MediaPipe 关键点”的标注；过滤坐标缺失、非有限
   或明显异常的关键点。
3. 选取与项目四类手势对应的源标签并合并类别：
   - `sword`（剑指）← `peace`、`peace_inverted`、`two_up`、`two_up_inverted`
   - `fist`（握拳）← `fist`
   - `palm`（张掌）← `palm`、`stop`、`stop_inverted`
   - `rock`（结印）← `rock`
4. 保留 HaGRIDv2 官方的 `train / val / test` 划分（按 `user_id` 隔离），并在每个
   划分、每个类别内分层抽样，得到平衡的四类子集；随机种子为 `20261217`。
5. 只保留 `id / split / label / source_label / image_id / user_id / landmarks`
   字段，不包含原图、边界框、年龄/性别/种族等元数据。
6. 生成了用于文档展示的关键点骨架预览图（`preview/landmarks_by_class.png`）。

完整抽样规模、类别来源计数、文件哈希与校验结果见 `manifest.json`。构建脚本为
`scripts/build_hagrid_gesture_dataset.py`。

## MediaPipe 说明

HaGRIDv2 官方标注中的手部关键点由该数据集使用 MediaPipe 自动生成；本仓库只
转发了这些标注数值，没有包含 MediaPipe 的代码或模型。

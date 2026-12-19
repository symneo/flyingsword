# HaGRIDv2 四类手势关键点子集

本目录是 `flyingsword` 的手势分类训练数据：从公开数据集 **HaGRIDv2** 的官方
`annotations_with_landmarks` 标注中抽取的四类手势 21 点 MediaPipe 手部关键点。

- 只包含关键点与标签，**不包含原始图片、人脸或年龄/性别/种族等元数据**。
- 每条样本是一帧静态图像中的一只手，不是连续视频序列。
- 数据是 HaGRIDv2 的衍生作品（Adapted Material），按原数据许可提供，见
  [NOTICE.md](NOTICE.md) 与 [LICENSE_HaGRIDv2_en.pdf](LICENSE_HaGRIDv2_en.pdf)。

![四类手势关键点示例](preview/landmarks_by_class.png)

## 类别映射

| 项目标签 | 中文 | 使用的 HaGRIDv2 源标签 | 说明 |
|---|---|---|---|
| `sword` | 剑指 | `peace`, `peace_inverted`, `two_up`, `two_up_inverted` | 食指与中指伸展（V 手势）；包含手指分开/并拢、正向/倒向 |
| `fist` | 握拳 | `fist` | 四指握拳 |
| `palm` | 张掌 | `palm`, `stop`, `stop_inverted` | 张开手掌；包含手指分开/并拢、正向/倒向 |
| `rock` | 结印 | `rock` | 食指与小指伸展（rock sign），与前端规则里的“结印”一致 |

源标签都来自 HaGRIDv2 的手势定义。多源标签的类别在抽样时尽量等量，避免某一
种手指姿态主导该类别。

没有收录的标签：`one` / `point`（单指；当前规则会把单指回退为剑指，但本数据
集按四类定义只收录双指剑指）、`four`（拇指收起）、`call`（拇指+小指）等。
前端规则里的 `pinch`（捏合）回退手势和 `unknown` 拒识类也不在这四类数据中。
如果后续需要，可在构建脚本的 `TARGET_LABELS` 中扩展映射后重新生成。

## 规模与划分

| split | 每类样本 | 总样本 | 去重 `user_id` | 文件 |
|---|---:|---:|---:|---|
| train | 2000 | 8000 | 3852 | `train.jsonl` |
| val | 400 | 1600 | 393 | `val.jsonl` |
| test | 400 | 1600 | 611 | `test.jsonl` |
| **合计** | 2800 | **11200** | 4856（三个 split 无交集） | |

- 使用 HaGRIDv2 官方的 `train / val / test` 划分；官方划分按受试者
  `user_id` 隔离。
- 本子集已校验：三个 split 的 `user_id` 两两交集为 0；同一 `image_id` 不重复；
  四类样本在每个 split 内严格平衡。
- 多源标签在类内等量分配。例如 train 的 `sword` 为 4 个源标签各 500 条，
  `palm` 为 `palm` 667 + `stop` 667 + `stop_inverted` 666 条；完整数字见
  `manifest.json`。

## 文件说明

| 文件 | 内容 |
|---|---|
| `train.jsonl` / `val.jsonl` / `test.jsonl` | 每行一个 JSON 样本 |
| `manifest.json` | 来源、类别映射、统计、校验结果、抽样参数、许可信息和文件 SHA-256 |
| `LICENSE_HaGRIDv2_en.pdf` | HaGRIDv2 官方许可全文 |
| `NOTICE.md` | 署名、引用和修改说明 |
| `preview/landmarks_by_class.png` | 每类 4 条样本的关键点骨架示意图 |

## 样本格式

每行是一个独立 JSON 对象：

```json
{
  "id": "train_sword_00000",
  "split": "train",
  "label": "sword",
  "source_label": "peace_inverted",
  "image_id": "07a70f00-6f84-41dc-ba43-381c3da757a4",
  "user_id": "ec0b67efe7a695cce91e9ea51efa3ab11d42cdff4915ba7d930d513312972251",
  "landmarks": [[0.520203, 0.539047], ["... 共 21 个点 ..."]]
}
```

（示例中的 `landmarks` 只展示了前两个点；实际每条样本包含 21 个点。）

- `label`：本项目的四类标签：`sword` / `fist` / `palm` / `rock`。
- `source_label`：HaGRIDv2 原始标签，便于做来源分析。
- `image_id`：HaGRIDv2 的图片名（不含扩展名），用于回溯原图；本仓库不含原图。
- `user_id`：HaGRIDv2 的匿名受试者 ID，用于按人验证/分析。**训练和调参时不要
  把 train 的 `user_id` 或其统计特征当作输入特征**。
- `landmarks`：21×2 的 MediaPipe 手部关键点，顺序为
  `wrist → thumb_cmc → ... → pinky_tip`（完整顺序见 `manifest.json` 的
  `landmarks.order`）。
  - 坐标是**归一化图像坐标**：x、y 在 `[0,1]`，原点在 HaGRID 原图左上角，
    y 向下。
  - 坐标**没有**以手腕为中心，也没有按手的大小缩放；训练前需要自己做归一化。
  - 本数据集没有 z 坐标，也没有左右手 handedness 字段。

## 读取示例

```python
import json
from pathlib import Path

import numpy as np

ROOT = Path("data/hagridv2_gestures")
LABELS = ["sword", "fist", "palm", "rock"]


def load_split(split: str) -> list[dict]:
    path = ROOT / f"{split}.jsonl"
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


records = load_split("train")
X = np.asarray([r["landmarks"] for r in records], dtype=np.float32)  # (N, 21, 2)
y = np.asarray([LABELS.index(r["label"]) for r in records], dtype=np.int64)
```

### 推荐的逐帧预处理

HaGRIDv2 图片里的手有大有小、位置各异。建议每帧做以下处理后作为模型输入
（`preview/landmarks_by_class.png` 就是按这种方式可视化的）：

```python
import math
import numpy as np


def normalize_frame(points: np.ndarray) -> np.ndarray:
    """points: (21, 2), 归一化图像坐标. 返回 (21, 2)。"""
    palm = points[9] - points[0]                    # 手腕 -> 中指 MCP
    scale = float(np.linalg.norm(palm)) or 1.0
    p = (points - points[0]) / scale                # 平移 + 缩放

    # 可选但推荐：把手腕->中指 MCP 的轴旋转到“向上”，减少手部整体旋转的影响
    angle = math.atan2(palm[1], palm[0])
    delta = -math.pi / 2 - angle
    rot = np.array(
        [[math.cos(delta), -math.sin(delta)],
         [math.sin(delta),  math.cos(delta)]]
    )
    return p @ rot.T

# X 形状为 (N, 21, 2)
X_norm = np.stack([normalize_frame(p) for p in X])
```

- 四个手势的类别定义都不依赖左右手和手掌朝向，可以酌情加水平镜像、旋转、
  缩放和噪声增强。
- 不要在划分之后再按图片随机切分：如果必须重新划分，请按 `user_id` 划分，
  避免同一个人的不同图片同时出现在 train 和 test。
- 训练只使用 `train.jsonl` 拟合、`val.jsonl` 调参、`test.jsonl` 做最终报告。

### 关于序列模型（MLP / 1D-CNN / GRU）

本数据集来自 HaGRIDv2 的**静态图片**标注，每条样本只有一帧。它很适合做：

1. 帧级分类器（MLP），推理时每帧预测、再用滑窗多数投票/防抖切换剑阵；
2. 将每条静态样本扩展成 T 帧（复制并加入小幅逐帧抖动），再训练 1D-CNN / GRU；
3. 用其中的一部分做验证，再补采少量真实摄像头连续帧做域适配。

但它**不是**真实的连续动作数据。如果报告里要把 1D-CNN / GRU 当作时序模型比较，
建议明确说明时序帧是由静态帧经抖动增强构造的，或者另外采集一小段真实连续手势
数据（例如每个手势 20 段、每段 2 秒）作为补充测试集。前端已提供
[CapturePanel](../../frontend/src/CapturePanel.tsx) 采集模式，可直接录制 21 点片段
并按标签导出 JSON（每段含时间戳与 x/y/z 关键点）；本数据集本身仍是静态帧。

## 许可与引用

本目录中的数据是 HaGRIDv2 的衍生作品，按 **HaGRID Public License**（署名 +
相同方式共享；CC BY-SA 4.0 的变体）提供。转发、修改或再发布时请保留
`NOTICE.md`、`LICENSE_HaGRIDv2_en.pdf` 和本文的来源说明，并以相同许可发布衍生
数据。具体条款以许可原文为准。

- HaGRIDv2 项目主页：<https://github.com/hukenovs/hagrid>
- 官方标注包（本数据来源）：
  <https://rndml-team-cv.obs.ru-moscow-1.hc.sbercloud.ru/datasets/hagrid_v2/annotations_with_landmarks/annotations.zip>
- 许可原文链接：<https://github.com/hukenovs/hagrid/blob/master/license/en_us.pdf>
- 原始图片**不在**本仓库中；如需图片请按 HaGRIDv2 官方方式下载并遵守其许可。

引用：

- A. Nuzhdin, A. Nagaev, A. Sautin, A. Kapitanov, K. Kvanchiani.
  *HaGRIDv2: 1M Images for Static and Dynamic Hand Gesture Recognition*,
  arXiv:2412.01508, 2024.
- A. Kapitanov, K. Kvanchiani, A. Nagaev, R. Kraynov, A. Makhliarchuk.
  *HaGRID — HAnd Gesture Recognition Image Dataset*. WACV 2024.

## 重新生成

构建脚本会从 HaGRIDv2 官方标注 ZIP 中只读取需要的类别 JSON（通过 HTTP Range，
不需要下载 686 MB 的完整标注包，也不下载任何图片）。默认参数就是本目录的
规模：

```bash
pip install requests
python scripts/build_hagrid_gesture_dataset.py \
  --out data/hagridv2_gestures \
  --train-per-class 2000 \
  --val-per-class 400 \
  --test-per-class 400 \
  --seed 20261217
```

- 预览图需要 `matplotlib` 和 `numpy`；没有安装时脚本仍会生成 JSONL 和
  manifest，可用 `--no-preview` 跳过。
- 也可以用 `--zip-path path/to/annotations.zip` 指向本地标注包。
- 抽样只保留“单只手、单标签、21 个点、坐标在 `[0,1]` 附近、关键点有效”的
  记录，然后保留官方 `train / val / test` 划分。
- 想扩大数据量只需调大 `--*-per-class`；想支持更多手势，在脚本顶部的
  `TARGET_LABELS` 里增加映射后重新生成。

数据集完整统计、文件 SHA-256 与校验结果见 [manifest.json](manifest.json)。

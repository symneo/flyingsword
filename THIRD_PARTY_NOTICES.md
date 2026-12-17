# 第三方代码、数据与许可证

## 1. TheSwordArray（原版）

- 项目：青竹蜂云剑阵（The Sword Array）
- 地址：https://github.com/NicoleZ-code/TheSwordArray
- 许可：MIT License
- 版权：Copyright (c) 2026 The Sword Array contributors

本项目的以下部分参考/移植自该项目：

- 游龙 / 护盾 / 莲花 / 大庚四种阵型的目标位置公式
- 速度、到达行为、转向力限幅、分离力
- 相机自动缩放与剑阵中心跟随
- 法阵 Shader、雷电线段、Bloom 参数

## 1.1 TheSwordArray 修改版

- 项目：青竹蜂云剑阵 · 修改版
- 地址：https://github.com/65636/TheSwordArray
- 许可：MIT License
- 版权：Copyright (c) 2026 The Sword Array contributors

本项目的以下部分参考/移植自该修改版：

- `SwordAppearance`：青金剑体几何、绿色/金色 Shader、剑格与剑柄细节
- `LotusFormation` / `LotusBlades` / `LotusHalo`：三层莲花剑轮、程序化金/玉法阵光晕、屏幕空间展开
- 护盾阵型 1.5 倍尺寸与相机取景修正
- 初始螺旋剑群与莲花展开动画

原版与修改版均使用相同的 MIT 许可证，全文如下。

### MIT License 全文

MIT License

Copyright (c) 2026 The Sword Array contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## 2. MediaPipe（手部关键点）

- MediaPipe Tasks Vision（`@mediapipe/tasks-vision`）：Apache-2.0
- Hand Landmarker 模型文件：Apache-2.0
- 模型来源：MediaPipe 官方模型
  `https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`
- 当前仓库中的模型文件通过 npm 包 `expo-vision-camera-v4-mediapipe@1.4.0` 的静态资源获取；
  该包装声明 MIT，模型本身为 Google MediaPipe 官方资产。

## 3. HaGRIDv2 手势数据集

- 数据集：HaGRIDv2 — HAnd Gesture Recognition Image Dataset
- 项目地址：https://github.com/hukenovs/hagrid
- 论文：
  - A. Nuzhdin, A. Nagaev, A. Sautin, A. Kapitanov, K. Kvanchiani.
    *HaGRIDv2: 1M Images for Static and Dynamic Hand Gesture Recognition*,
    arXiv:2412.01508, 2024.
  - A. Kapitanov, K. Kvanchiani, A. Nagaev, R. Kraynov, A. Makhliarchuk.
    *HaGRID — HAnd Gesture Recognition Image Dataset*. WACV 2024.
- 许可：HaGRID Public License（Public license with attribution and conditions
  reserved，一种 CC BY-SA 4.0 的变体）
- 许可全文：https://github.com/hukenovs/hagrid/blob/master/license/en_us.pdf
  （本仓库副本：`data/hagridv2_gestures/LICENSE_HaGRIDv2_en.pdf`）

本仓库的 `data/hagridv2_gestures/` 是 HaGRIDv2 的衍生数据集：从官方
`annotations_with_landmarks` 标注中抽取四类手势的 21 点手部关键点，并按官方
`user_id` 划分进行平衡抽样。修改内容、抽样参数与完整署名见
`data/hagridv2_gestures/NOTICE.md` 和 `data/hagridv2_gestures/manifest.json`。
本仓库不包含 HaGRIDv2 的原始图片。该目录的数据按其自身许可发布，不适用仓库
代码的 MIT 许可。

## 4. 其他依赖

- Three.js：MIT
- React / React DOM：MIT
- Vite：MIT
- MediaPipe 手势数据仅用于本地推理，不上传。

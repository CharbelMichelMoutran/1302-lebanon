# Model weights

Weights are not stored in git. Download `best.pt` from the
[v1.0 release](https://github.com/CharbelMichelMoutran/1302-lebanon/releases/tag/v1.0)
and put it at `models/vistas_v2_kaggle/best.pt` (the path the worker and its Dockerfile expect).

## `vistas_v2_kaggle/best.pt`: the deployed detector

YOLO26s trained on the full Mapillary Vistas v2.0 training set (18,000 street-level photos) on
Kaggle (2× T4 GPUs, 9 h, 50 epochs with early stopping; best epoch 35), input size 1280.
Training code: [`training/kaggle/`](../training/kaggle).

Classes: `0 advertisement` (Vistas labels billboards `object--sign--advertisement`), `1 banner`,
`2 store_sign`, `3 traffic_sign`.

**Use:** run at `imgsz=1280`, drop `store_sign`, and treat every other class as one class,
`roadside_display`.

### Scores

Vistas val (2,000 images), mAP50: advertisement 0.475, banner 0.381, store_sign 0.429,
traffic_sign 0.835, all 0.530.

Hand-labeled Lebanese test set (60 Mapillary photos from Lebanon, 363 boxes, never trained on;
scored with `scripts/evaluate.py`, IoU ≥ 0.5). Small/medium/large = recall by box size.

| run | precision | recall | AP50 | small | medium | large |
|---|---|---|---|---|---|---|
| Grounding DINO zero-shot pre-labels | 0.47 | 0.51 | 0.31 | 129/299 | 49/58 | 6/6 |
| **this model, no store_sign, 1280** | 0.41 | 0.60 | **0.45** | 171/299 | 41/58 | 5/6 |
| this model, all classes, 1280 | 0.25 | 0.64 | 0.37 | 183/299 | 45/58 | 5/6 |
| this model, no store_sign, 960 | 0.40 | 0.55 | 0.39 | 161/299 | 35/58 | 5/6 |
| this model fine-tuned on 205 Lebanese frames | 0.47 | – | 0.44 | – | 31/58 | 1/6 |

The Lebanese fine-tune raised precision but lost medium and large boards, so it was not deployed.
See the main README for the full story.

"""Blend inpainted regions into the original without changing unpainted pixels."""

import cv2
import numpy as np


def _decode(data, mode):
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), mode)
    if image is None:
        raise ValueError("Не удалось прочитать изображение для Инпейнта.")
    return image


def blend(original, patch, mask, x, y):
    image = _decode(original, cv2.IMREAD_COLOR)
    generated = _decode(patch, cv2.IMREAD_COLOR)
    alpha = _decode(mask, cv2.IMREAD_UNCHANGED)
    if alpha.ndim != 3 or alpha.shape[2] != 4:
        raise ValueError("У закраски отсутствует альфа-канал.")
    alpha = alpha[:, :, 3]
    height, width = alpha.shape
    if generated.shape[:2] != alpha.shape or x < 0 or y < 0 or x + width > image.shape[1] or y + height > image.shape[0]:
        raise ValueError("Размер закраски не совпадает с дорисовкой.")
    target = image[y:y + height, x:x + width].copy()
    result = target.copy()
    count, labels, stats, _ = cv2.connectedComponentsWithStats((alpha > 0).astype(np.uint8))
    for label in range(1, count):
        left, top, w, h, area = map(int, stats[label])
        box = np.s_[top:top + h, left:left + w]
        selected = labels[box] == label
        opacity = np.where(selected, alpha[box], 0).astype(np.float32)[..., None] / 255.0
        colors = generated[box]
        if min(w, h) >= 9 and area >= 100:
            component = selected.astype(np.uint8) * 255
            # Padding supplies an unchanged boundary even when the selection reaches the crop edge.
            dst = cv2.copyMakeBorder(target[box], 3, 3, 3, 3, cv2.BORDER_REPLICATE)
            src = cv2.copyMakeBorder(colors, 3, 3, 3, 3, cv2.BORDER_REPLICATE)
            padded_mask = cv2.copyMakeBorder(component, 3, 3, 3, 3, cv2.BORDER_CONSTANT)
            colors = cv2.seamlessClone(src, dst, padded_mask, (3 + w // 2, 3 + h // 2), cv2.NORMAL_CLONE)[3:-3, 3:-3]
        mixed = np.rint(target[box] * (1 - opacity) + colors * opacity).astype(np.uint8)
        result[box][selected] = mixed[selected]
    image[y:y + height, x:x + width] = result
    ok, output = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("Не удалось сохранить результат Инпейнта.")
    return output.tobytes()

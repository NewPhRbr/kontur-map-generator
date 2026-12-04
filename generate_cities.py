#!/usr/bin/env python3
"""Разместить города на карте «Контур» без внешних зависимостей (Python 3.9+).

python generate_cities.py world.json -o settled.json --count 12 --min-distance 8
python generate_cities.py world.json --seed 731 --count 5 > alternative.json

Координаты: x вправо, y вниз, начало в левом верхнем углу. Вход не меняется.
API: settled = add_cities(world, count=12, min_distance=8, seed=None)
"""
import argparse
import json
import math
import random
import sys
from collections import deque
from pathlib import Path


ROOTS = ("Вель", "Иль", "Остр", "Дорн", "Кель", "Альд", "Таль", "Лин",
         "Эрн", "Хольм", "Вест", "Грей", "Рун", "Бран", "Эйр", "Фаль")
ENDS = ("гард", "хольт", "вель", "бург", "мар", "дор", "хейм", "вин", "тор")
CLIMATE = {"grassland": 12, "temperate_forest": 9, "steppe": 7, "savanna": 4,
           "taiga": -2, "rainforest": -3, "desert": -9, "tundra": -12, "ice": -28}
KIND = {"port": "Морской порт", "river": "Речной город",
        "upland": "Нагорный город", "inland": "Сухопутный город"}
DIR4 = ((1, 0), (0, 1), (-1, 0), (0, -1))


def _read_map(world):
    if not isinstance(world, dict):
        raise ValueError("Ожидается объект JSON с картой.")
    w, h = world.get("width"), world.get("height")
    if any(type(n) is not int or n < 1 for n in (w, h)):
        raise ValueError("width и height должны быть положительными целыми числами.")
    layers = []
    for key in ("elevation_m", "river", "climate_zone"):
        grid = world.get(key)
        if not isinstance(grid, list) or len(grid) != h:
            raise ValueError(f"{key}: ожидается {h} строк.")
        values = []
        for row in grid:
            if not isinstance(row, list) or len(row) != w:
                raise ValueError(f"{key}: ожидается {w} клеток в каждой строке.")
            if key == "climate_zone":
                valid = all(isinstance(v, str) for v in row)
            else:
                valid = all(type(v) is int and (key != "river" or v >= 0) for v in row)
            if not valid:
                raise ValueError(f"{key}: недопустимое значение клетки.")
            values.extend(row)
        layers.append(values)
    return w, h, *layers


def _neighbors(i, w, h):
    y, x = divmod(i, w)
    for dx, dy in DIR4:
        if 0 <= x + dx < w and 0 <= y + dy < h:
            yield i + dx + dy * w


def _river_access(w, h, z, river):
    """Поиск от всех наземных русел. Через море и по диагонали путь не проходит."""
    steps = [-1] * (w * h)
    source = [-1] * (w * h)
    streams = [i for i, area in enumerate(river) if area and z[i] > 0]
    streams.sort(key=river.__getitem__, reverse=True)  # при равенстве пути крупное русло
    queue = deque(streams)
    for i in streams:
        steps[i], source[i] = 0, i
    while queue:
        i = queue.popleft()
        for j in _neighbors(i, w, h):
            if steps[j] == -1 and z[j] > 0:
                steps[j], source[j] = steps[i] + 1, source[i]
                queue.append(j)
    return steps, source


def add_cities(world, count=12, min_distance=8, seed=None):
    """Вернуть новую карту. При нехватке мест сохранить расстояние, а не квоту."""
    w, h, z, river, zones = _read_map(world)
    if type(count) is not int or count < 0:
        raise ValueError("count должен быть неотрицательным целым числом.")
    if type(min_distance) is not int or min_distance < 1:
        raise ValueError("min-distance должен быть целым числом не меньше 1.")
    seed = world.get("seed") if seed is None else seed
    if type(seed) is not int:
        raise ValueError("Нет целочисленного seed карты: передайте --seed.")
    rng = random.Random(seed)
    steps, source = _river_access(w, h, z, river)
    sites = []
    for i, height in enumerate(z):
        if height <= 0 or river[i] or zones[i] in ("ice", "ocean"):
            continue
        neighbors = list(_neighbors(i, w, h))
        coast = any(z[j] <= 0 for j in neighbors)
        # Максимальный перепад к сухому соседу (м/клетку), а не угол в градусах.
        relief = max((abs(z[j] - height) for j in neighbors if z[j] > 0), default=0)
        if relief > 350:
            continue
        dist = steps[i]
        area = river[source[i]] if dist >= 0 else 0
        water = (30 + min(9, math.log2(area))) / max(1, dist) if area else 0
        score = (50 + CLIMATE.get(zones[i], 0) + water + 15 * coast
                 - 0.095 * relief - 0.009 * max(0, height - 250)
                 + rng.uniform(-7, 7))
        sites.append((score, i, coast, relief))
    sites.sort(reverse=True)
    names = [a + b for a in ROOTS for b in ENDS]
    rng.shuffle(names)
    cities, buckets = [], {}
    for score, i, coast, relief in sites:
        if len(cities) >= count:
            break
        y, x = divmod(i, w)
        bx, by = x // min_distance, y // min_distance
        if any((x - px)**2 + (y - py)**2 < min_distance**2
               for xx in range(bx-1, bx+2) for yy in range(by-1, by+2)
               for px, py in buckets.get((xx, yy), ())):
            continue
        buckets.setdefault((bx, by), []).append((x, y))
        n = len(cities)
        dist = steps[i]
        kind = "port" if coast else "river" if dist == 1 else "upland" if z[i] >= 1000 else "inland"
        reasons = []
        if coast:
            reasons.append("Прямой выход к морю")
        if dist == 1:
            reasons.append("На берегу реки")
        elif 1 < dist <= 4:
            reasons.append("Река в пешей доступности")
        if relief <= 80:
            reasons.append("Пологая площадка")
        if CLIMATE.get(zones[i], 0) >= 7:
            reasons.append("Благоприятная природная зона")
        cities.append({
            "id": f"city-{n+1:03d}", "name": names[n % len(names)] +
            (f"-{1+n//len(names)}" if n >= len(names) else ""),
            "kind": kind, "kind_ru": KIND[kind], "x": x, "y": y,
            "elevation_m": z[i], "climate_zone": zones[i], "coastal": coast,
            "max_neighbor_relief_m": relief, "river_distance_cells": dist if dist >= 0 else None,
            "nearest_river": ({"x": source[i] % w, "y": source[i] // w,
                               "catchment_cells": river[source[i]]} if dist >= 0 else None),
            "site_score": round(score, 2), "site_notes": reasons,
        })
    return {**world, "cities": cities, "city_generation": {
        "version": 1, "seed": seed, "requested": count, "placed": len(cities),
        "shortfall": count-len(cities), "min_distance_cells": min_distance,
        "max_neighbor_relief_m": 350,
    }}


def main():
    p = argparse.ArgumentParser(description="Города для JSON-карты «Контур». Входной файл не меняется.")
    p.add_argument("world", type=Path, help="исходная карта world.json")
    p.add_argument("-o", "--output", type=Path, help="новый JSON-файл; по умолчанию stdout")
    p.add_argument("--count", type=int, default=12, help="желаемое число городов (12)")
    p.add_argument("--min-distance", type=int, default=8, help="расстояние между центрами в клетках (8)")
    p.add_argument("--seed", type=int, help="seed расселения; по умолчанию seed мира")
    a = p.parse_args()
    try:
        with a.world.open(encoding="utf-8-sig") as f:
            result = add_cities(json.load(f), a.count, a.min_distance, a.seed)
        if a.output:
            # Не затираем существующие карты, даже если пользователь перепутал пути.
            with a.output.open("x", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False)
                f.write("\n")
        else:
            json.dump(result, sys.stdout, ensure_ascii=False)
            print()
        meta = result["city_generation"]
        print(f"Городов: {meta['placed']}/{a.count}; seed расселения: {meta['seed']}.", file=sys.stderr)
    except FileExistsError:
        p.exit(2, f"Файл {a.output} уже существует. Выберите другое имя.\n")
    except (ValueError, OSError) as exc:
        p.exit(2, f"Ошибка: {exc}\n")


if __name__ == "__main__":
    main()

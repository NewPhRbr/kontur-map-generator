#!/usr/bin/env python3
"""Генератор рельефа, климата и рек для D&D. Только стандартная библиотека Python 3."""
import argparse
import heapq
import json
import math
import secrets
import sys
from pathlib import Path


MASK = (1 << 64) - 1
ZONES = {
    "ocean": "Океан", "ice": "Вечные снега", "tundra": "Тундра",
    "taiga": "Тайга", "steppe": "Степь", "grassland": "Луга",
    "temperate_forest": "Умеренный лес", "desert": "Пустыня",
    "savanna": "Саванна", "rainforest": "Влажный тропический лес",
}


def lattice(x, y, seed):
    """Детерминированное значение в узле решётки, в пределах [-1, 1]."""
    n = (seed + x * 0x9E3779B97F4A7C15 + y * 0xD1B54A32D192ED03) & MASK
    n = ((n ^ (n >> 30)) * 0xBF58476D1CE4E5B9) & MASK
    n = ((n ^ (n >> 27)) * 0x94D049BB133111EB) & MASK
    n ^= n >> 31
    return (n >> 11) / (1 << 52) - 1


def fade(t):
    return t * t * t * (t * (t * 6 - 15) + 10)


def noise(x, y, seed):
    """Value noise: плавно интерполируем четыре соседних узла."""
    i, j = math.floor(x), math.floor(y)
    u, v = fade(x - i), fade(y - j)
    a, b = lattice(i, j, seed), lattice(i + 1, j, seed)
    c, d = lattice(i, j + 1, seed), lattice(i + 1, j + 1, seed)
    return (1 - v) * (a + u * (b - a)) + v * (c + u * (d - c))


def fbm(x, y, seed, octaves=4):
    """Сумма октав: каждая следующая вдвое мельче и слабее."""
    total = weights = 0.0
    weight = 1.0
    for k in range(octaves):
        total += weight * noise(x, y, seed + 7919 * k)
        weights += weight
        x, y, weight = x * 2, y * 2, weight * 0.5
    return total / weights


def biome(height, temp, wet):
    """Игровая классификация, не климатическая модель Земли."""
    if height <= 0:
        return "ocean"
    if temp < -9:
        return "ice"
    if temp < 1:
        return "tundra"
    if temp < 9:
        return "taiga" if wet >= 0.40 else "steppe"
    if wet < 0.24:
        return "desert"
    if temp >= 21:
        return "rainforest" if wet >= 0.62 else "savanna"
    if wet < 0.40:
        return "steppe"
    return "temperate_forest" if wet >= 0.56 else "grassland"


def river_layer(terrain, width, height, min_area):
    """Водосбор в клетках, ниже min_area записывается 0. Кромка карты открыта."""
    offsets = [(dx, dy, math.hypot(dx, dy)) for dy in (-1, 0, 1)
               for dx in (-1, 0, 1) if dx or dy]

    def neighbors(i):
        y, x = divmod(i, width)
        for dx, dy, dist in offsets:
            if 0 <= x + dx < width and 0 <= y + dy < height:
                yield i + dy * width + dx, dist

    # Priority flood от границ: заполняем замкнутые впадины до их перелива
    # только на вспомогательной поверхности, не меняя высоты мира.
    surface = terrain.copy()
    parent = [-2] * len(terrain)  # -2: ещё не посещена, -1: выход с карты
    heap, order = [], []
    for i, z in enumerate(terrain):
        y, x = divmod(i, width)
        if x in (0, width - 1) or y in (0, height - 1):
            parent[i] = -1
            heap.append((z, i))
    heapq.heapify(heap)
    while heap:
        z, i = heapq.heappop(heap)
        order.append(i)
        for j, _ in neighbors(i):
            if parent[j] == -2:
                parent[j] = i
                surface[j] = max(z, terrain[j])
                heapq.heappush(heap, (surface[j], j))

    # На склоне выбираем самый крутой спуск; на плоском участке идём
    # к родителю, извлечённому раньше. Обратный порядок исключает циклы.
    area = [1] * len(terrain)
    for i in reversed(order):
        dest = parent[i]
        if dest == -1:
            continue
        best = 0.0
        for j, dist in neighbors(i):
            slope = (surface[i] - surface[j]) / dist
            if slope > best:
                best, dest = slope, j
        area[dest] += area[i]
    return [[a if a >= min_area else 0 for a in area[i:i + width]]
            for i in range(0, len(area), width)]


PROFILES = ("balanced", "mountains", "archipelago", "plains", "plateaus", "continent")


def shaped_height(profile, u, v, nx, ny, land, detail, seed):
    """Исходный рельеф, независимый от уровня моря; nx и ny от −1 до +1."""
    base = 0.80 * land + 0.20 * detail
    if profile == "balanced":
        return base
    if profile == "plains":
        return 0.055 + 0.16 * land + 0.018 * detail
    if profile == "mountains":
        ridge = 1 - abs(noise(1.35*u + 0.55*land, 1.35*v + 0.4*detail, seed+1109))
        return -0.07 + 0.42*land + 0.86*ridge**3 + 0.075*detail
    if profile == "continent":
        return 0.58 - 0.83*(nx*nx + ny*ny) + 0.48*base
    if profile == "plateaus":
        h = 2.8*(land+0.65)
        floor = math.floor(h)
        ramp = min(1.0, max(0.0, (h-floor-0.42)/0.28))
        return -0.14 + 0.19*(floor+fade(ramp)) + 0.025*detail
    # Острова: в каждой ячейке шумовой решётки есть центр со смещением
    # и собственным радиусом. Максимум соседних куполов задаёт форму суши.
    ax, ay = u + 0.13*detail, v + 0.13*land
    ix, iy = math.floor(ax), math.floor(ay)
    peak = -2.0
    for j in range(iy-1, iy+2):
        for i in range(ix-1, ix+2):
            cx = i + 0.5 + 0.27*lattice(i,j,seed+4101)
            cy = j + 0.5 + 0.27*lattice(i,j,seed+4102)
            radius = 0.29 + 0.11*lattice(i,j,seed+4103)
            peak = max(peak, 0.85*(radius-math.hypot(ax-cx,ay-cy)))
    return peak + 0.10*detail + 0.07*land


def generate(width=80, height=48, seed=None, scale=24.0, sea_level=0.0,
             north=65.0, south=5.0, river_min_area=32, terrain_type="balanced"):
    """Вернуть JSON-совместимый словарь. scale: размер крупной детали в клетках."""
    if terrain_type not in PROFILES:
        raise ValueError("Тип местности: " + ", ".join(PROFILES))
    if width < 1 or height < 1:
        raise ValueError("Размеры карты должны быть положительными.")
    if not math.isfinite(scale) or scale < 1:
        raise ValueError("scale должен быть конечным числом не меньше 1.")
    if not -1 <= sea_level <= 1:
        raise ValueError("sea-level должен лежать в диапазоне [-1, 1].")
    if not -90 <= south <= north <= 90:
        raise ValueError("Широты должны удовлетворять -90 <= south <= north <= 90.")
    if not isinstance(river_min_area, int) or river_min_area < 1:
        raise ValueError("river-min-area должен быть положительным целым числом.")
    if seed is None:
        seed = secrets.randbits(53)  # точно представим и в JSON-клиентах на JavaScript

    grid_h, grid_z, terrain = [], [], []
    for y in range(height):
        row_h, row_z = [], []
        lat = north + (south - north) * (y + 0.5) / height
        for x in range(width):
            u, v = (x + 0.5) / scale, (y + 0.5) / scale
            land = fbm(u, v, seed)
            detail = fbm(2.4 * u, 2.4 * v, seed + 30001, 3)
            terrain.append(shaped_height(terrain_type, u, v, 2*(x+.5)/width-1,
                                         2*(y+.5)/height-1, land, detail, seed))
            relief = terrain[-1] - sea_level
            elev = round(relief * (4200 if relief > 0 else 2400))
            weather = noise(0.8 * u, 0.8 * v, seed + 60013)
            temp = 30 - 0.46 * abs(lat) - 0.006 * max(0, elev) + 3 * weather
            wet = 0.5 + 0.60 * fbm(u, v, seed + 90001, 3)
            row_h.append(elev)
            row_z.append(biome(elev, temp, wet))
        grid_h.append(row_h)
        grid_z.append(row_z)
    return {
        "version": 2, "width": width, "height": height, "seed": seed,
        "terrain_type": terrain_type,
        "scale": scale, "sea_level": sea_level, "north": north, "south": south,
        "legend": ZONES.copy(), "elevation_m": grid_h, "climate_zone": grid_z,
        "river_min_area": river_min_area,
        "river": river_layer(terrain, width, height, river_min_area),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--width", type=int, default=80, help="ширина в клетках")
    p.add_argument("--height", type=int, default=48, help="высота в клетках")
    p.add_argument("--seed", type=int, help="зерно генератора (по умолчанию случайное)")
    p.add_argument("--terrain-type", choices=PROFILES, default="balanced", help="тип местности")
    p.add_argument("--river-min-area", type=int, default=32,
                   help="минимальный водосбор реки в клетках (по умолчанию 32)")
    p.add_argument("--scale", type=float, default=24, help="размер крупных деталей в клетках")
    p.add_argument("--sea-level", type=float, default=0, help="порог моря от -1 до 1; выше = больше воды")
    p.add_argument("--north", type=float, default=65, help="широта северного края")
    p.add_argument("--south", type=float, default=5, help="широта южного края")
    p.add_argument("-o", "--output", type=Path, help="путь к JSON (по умолчанию stdout)")
    args = vars(p.parse_args())
    output = args.pop("output")
    try:
        world = generate(**args)
        if output is None:
            json.dump(world, sys.stdout, ensure_ascii=False)
            print()
        else:
            with output.open("w", encoding="utf-8") as f:
                json.dump(world, f, ensure_ascii=False)
                f.write("\n")
        print(f"seed={world['seed']}", file=sys.stderr)
    except (ValueError, OSError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()

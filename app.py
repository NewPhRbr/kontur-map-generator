"""Локальный Flask-сервер атласа. Запуск: python app.py"""
from functools import lru_cache
from flask import Flask, jsonify, request
from dnd_world import generate
from generate_cities import add_cities

@lru_cache(maxsize=3)
def landscape(**params):
    return generate(**params)

app = Flask(__name__, static_folder="web", static_url_path="")
app.json.ensure_ascii = False


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/api/world")
def world():
    schema = {"width": int, "height": int, "scale": float, "sea_level": float,
              "north": float, "south": float, "seed": int, "river_min_area": int,
              "city_count": int, "city_spacing": int, "city_seed": int, "terrain_type": str}
    try:
        if set(request.args) - schema.keys():
            raise ValueError("Неизвестный параметр.")
        opts = {k: schema[k](v) for k, v in request.args.items() if v != ""}
        if not (1 <= opts.get("width", 80) <= 256 and 1 <= opts.get("height", 48) <= 256):
            raise ValueError("Каждая сторона карты должна быть от 1 до 256 клеток.")
        if abs(opts.get("seed", 0)) > 2**53-1:
            raise ValueError("Seed должен быть целым числом от −9007199254740991 до 9007199254740991.")
        count, spacing, city_seed = (opts.pop("city_count", 12), opts.pop("city_spacing", 8),
                                     opts.pop("city_seed", None))
        if not 0 <= count <= 128 or not 1 <= spacing <= 256:
            raise ValueError("Городов: 0–128; интервал: 1–256 клеток.")
        if city_seed is not None and abs(city_seed) > 2**53-1:
            raise ValueError("Seed расселения выходит за допустимые пределы.")
        # Никогда не кэшируем вызов со случайным seed.
        terrain = landscape(**opts) if "seed" in opts else generate(**opts)
        response = jsonify(add_cities(terrain, count, spacing, city_seed))
    except ValueError as exc:
        response = jsonify(error=str(exc))
        response.status_code = 400
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Cache-Control"] = "no-store"
    return response


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)

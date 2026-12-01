"""Read one simulated Manager point-cloud result.

File version: 0.4.6
"""

from rmc_studio.radar import decode_point_cloud


def main():
    points = decode_point_cloud({
        "status": "valid",
        "points": [{"range_m": 1.11, "xyz_m": [1.11, 0.0, 0.0], "level_db": 26.0}],
    })
    assert points and points[0]["xyz_m"] is not None
    print(f"points={len(points)} range={points[0]['range_m']:.2f} m")


if __name__ == "__main__":
    main()
